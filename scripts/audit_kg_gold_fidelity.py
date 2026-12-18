"""Measure knowledge-graph fidelity against the gold standard (plan v2, R3 acceptance).

The 200-triple audit asks "is this row correct?"; this script asks the complementary
question the QA system actually depends on: "can a gold measurement be found in the
graph, on the right material, with the right conditions?" It is fully offline and makes
no model calls.

For every gold row it resolves the gold material mention to Material nodes of the same
paper, then looks for a Measurement with the same property and a matching value:

* ``matched_full``   — right material, matching value, every requested condition that the
  graph stores agrees (a condition the graph leaves empty is *not* counted as agreeing
  when the gold row states it).
* ``value_only``     — right material, matching value, but at least one gold condition is
  missing or different in the graph.
* ``value_not_found`` — the gold material resolves in the paper, but no measurement of
  that property/value sits on it. This is extraction recall, not graph attribution.
* ``wrong_material`` — a measurement carrying the *same mention string* and a matching
  value is attached to a different material: a genuine attribution error.
* ``missing``        — no Measurement of that property/value anywhere in the paper.

Usage:
    python scripts/audit_kg_gold_fidelity.py --version v2.0
    python scripts/audit_kg_gold_fidelity.py --version v2.0 --gold data/gold/measurements.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

KG_DIR = PROJECT_ROOT / "data/kg"
DEFAULT_GOLD = PROJECT_ROOT / "data/gold/measurements.csv"
# A gold condition the graph stores within this absolute tolerance is "the same condition".
CONDITION_TOLERANCE = 0.011


def _norm(text: object) -> str:
    return "".join(str(text or "").lower().split())


_FULL_CELL_SUFFIX = re.compile(
    r"(\|\||//).*$|(?:\s+|-)(?:full[\s-]?cell|pouch(?:\s+cell)?|coin\s+cell|half[\s-]?cell)\b.*$",
    re.IGNORECASE,
)


def _mention_aliases(text: object) -> set[str]:
    """The mention as written plus its electrode spelling without whole-cell markers."""
    raw = _norm(text)
    stripped = _norm(_FULL_CELL_SUFFIX.sub("", str(text or "").strip()))
    return {alias for alias in (raw, stripped) if alias}


def _number(value: object) -> float | None:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def _load_graph(version: str) -> tuple[dict[str, dict], dict[str, str]]:
    kg_dir = KG_DIR / version
    if not (kg_dir / "nodes.jsonl").is_file():
        raise SystemExit(f"graph not built: {kg_dir}\nRun: python scripts/build_kg.py --version {version}")
    nodes: dict[str, dict] = {}
    for line in (kg_dir / "nodes.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            node = json.loads(line)
            nodes[node["id"]] = node
    material_of: dict[str, str] = {}
    for line in (kg_dir / "edges.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        edge = json.loads(line)
        if edge["relation"] == "HAS_MEASUREMENT":
            material_of[edge["target"]] = edge["source"]
    return nodes, material_of


def _material_index(nodes: dict[str, dict], material_of: dict[str, str]) -> dict[str, dict]:
    """Materials per paper with every alias the graph knows, plus their measurements."""
    index: dict[str, dict] = {}
    for node in nodes.values():
        if node.get("_label") != "Material":
            continue
        aliases = {_norm(node.get("label")), _norm(node.get("formula")), _norm(node.get("canonical"))}
        for mention in node.get("mentions") or []:
            aliases.add(_norm(mention))
        aliases.discard("")
        index[node["id"]] = {"node": node, "aliases": aliases, "measurements": []}
    for measurement_id, material_id in material_of.items():
        measurement = nodes.get(measurement_id)
        material = index.get(material_id)
        if measurement is not None and material is not None:
            material["measurements"].append(measurement)
    return index


def _paper_materials(nodes: dict[str, dict], index: dict[str, dict]) -> dict[str, list[dict]]:
    """Group materials by publication id using their measurements' paper_id."""
    by_paper: dict[str, list[dict]] = defaultdict(list)
    for material in index.values():
        papers = {m.get("paper_id") for m in material["measurements"] if m.get("paper_id")}
        for paper_id in papers:
            by_paper[paper_id].append(material)
    return by_paper


_CONDITIONS = ("c_rate", "current_density_mA_g", "voltage_low_V", "voltage_high_V", "cycle_number", "temperature_C")


def _conditions_agree(gold: dict, measurement: dict) -> tuple[bool, list[str]]:
    """Every condition the gold row states must be present and equal in the graph row."""
    problems: list[str] = []
    for field in _CONDITIONS:
        expected = _number(gold.get(field))
        if expected is None:
            continue
        actual = _number(measurement.get(field))
        if actual is None:
            problems.append(f"{field}:missing")
        elif abs(actual - expected) > CONDITION_TOLERANCE:
            problems.append(f"{field}:{actual}!={expected}")
    return not problems, problems


