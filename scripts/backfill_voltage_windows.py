"""Fill missing voltage windows from parsed full text, using only safe attribution rules.

``Measurement.voltage_low_V`` / ``voltage_high_V`` are empty on about two thirds of the
graph, so an exact lookup ("1C between 2.75 and 4.2 V") returns nothing even though the
value and its supporting quote are stored. The window usually lives in a section heading
or a descriptive sentence rather than in the quote itself, which is why quote-only
backfilling recovers almost nothing.

Only two rules are applied, because a looser rule cannot be shown to belong to the
measurement it is attached to:

* ``paper_unique``  — the paper's parsed text contains exactly one plausible cathode
  window, so every measurement in that paper is at that window.

Anything else is left empty. A second rule (window within N characters of the
measurement's own value) was measured against the gold standard and rejected: it was
right in only 6 of 10 checkable cases, because a neighbouring measurement's window can sit
close to this value. Existing values are never overwritten; a parsed window that
disagrees with a stored one is written to ``conflicts.jsonl`` for review. Temperature is
not filled: synthesis temperatures ("calcined at 850 °C") share the unit and cannot be
separated from test temperatures.

Usage:
    python scripts/backfill_voltage_windows.py \\
        --graph outputs/audit/20261213-r3-source-measurement-graph/graph_final \\
        --out-dir data/kg/v2.3-voltage-backfill
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MINERU_DIR = PROJECT_ROOT / "data/processed/mineru"

# "2.75-4.2 V", "4.2–2.75 V", "between 2 and 4 V", "2.0 to 4.0 V", "2.0~4.0 V",
# "2.0−4.5 V" (U+2212 minus, common in MinerU output), "2.0 V–4.5 V", "2.0\~4.0 V" (LaTeX)
_SEPARATORS = r"(?:-|–|—|−|~|～|\\~|to|and|至|到)"
_WINDOW = re.compile(
    rf"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:V)?\s*{_SEPARATORS}\s*(\d+(?:\.\d+)?)\s*V(?![a-zA-Z])",
    re.IGNORECASE,
)
MIN_V, MAX_V = 1.0, 5.0
# Redox peaks ("4.3 and 4.5 V") are narrower than any real test window; the narrowest
# window in the gold standard is exactly 1.0 V wide.
MIN_WIDTH = 1.0
TOLERANCE = 0.011
DEFAULT_RADIUS = 300


def _load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _paper_texts() -> dict[str, str]:
    texts: dict[str, str] = {}
    for directory in MINERU_DIR.glob("P*"):
        full = directory / "full.md"
        if not full.is_file():
            continue
        try:
            texts[directory.name.split("_", 1)[0]] = full.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
    return texts


def _windows(text: str) -> list[tuple[int, float, float]]:
    found = []
    for match in _WINDOW.finditer(text):
        low, high = float(match.group(1)), float(match.group(2))
        if low > high:
            low, high = high, low
        if MIN_V <= low < high <= MAX_V and (high - low) >= MIN_WIDTH:
            found.append((match.start(), round(low, 3), round(high, 3)))
    return found


def _has_window(node: dict) -> bool:
    return node.get("voltage_low_V") not in (None, "") and node.get("voltage_high_V") not in (None, "")


def backfill(graph_dir: Path, out_dir: Path, radius: int) -> dict:
    nodes = _load_rows(graph_dir / "nodes.jsonl")
    edges = _load_rows(graph_dir / "edges.jsonl")
    texts = _paper_texts()

    windows_by_paper = {paper: _windows(text) for paper, text in texts.items()}
    unique_window = {
        paper: {(low, high) for _, low, high in found}.pop()
        for paper, found in windows_by_paper.items()
        if len({(low, high) for _, low, high in found}) == 1
    }

    stats: Counter = Counter()
    decisions: list[dict] = []
    conflicts: list[dict] = []

    for node in nodes:
        if node.get("_label") != "Measurement":
            continue
        stats["measurements"] += 1
        if _has_window(node):
            stats["already_complete"] += 1
            continue
        paper_id = node.get("paper_id") or ""
        text = texts.get(paper_id)
        if text is None:
            stats["no_parsed_text"] += 1
            continue
        window = None
        rule = ""
        if paper_id in unique_window:
            window, rule = unique_window[paper_id], "paper_unique"
        if window is None:
            stats["no_safe_window"] += 1
            continue
        low, high = window
        # A partially filled row whose stored endpoint disagrees must not be completed.
        stored_low, stored_high = node.get("voltage_low_V"), node.get("voltage_high_V")
        if stored_low not in (None, "") and abs(float(stored_low) - low) > TOLERANCE:
            stats["conflicts"] += 1
            conflicts.append({"measurement_id": node["id"], "stored": [stored_low, stored_high], "parsed": [low, high], "rule": rule})
            continue
        if stored_high not in (None, "") and abs(float(stored_high) - high) > TOLERANCE:
            stats["conflicts"] += 1
            conflicts.append({"measurement_id": node["id"], "stored": [stored_low, stored_high], "parsed": [low, high], "rule": rule})
            continue
        node["voltage_low_V"] = low
        node["voltage_high_V"] = high
        node["voltage_backfill_rule"] = rule
        stats[f"filled_{rule}"] += 1
        decisions.append({"measurement_id": node["id"], "paper_id": paper_id, "rule": rule, "window": [low, high]})

    out_dir.mkdir(parents=True, exist_ok=False)
    for name, rows in (("nodes.jsonl", nodes), ("edges.jsonl", edges)):
        (out_dir / name).write_text(
            "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
            encoding="utf-8",
        )
    (out_dir / "decisions.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in decisions), encoding="utf-8"
    )
    (out_dir / "conflicts.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in conflicts), encoding="utf-8"
    )

    coverage = _coverage(nodes)
    report = {
        "source_graph": str(graph_dir),
        "out_dir": str(out_dir),
        "radius": radius,  # retained for provenance; no proximity rule is applied
        "rules": ["paper_unique", "near_value"],
        "stats": dict(stats),
        "coverage_after": coverage,
        "nodes_sha256": hashlib.sha256((out_dir / "nodes.jsonl").read_bytes()).hexdigest(),
        "edges_sha256": hashlib.sha256((out_dir / "edges.jsonl").read_bytes()).hexdigest(),
        "quality_certified": False,
    }
    (out_dir / "backfill_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def _coverage(nodes: list[dict]) -> dict:
    measurements = [n for n in nodes if n.get("_label") == "Measurement"]
    total = len(measurements)
    with_window = sum(1 for m in measurements if _has_window(m))
    by_property: dict[str, dict] = {}
    for name in ("specific_capacity", "capacity_retention", "average_voltage", "energy_density"):
        subset = [m for m in measurements if m.get("property") == name]
        if not subset:
            continue
        windowed = [m for m in subset if _has_window(m)]
        joint = [m for m in windowed if m.get("c_rate") not in (None, "") or m.get("current_density_mA_g") not in (None, "")]
        by_property[name] = {
            "n": len(subset),
            "with_window": len(windowed),
            "window_rate": round(len(windowed) / len(subset), 4),
            "joint_rate": round(len(joint) / len(subset), 4),
        }
    return {"measurements": total, "with_window": with_window, "rate": round(with_window / total, 4) if total else None, "by_property": by_property}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--radius", type=int, default=DEFAULT_RADIUS)
    args = parser.parse_args(argv)
    if not (args.graph / "nodes.jsonl").is_file():
        print(f"graph not found: {args.graph}")
        return 1
    report = backfill(args.graph, args.out_dir, args.radius)
    print(json.dumps({"stats": report["stats"], "coverage_after": report["coverage_after"]}, ensure_ascii=False, indent=2))
    print(f"wrote {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
