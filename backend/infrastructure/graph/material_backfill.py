"""Offline material-node hygiene patch for the source-measurement graph (plan v2, R3).

Two deterministic repairs that need no model calls and no re-extraction:

* ``formula normalization`` — Material nodes whose stored ``formula`` is rejected by
  :mod:`backend.infrastructure.graph.formula` are re-written after stripping spelling
  noise the parser was never taught: structure prefixes (``O3-``/``P2-``), trailing
  nonstoichiometry (``-δ``/``+δ``), vacancy/hydrate tails, uncertainty parentheses and
  LaTeX residue. A node whose normalized formula parses either merges into the existing
  formula-resolved Material with the same canonical composition (its edges are retargeted
  and the node is dropped) or is upgraded in place to ``resolution="formula"``.
* ``full-cell aliases`` — measurements extracted with a whole-cell mention
  (``NNFM-CaTi||HC``) hang off the same paper-scoped Material as their base electrode
  label. Recording that spelling in the node's ``mentions`` keeps record lookup and the
  gold-fidelity audit from treating the full-cell and half-cell spellings as different
  materials.

The module is pure: it takes node/edge lists and returns patched copies plus a decision
log, so callers (``scripts/backfill_formula_materials.py``) own all file writes.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.graph.formula import canonical_formula, parse_formula  # noqa: E402

_UNICODE_SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_STRUCTURE_PREFIX = re.compile(r"^(?:O3|P2|O2|P3|O1|P6|1T|α|β|γ|δ)\s*[-–—/]\s*")
_TAIL_MODIFIER = re.compile(r"(?:-(?:ZHP|OVs|rGO|Al|Mg|Co|C|NC|CNT|G)\b).*$")
_COLON_OR_ESCAPE = re.compile(r"(?::|\\).*$")
_DELTA_TAIL = re.compile(r"\s*[+-]?\s*δ$")
_WITH_CLAUSE = re.compile(r"\s+with\s+.*$", re.IGNORECASE)
_HYDRATE_VARIABLE_TAIL = re.compile(r"[·•∙*]\s*[a-zx]\w*$")
_UNCERTAINTY = re.compile(r"\((\d+)\)")

_FULL_CELL_SUFFIX = re.compile(
    r"(\|\||//).*$|(?:\s+|-)(?:full[\s-]?cell|pouch(?:\s+cell)?|coin\s+cell|half[\s-]?cell)\b.*$",
    re.IGNORECASE,
)


def strip_full_cell_suffix(text: object) -> str:
    """Drop whole-cell markers (``||HC``, ``//hard carbon full cell``) from a mention."""
    return _FULL_CELL_SUFFIX.sub("", str(text or "").strip()).strip()


def normalize_formula_text(formula: str) -> str:
    """Rewrite spelling noise the formula parser rejects; empty when nothing changes."""
    text = formula.strip().translate(_UNICODE_SUBSCRIPTS)
    text = _STRUCTURE_PREFIX.sub("", text, count=1)
    text = text.replace("$", "")
    text = re.sub(r"\\(?:mathrm|text)", "", text)
    text = re.sub(r"_\{([^}]*)\}", r"\1", text)
    text = text.replace("_", "")
    text = _UNCERTAINTY.sub("", text)
    text = text.replace("□", "")
    text = _TAIL_MODIFIER.sub("", text)
    text = _COLON_OR_ESCAPE.sub("", text)
    text = _DELTA_TAIL.sub("", text)
    text = _WITH_CLAUSE.sub("", text)
    text = _HYDRATE_VARIABLE_TAIL.sub("", text)
    return text.strip(" .;,-")


def _retarget(edges: list[dict], dropped: dict[str, str]) -> list[dict]:
    """Point every edge at the surviving node; collapse triples this duplicates."""
    seen: set[tuple[str, str, str]] = set()
    patched: list[dict] = []
    for edge in edges:
        row = dict(edge)
        row["source"] = dropped.get(row["source"], row["source"])
        row["target"] = dropped.get(row["target"], row["target"])
        key = (row["source"], row["relation"], row["target"])
        if key in seen:
            continue
        seen.add(key)
        patched.append(row)
    return patched


def _paper_of_measurements(
    nodes_by_id: dict[str, dict], edges: list[dict]
) -> dict[str, set[str]]:
    """Material node id -> set of paper ids seen on its HAS_MEASUREMENT measurements."""
    papers: dict[str, set[str]] = {}
    for edge in edges:
        if edge["relation"] != "HAS_MEASUREMENT":
            continue
        measurement = nodes_by_id.get(edge["target"])
        if measurement is None:
            continue
        papers.setdefault(edge["source"], set()).add(measurement.get("paper_id") or "")
    return papers


def backfill_materials(
    nodes: list[dict], edges: list[dict]
) -> tuple[list[dict], list[dict], list[dict], dict]:
    """Return patched nodes/edges, a decision log, and summary statistics."""
    patched = [dict(node) for node in nodes]
    by_id = {node["id"]: node for node in patched}
    stats: Counter = Counter()

    canonical_owner: dict[str, str] = {}
    for node in patched:
        if node.get("_label") == "Material" and node.get("resolution") == "formula":
            canonical_owner.setdefault(node.get("canonical") or "", node["id"])

    dropped: dict[str, str] = {}
    decisions: list[dict] = []

    materials = [node for node in patched if node.get("_label") == "Material"]
    materials.sort(key=lambda node: node["id"])
    for node in materials:
        if node["id"] in dropped or not node.get("formula"):
            continue
        if parse_formula(node["formula"]) is not None:
            continue
        stats["formula_rejected_before"] += 1
        rewritten = normalize_formula_text(node["formula"])
        if not rewritten or parse_formula(rewritten) is None:
            stats["formula_still_unparseable"] += 1
            continue
        canonical = canonical_formula(rewritten)
        original_formula = node["formula"]
        target = canonical_owner.get(canonical)
        if target is None:
            node["formula"] = rewritten
            node["canonical"] = canonical
            node["resolution"] = "formula"
            canonical_owner[canonical] = node["id"]
            stats["formula_upgraded"] += 1
            decisions.append(
                {
                    "node_id": node["id"],
                    "action": "upgrade",
                    "formula_before": original_formula,
                    "formula_after": rewritten,
                    "canonical": canonical,
                }
            )
            continue
        survivor = by_id[target]
        survivor["mentions"] = list(dict.fromkeys([*(survivor.get("mentions") or []), node.get("label"), *(node.get("mentions") or [])]))
        dropped[node["id"]] = target
        stats["formula_merged"] += 1
        decisions.append(
            {
                "node_id": node["id"],
                "action": "merge",
                "formula_before": node.get("formula"),
                "formula_after": rewritten,
                "canonical": canonical,
                "merged_into": target,
            }
        )

    patched_edges = _retarget(edges, dropped)
    stats["edges_after_dedupe"] = len(patched_edges)
    stats["edges_before"] = len(edges)

    papers_of = _paper_of_measurements(by_id, patched_edges)
    scoped_by_paper_label: dict[tuple[str, str], set[str]] = {}
    for node in patched:
        if node.get("_label") != "Material" or node.get("resolution") != "paper_scoped":
            continue
        if node["id"] in dropped:
            continue
        for paper_id in papers_of.get(node["id"], ()):
            scoped_by_paper_label.setdefault((paper_id, node.get("label") or ""), set()).add(node["id"])

    for edge in patched_edges:
        if edge["relation"] != "HAS_MEASUREMENT":
            continue
        measurement = by_id.get(edge["target"])
        material = by_id.get(edge["source"])
        if measurement is None or material is None or material["id"] in dropped:
            continue
        mention = (measurement.get("material_mention") or "").strip()
        base = strip_full_cell_suffix(mention)
        if not base or base == mention:
            continue
        stats["full_cell_measurements"] += 1
        for node_id in scoped_by_paper_label.get((measurement.get("paper_id") or "", base), ()):
            survivor = by_id[node_id]
            survivor["mentions"] = list(dict.fromkeys([*(survivor.get("mentions") or []), mention]))
            stats["full_cell_alias_added"] += 1
            decisions.append(
                {"node_id": node_id, "action": "alias", "mention": mention, "base": base}
            )

    patched_nodes = [node for node in patched if node["id"] not in dropped]
    stats["nodes_before"] = len(patched)
    stats["nodes_after"] = len(patched_nodes)
    return patched_nodes, patched_edges, decisions, stats