def _value_matches(gold_value: float, measurement: dict) -> bool:
    actual = _number(measurement.get("value"))
    if actual is None:
        return False
    tolerance = max(abs(gold_value) * 0.01, 0.005)
    return abs(actual - gold_value) <= tolerance


def audit(papers_path: Path, gold_path: Path, version: str) -> dict:
    nodes, material_of = _load_graph(version)
    index = _material_index(nodes, material_of)
    by_paper = _paper_materials(nodes, index)
    papers = {row["paper_id"] for row in csv.DictReader(papers_path.open(encoding="utf-8-sig"))} if papers_path.exists() else None

    rows: list[dict] = []
    for gold in csv.DictReader(gold_path.open(encoding="utf-8-sig")):
        paper_id = (gold.get("paper_id") or "").strip()
        if papers is not None and paper_id not in papers:
            continue
        property_name = (gold.get("property") or "").strip()
        gold_value = _number(gold.get("value"))
        if not paper_id or not property_name or gold_value is None:
            continue
        mention_aliases = _mention_aliases(gold.get("material_mention"))
        formula = _norm(gold.get("formula"))
        candidates = [
            material
            for material in by_paper.get(paper_id, [])
            if any(a in material["aliases"] for a in mention_aliases)
            or (formula and formula in material["aliases"])
        ]
        resolved = bool(candidates)
        outcome, detail = "missing", ""
        for material in candidates:
            for measurement in material["measurements"]:
                if (measurement.get("property") or "") != property_name:
                    continue
                if not _value_matches(gold_value, measurement):
                    continue
                agrees, problems = _conditions_agree(gold, measurement)
                if agrees:
                    outcome, detail = "matched_full", ""
                    break
                if outcome != "value_only":
                    outcome, detail = "value_only", ",".join(problems[:4])
            if outcome == "matched_full":
                break
        if outcome == "missing":
            # value_not_found: material resolves but value is simply absent from extraction
            if candidates:
                outcome, detail = "value_not_found", ""
            else:
                # wrong_material: same mention string is attached to a *different* material
                # (genuine graph attribution error — not just an unresolved abbreviation).
                raw_mention = _norm(gold.get("material_mention"))
                for material in by_paper.get(paper_id, []):
                    if material in candidates:
                        continue
                    if any(
                        (m.get("material_mention") or "").lower().replace(" ", "") == raw_mention
                        and (m.get("property") or "") == property_name
                        and _value_matches(gold_value, m)
                        for m in material["measurements"]
                    ):
                        outcome, detail = "wrong_material", str(material["node"].get("label") or "")
                        break
        rows.append(
            {
                "paper_id": paper_id,
                "material_mention": gold.get("material_mention"),
                "property": property_name,
                "value": gold_value,
                "unit": gold.get("unit"),
                "outcome": outcome,
                "detail": detail,
                "material_resolved": resolved,
            }
        )
    return summarize(rows, version)

def summarize(rows: list[dict], version: str) -> dict:
    counts = Counter(row["outcome"] for row in rows)
    total = len(rows)
    resolved = sum(1 for row in rows if row["material_resolved"])
    per_property: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        per_property[row["property"]][row["outcome"]] += 1
    return {
        "version": version,
        "gold_rows": total,
        "material_resolved": resolved,
        "material_resolved_rate": round(resolved / total, 4) if total else None,
        "counts": dict(counts),
        "matched_full_rate": round(counts["matched_full"] / total, 4) if total else None,
        "found_rate": round((counts["matched_full"] + counts["value_only"]) / total, 4) if total else None,
        "material_found_rate": round(
            (
                counts["matched_full"]
                + counts["value_only"]
                + counts["value_not_found"]
                + counts["wrong_material"]
            )
            / total,
            4,
        )
        if total
        else None,
        "per_property": {
            name: {"n": sum(counter.values()), **dict(counter)}
            for name, counter in sorted(per_property.items(), key=lambda item: -sum(item[1].values()))
        },
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", default="v2.0")
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--papers", type=Path, default=PROJECT_ROOT / "data/gold/papers.csv")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)

    report = audit(args.papers, args.gold, args.version)
    out = args.out or PROJECT_ROOT / "outputs/thesis/kg_gold_fidelity" / f"{args.version}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"gold rows: {report['gold_rows']}   material resolved: {report['material_resolved']} ({report['material_resolved_rate']})")
    for outcome, count in sorted(report["counts"].items(), key=lambda item: -item[1]):
        print(f"  {outcome:16s} {count:4d}  {count / report['gold_rows'] * 100:5.1f}%")
    print(f"matched_full rate: {report['matched_full_rate']}   found rate: {report['found_rate']}   material-found rate: {report['material_found_rate']}")
    for name, stats in list(report["per_property"].items())[:6]:
        print(f"  {name:22s} n={stats['n']:4d} matched={stats.get('matched_full', 0):4d} value_only={stats.get('value_only', 0):4d} value_not_found={stats.get('value_not_found', 0):4d} wrong={stats.get('wrong_material', 0):3d} missing={stats.get('missing', 0):4d}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
