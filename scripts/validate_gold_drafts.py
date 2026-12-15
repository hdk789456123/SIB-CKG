"""Check every gold draft row against the annotation guideline (plan v2, R0).

A draft row is rejected when

* ``evidence_quote`` is not a verbatim substring of ``data/gold/sheets_v2/<paper>.md``,
  or is longer than 300 characters;
* ``property`` is not one of the six allowed values, or ``unit`` does not match it;
* ``value`` or a condition field is not finite numeric data / an integer where required;
* the voltage lower bound exceeds the upper bound.

Usage:
    python scripts/validate_gold_drafts.py            # all drafts
    python scripts/validate_gold_drafts.py P0131 P0141
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DRAFT_DIR = PROJECT_ROOT / "data/gold/drafts"
SHEET_DIR = PROJECT_ROOT / "data/gold/sheets_v2"

UNITS = {
    "specific_capacity": "mAh/g",
    "capacity_retention": "%",
    "average_voltage": "V",
    "energy_density": "Wh/kg",
    "diffusion_coefficient": "cm2/s",
    "initial_coulombic_efficiency": "%",
}
NUMERIC = ("current_density_mA_g", "c_rate", "voltage_low_V", "voltage_high_V", "temperature_C")
INTEGER = ("cycle_number",)
MAX_QUOTE = 300


def check_row(row: dict[str, str], sheet: str) -> list[str]:
    problems: list[str] = []
    quote = row.get("evidence_quote", "")
    if not quote:
        problems.append("evidence_quote 为空")
    elif len(quote) > MAX_QUOTE:
        problems.append(f"evidence_quote 超长 {len(quote)}")
    elif " ".join(quote.split()) not in " ".join(sheet.split()):
        problems.append("evidence_quote 不是原文逐字子串")

    prop = row.get("property", "")
    if prop not in UNITS:
        problems.append(f"property 非法: {prop}")
    elif row.get("unit") != UNITS[prop]:
        problems.append(f"unit 与 property 不符: {prop} -> {row.get('unit')}")
    try:
        value = float(row["value"])
        if not math.isfinite(value):
            problems.append(f"value 非有限数值: {row['value']!r}")
    except (KeyError, TypeError, ValueError):
        problems.append(f"value 非数值: {row.get('value')!r}")
    numeric: dict[str, float] = {}
    for field in NUMERIC:
        raw = row.get(field, "")
        if raw:
            try:
                value = float(raw)
                if math.isfinite(value):
                    numeric[field] = value
                else:
                    problems.append(f"{field} 非有限数值: {raw!r}")
            except (TypeError, ValueError):
                problems.append(f"{field} 非数值: {raw!r}")
    low = numeric.get("voltage_low_V")
    high = numeric.get("voltage_high_V")
    if low is not None and high is not None and low > high:
        problems.append(f"电压窗口上下限倒置: voltage_low_V={low:g} > voltage_high_V={high:g}")
    for field in INTEGER:
        raw = row.get(field, "")
        if raw:
            try:
                int(raw)
            except (TypeError, ValueError):
                problems.append(f"{field} 非整数: {raw!r}")
    if not row.get("material_mention"):
        problems.append("material_mention 为空")
    return problems


def validate(paper_id: str) -> tuple[int, list[str]]:
    path = DRAFT_DIR / f"{paper_id}_draft.csv"
    sheet = (SHEET_DIR / f"{paper_id}.md").read_text(encoding="utf-8")
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig", newline="")))
    issues: list[str] = []
    for index, row in enumerate(rows, start=2):
        for problem in check_row(row, sheet):
            issues.append(f"{path.name}:{index} {problem}")
    return len(rows), issues


def main(argv: list[str]) -> int:
    ids = argv[1:] or sorted(
        path.name.removesuffix("_draft.csv") for path in DRAFT_DIR.glob("*_draft.csv")
    )
    total = 0
    failures = 0
    for paper_id in ids:
        rows, issues = validate(paper_id)
        total += rows
        failures += len(issues)
        status = "ok" if not issues else f"{len(issues)} 个问题"
        print(f"{paper_id}: {rows:3d} 行  {status}")
        for issue in issues:
            print("   ", issue)
    print(f"\n合计 {total} 行，{failures} 个问题")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
