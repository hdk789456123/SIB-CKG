"""Stratified quality-audit sample for the v2 knowledge graph (plan v2, R3).

Draws 200 (Measurement)-[SUPPORTED_BY]->(Evidence) triples from the built graph,
stratified by material family, and writes two files:

* ``outputs/kg_quality/<version>/sample.csv``  — the audit sheet (fill in ``correct``
  column: 1 / 0 for each row, then re-run with ``--score`` to get precision ± CI).
* ``outputs/kg_quality/<version>/sample_stats.json`` — stratum counts and coverage.

Scoring (review method must be disclosed; AI review is not human annotation):

    python scripts/kg_quality_sample.py --score --version v2.0

Outputs ``precision``, ``n_judged``, and Wilson 95 % CI to stdout and appends them to
``outputs/thesis/numbers.csv``.

Usage:
    python scripts/kg_quality_sample.py --version v2.0
    python scripts/kg_quality_sample.py --version v2.0 --n 200 --seed 42
    python scripts/kg_quality_sample.py --version v2.0 --score
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.eval.ledger import append_numbers

KG_DIR = PROJECT_ROOT / "data/kg"
OUT_BASE = PROJECT_ROOT / "outputs/kg_quality"
NUMBERS_CSV = PROJECT_ROOT / "outputs/thesis/numbers.csv"


def _load_graph(version: str) -> tuple[dict[str, dict], list[dict]]:
    kg_dir = KG_DIR / version
    nodes: dict[str, dict] = {}
    for line in (kg_dir / "nodes.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            node = json.loads(line)
            nodes[node["id"]] = node
    edges: list[dict] = []
    for line in (kg_dir / "edges.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            edges.append(json.loads(line))
    return nodes, edges


def _wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a proportion k/n."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    denom = 1 + z ** 2 / n
    centre = (p + z ** 2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def _build_audit_rows(nodes: dict[str, dict], edges: list[dict]) -> list[dict]:
    """One row per (Measurement)-[SUPPORTED_BY]->(Evidence) pair."""
    # Index evidence nodes and their quotes.
    evidence: dict[str, dict] = {nid: n for nid, n in nodes.items() if n.get("_label") == "Evidence"}
    # Index material for each measurement via HAS_MEASUREMENT edge.
    material_of: dict[str, str] = {}
    for edge in edges:
        if edge["relation"] == "HAS_MEASUREMENT":
            material_of[edge["target"]] = edge["source"]

    rows: list[dict] = []
    for edge in edges:
        if edge["relation"] != "SUPPORTED_BY":
            continue
        meas_id: str = edge["source"]
        ev_id: str = edge["target"]
        meas = nodes.get(meas_id)
        ev = evidence.get(ev_id)
        if meas is None or ev is None:
            continue
        mat_id = material_of.get(meas_id, "")
        mat = nodes.get(mat_id, {})
        # The edge identifies this measurement's quote; the Evidence node can
        # contain many unrelated observations from the same paragraph.
        raw_quotes = ev.get("quotes") or []
        if isinstance(raw_quotes, str):
            try:
                raw_quotes = json.loads(raw_quotes) if raw_quotes.startswith("[") else [raw_quotes]
            except json.JSONDecodeError:
                raw_quotes = []
        quote = edge.get("quote")
        quote_source = "support_edge"
        if not isinstance(quote, str) or not quote.strip():
            quote = ""
            quote_source = "unavailable"
            if isinstance(raw_quotes, list):
                if len(raw_quotes) == 1 and isinstance(raw_quotes[0], str) and raw_quotes[0].strip():
                    quote, quote_source = raw_quotes[0], "single_evidence_quote"
                elif len(raw_quotes) > 1:
                    quote_source = "unavailable_ambiguous"
        source_record = json.loads(meas["source_record_json"]) if meas.get("source_record_json") else {}
        rows.append({
            "measurement_id": meas.get("_key", meas_id),
            "measurement_node_id": meas_id,
            "evidence_id": ev_id,
            "chunk_id": ev.get("chunk_id", ""),
            "material_id": mat_id,
            "paper_id": meas.get("paper_id", ""),
            "material_label": meas.get("material_mention") or mat.get("label", ""),
            "material_mention": meas.get("material_mention", ""),
            "material_formula": source_record.get("formula") if source_record else mat.get("formula", ""),
            "material_composition": mat.get("formula", ""),
            "family": mat.get("family", "unknown"),
            "property": meas.get("property", ""),
            "value": meas.get("value", ""),
            "unit": meas.get("unit", ""),
            "value_raw": meas.get("value_raw", ""),
            "c_rate": meas.get("c_rate", ""),
            "current_density_mA_g": meas.get("current_density_mA_g", ""),
            "cycle_number": meas.get("cycle_number", ""),
            "voltage_low_V": meas.get("voltage_low_V", ""),
            "voltage_high_V": meas.get("voltage_high_V", ""),
            "temperature_C": meas.get("temperature_C", ""),
            "grounding_status": meas.get("grounding_status", ""),
            "modality": ev.get("modality", ""),
            "evidence_quote": quote,
            "quote_source": quote_source,
            **{name: meas.get(name, "") for name in (
                "graph_version", "ontology", "sample_key", "measurement_identity", "source_input_sha256",
                "source_line_number", "source_record_sha256", "claim_support",
            )},
            # Blank column the annotator fills in.
            "correct": "",
            "note": "",
        })
    return rows


def _stratify_sample(rows: list[dict], n: int, seed: int) -> tuple[list[dict], dict, dict]:
    """Proportional stratified sample by family, minimum 10 per stratum."""
    from collections import Counter

    counts = Counter(row["family"] for row in rows)
    total = sum(counts.values())
    n = max(0, min(n, total))
    if n == 0:
        return [], dict(counts), {family: 0 for family in counts}
    strata: dict[str, list[dict]] = {}
    for row in rows:
        strata.setdefault(row["family"], []).append(row)

    # Proportional allocation with floor of 10 (or stratum size if smaller).
    alloc: dict[str, int] = {}
    for family, count in counts.items():
        alloc[family] = max(min(10, len(strata[family])), round(n * count / total))
    # Trim to exactly n (rounding may overshoot).
    while sum(alloc.values()) > n:
        biggest = max(alloc, key=lambda f: alloc[f])
        alloc[biggest] -= 1
    while sum(alloc.values()) < n:
        biggest = max(alloc, key=lambda f: len(strata[f]) - alloc[f])
        alloc[biggest] += 1

    rng = random.Random(seed)
    sampled: list[dict] = []
    for family, quota in alloc.items():
        pool = strata[family]
        quota = min(quota, len(pool))
        sampled.extend(rng.sample(pool, quota))
    rng.shuffle(sampled)
    return sampled, dict(counts), alloc


def _score(sample_path: Path, version: str) -> int:
    """Read annotated sample.csv, compute precision + CI, write to numbers.csv."""
    rows: list[dict] = []
    with sample_path.open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            rows.append(row)
    judged = [row for row in rows if row.get("correct") in {"1", "0"}]
    correct = sum(1 for row in judged if row["correct"] == "1")
    n = len(judged)
    if n == 0:
        print("No judged rows yet (fill in the 'correct' column: 1 or 0).")
        return 1
    if n != len(rows):
        print(f"incomplete_review: judged={n} total={len(rows)}")
        return 1
    precision = correct / n
    low, high = _wilson_ci(correct, n)
    print(f"kg_triple_precision={precision:.4f}  n={n}  CI95=[{low:.4f}, {high:.4f}]")
    strata = {}
    for family in sorted({row.get("family", "unknown") for row in judged}):
        subset = [row for row in judged if row.get("family", "unknown") == family]
        k = sum(row["correct"] == "1" for row in subset)
        lo, hi = _wilson_ci(k, len(subset))
        strata[family] = {"correct": k, "n": len(subset), "precision": k / len(subset),
                          "ci95_low": lo, "ci95_high": hi}
        print(f"family={family} correct={k}/{len(subset)} precision={k / len(subset):.4f} CI95=[{lo:.4f}, {hi:.4f}]")
    methods = dict(Counter(row.get("review_method", "unspecified") for row in judged))
    report = {"correct": correct, "n": n, "precision": precision, "ci95_low": low,
              "ci95_high": high, "strata": strata, "review_methods": methods,
              "sample_sha256": hashlib.sha256(sample_path.read_bytes()).hexdigest(),
              "scope": "fixed stratified sample, unweighted; not a self-weighted population estimate"}
    (sample_path.parent / "score.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print("review_methods=" + json.dumps(methods, ensure_ascii=False))

    append_numbers(
        NUMBERS_CSV,
        [
            {"metric": f"r3_triple_precision_{version}", "value": f"{precision:.4f}", "unit": "ratio"},
            {"metric": f"r3_triple_precision_ci_low_{version}", "value": f"{low:.4f}", "unit": "ratio"},
            {"metric": f"r3_triple_precision_ci_high_{version}", "value": f"{high:.4f}", "unit": "ratio"},
            {"metric": f"r3_triple_judged_n_{version}", "value": str(n), "unit": "rows"},
        ],
        source_command=f"scripts/kg_quality_sample.py --version {version} --score",
        source_file=str(sample_path), used_in="4 质量评估",
    )
    print(f"appended to {NUMBERS_CSV}")
    return 0


COLUMNS = [
    "measurement_id", "measurement_node_id", "evidence_id", "chunk_id", "material_id",
    "paper_id", "material_label", "material_mention", "material_formula", "material_composition", "family",
    "property", "value", "unit", "value_raw",
    "c_rate", "current_density_mA_g", "cycle_number", "voltage_low_V", "voltage_high_V", "temperature_C",
    "grounding_status", "modality", "evidence_quote", "quote_source", "graph_version", "ontology",
    "sample_key", "measurement_identity", "source_input_sha256", "source_line_number", "source_record_sha256",
    "claim_support", "correct", "note",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", default="v2.0")
    parser.add_argument("--n", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--score", action="store_true", help="score an annotated sample.csv")
    parser.add_argument("--out-dir", type=Path, help="separate review directory; existing samples are never overwritten")
    args = parser.parse_args(argv)

    out_dir = args.out_dir if args.out_dir is not None else OUT_BASE / args.version
    sample_path = out_dir / "sample.csv"

    if args.score:
        if not sample_path.exists():
            print(f"sample not found: {sample_path}")
            return 1
        return _score(sample_path, args.version)

    if sample_path.exists() or (out_dir / "sample_stats.json").exists():
        print(f"review output already exists: {out_dir}; use a new --out-dir")
        return 1

    kg_dir = KG_DIR / args.version
    if not kg_dir.exists():
        print(f"graph not built yet: {kg_dir}\nRun: python scripts/build_kg.py --version {args.version}")
        return 1

    nodes, edges = _load_graph(args.version)
    rows = _build_audit_rows(nodes, edges)
    if not rows:
        print("No (Measurement)-[SUPPORTED_BY]->(Evidence) triples found in the graph.")
        return 1

    sampled, counts, alloc = _stratify_sample(rows, args.n, args.seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    with sample_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(sampled)

    stats = {
        "version": args.version,
        "total_triples": len(rows),
        "sample_n": len(sampled),
        "seed": args.seed,
        "stratum_counts": counts,
        "stratum_allocation": alloc,
        "audit_schema": "measurement_source_review_v2",
        "graph_nodes_sha256": hashlib.sha256((kg_dir / "nodes.jsonl").read_bytes()).hexdigest(),
        "graph_edges_sha256": hashlib.sha256((kg_dir / "edges.jsonl").read_bytes()).hexdigest(),
        "sample_sha256": hashlib.sha256(sample_path.read_bytes()).hexdigest(),
        "quote_sources": dict(Counter(row["quote_source"] for row in sampled)),
    }
    (out_dir / "sample_stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"graph has {len(rows)} triples; sampled {len(sampled)}")
    for family in sorted(counts):
        print(f"  {family}: total={counts[family]:5d}  sampled={alloc.get(family, 0):3d}")
    print(f"wrote {sample_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
