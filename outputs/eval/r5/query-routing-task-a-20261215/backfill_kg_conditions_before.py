"""Backfill missing voltage windows from stored evidence quotes (plan v2, R3/R4 repair).

``Measurement.voltage_low_V`` / ``voltage_high_V`` are empty on roughly two thirds of the
graph, which makes exact numeric lookups ("1C between 2.75 and 4.2 V") return nothing even
though the value and its supporting sentence are both stored. This script reads the quote
attached to each measurement and fills *only* the empty voltage fields.

Rules:

* A quote must yield exactly one plausible cathode window (1.0 <= low < high <= 5.0 V);
  quotes with no window or with several different windows are left untouched.
* Existing non-empty values are never overwritten. A parsed value that disagrees with the
  stored one is recorded as a conflict for review.
* Temperature is *not* filled: synthesis temperatures ("calcined at 850 °C") share the
  same unit and cannot be separated reliably from test temperatures.
* The source version is written unchanged; the result goes to a new version directory.

Usage:
    python scripts/backfill_kg_conditions.py --version v2.0 --out-version v2.1-condition-backfill
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

KG_DIR = PROJECT_ROOT / "data/kg"

_WINDOW = re.compile(
    r"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:-|–|—|~|～|to|and|至|到)\s*(\d+(?:\.\d+)?)\s*V(?!\s*[a-zA-Z])",
    re.IGNORECASE,
)
MIN_V, MAX_V = 1.0, 5.0


def _load(version: str) -> tuple[list[dict], list[dict]]:
    directory = KG_DIR / version
    nodes = [json.loads(line) for line in (directory / "nodes.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    edges = [json.loads(line) for line in (directory / "edges.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    return nodes, edges


def _quotes_by_measurement(nodes: list[dict], edges: list[dict]) -> dict[str, str]:
    """Prefer the measurement's own support-edge quote over a shared evidence chunk."""
    evidence = {n["id"]: n for n in nodes if n.get("_label") == "Evidence"}
    direct: dict[str, str] = {}
    for edge in edges:
        if edge["relation"] != "SUPPORTED_BY":
            continue
        quote = edge.get("quote")
        if isinstance(quote, str) and quote.strip():
            direct.setdefault(edge["source"], quote)
    quotes: dict[str, str] = {}
    for edge in edges:
        if edge["relation"] != "SUPPORTED_BY":
            continue
        measurement_id = edge["source"]
        if measurement_id in direct:
            quotes[measurement_id] = direct[measurement_id]
            continue
        chunk = evidence.get(edge["target"]) or {}
        raw = chunk.get("quotes")
        if isinstance(raw, str):
            try:
                raw = json.loads(raw) if raw.startswith("[") else [raw]
            except json.JSONDecodeError:
                raw = []
        if isinstance(raw, list) and len(raw) == 1 and isinstance(raw[0], str):
            quotes[measurement_id] = raw[0]
    return quotes


def parsed_window(quote: str) -> tuple[float, float] | None:
    """Return the single plausible window in a quote, or None when absent/ambiguous."""
    windows: set[tuple[float, float]] = set()
    for match in _WINDOW.finditer(quote or ""):
        low, high = float(match.group(1)), float(match.group(2))
        if low > high:
            low, high = high, low
        if MIN_V <= low < high <= MAX_V:
            windows.add((round(low, 3), round(high, 3)))
    return next(iter(windows)) if len(windows) == 1 else None


def backfill(version: str, out_version: str) -> dict:
    nodes, edges = _load(version)
    quotes = _quotes_by_measurement(nodes, edges)
    stats = Counter()
    conflicts: list[dict] = []
    filled: list[dict] = []

    for node in nodes:
        if node.get("_label") != "Measurement":
            continue
        window = parsed_window(quotes.get(node["id"], ""))
        has_low = node.get("voltage_low_V") not in (None, "")
        has_high = node.get("voltage_high_V") not in (None, "")
        if window is None:
            stats["no_window_in_quote"] += 1
            if not has_low and not has_high:
                stats["still_empty"] += 1
            continue
        low, high = window
        if has_low and has_high:
            stats["already_complete"] += 1
            if abs(float(node["voltage_low_V"]) - low) > 0.011 or abs(float(node["voltage_high_V"]) - high) > 0.011:
                stats["conflicts"] += 1
                conflicts.append(
                    {
                        "measurement_id": node["id"],
                        "stored": [node["voltage_low_V"], node["voltage_high_V"]],
                        "quote_says": [low, high],
                    }
                )
            continue
        if has_low or has_high:
            stats["partial_before"] += 1
        node["voltage_low_V"] = low
        node["voltage_high_V"] = high
        node["voltage_source"] = "evidence_quote_backfill_v1"
        stats["filled"] += 1
        filled.append({"measurement_id": node["id"], "voltage_low_V": low, "voltage_high_V": high})

    out_dir = KG_DIR / out_version
    out_dir.mkdir(parents=True, exist_ok=False)
    for name, rows in (("nodes.jsonl", nodes), ("edges.jsonl", edges)):
        (out_dir / name).write_text(
            "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
            encoding="utf-8",
        )
    coverage = _coverage(nodes)
    report = {
        "source_version": version,
        "out_version": out_version,
        "stats": dict(stats),
        "coverage_after": coverage,
        "filled": filled,
        "conflicts": conflicts[:200],
        "nodes_sha256": hashlib.sha256((out_dir / "nodes.jsonl").read_bytes()).hexdigest(),
        "edges_sha256": hashlib.sha256((out_dir / "edges.jsonl").read_bytes()).hexdigest(),
        "rule": "one plausible window per quote; never overwrite; temperature not filled",
    }
    (out_dir / "backfill_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def _coverage(nodes: list[dict]) -> dict:
    measurements = [n for n in nodes if n.get("_label") == "Measurement"]
    total = len(measurements)
    with_window = sum(1 for m in measurements if m.get("voltage_low_V") not in (None, "") and m.get("voltage_high_V") not in (None, ""))
    by_property: dict[str, dict] = {}
    for name in ("specific_capacity", "capacity_retention", "average_voltage", "energy_density"):
        subset = [m for m in measurements if m.get("property") == name]
        if not subset:
            continue
        n = sum(1 for m in subset if m.get("voltage_low_V") not in (None, "") and m.get("voltage_high_V") not in (None, ""))
        by_property[name] = {"n": len(subset), "with_window": n, "rate": round(n / len(subset), 4)}
    return {"measurements": total, "with_window": with_window, "rate": round(with_window / total, 4) if total else None, "by_property": by_property}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", default="v2.0")
    parser.add_argument("--out-version", default="v2.1-condition-backfill")
    args = parser.parse_args(argv)
    report = backfill(args.version, args.out_version)
    print(json.dumps({"stats": report["stats"], "coverage_after": report["coverage_after"]}, ensure_ascii=False, indent=2))
    print(f"wrote {KG_DIR / args.out_version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
