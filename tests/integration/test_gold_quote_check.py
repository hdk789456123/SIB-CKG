from __future__ import annotations

import csv
import importlib.util
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_script(name: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, PROJECT_ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(**kwargs: str) -> dict[str, str]:
    base = {
        "paper_id": "P001",
        "material_mention": "NMMCO",
        "property": "specific_capacity",
        "value": "130",
        "modality": "text",
        "evidence_quote": "The cathode delivers 130 mAh/g at 0.2 C",
    }
    base.update(kwargs)
    return base


def test_quote_found_in_text_block() -> None:
    script = _load_script("check_gold_quotes")
    blocks = [("text", script.compact("The cathode delivers 130 mAh/g at 0.2 C."))]
    found, fallback = script.locate(_row(), blocks)
    assert found == ["text"]
    assert fallback is False


def test_reflowed_table_quote_falls_back_to_value_and_sample() -> None:
    script = _load_script("check_gold_quotes")
    table = ("table", script.compact("<table><tr><td>NMMCO</td><td>130</td></tr></table>"))
    row = _row(modality="table", evidence_quote="NMMCO | 130 | This work")
    found, fallback = script.locate(row, [table])
    assert found == ["table"]
    assert fallback is True


def test_quote_missing_is_reported() -> None:
    script = _load_script("check_gold_quotes")
    found, fallback = script.locate(_row(evidence_quote="a sentence that is not there"),
                                    [("text", script.compact("something else"))])
    assert found == []
    assert fallback is False


def test_fix_modality_rewrites_only_requested_rows(tmp_path: Path) -> None:
    script = _load_script("check_gold_quotes")
    path = tmp_path / "P001_draft.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["paper_id", "property", "value", "modality"])
        writer.writeheader()
        writer.writerow({"paper_id": "P001", "property": "specific_capacity", "value": "1", "modality": "caption"})
        writer.writerow({"paper_id": "P001", "property": "specific_capacity", "value": "2", "modality": "caption"})

    script.fix_modality(path, {2: "text"})
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["modality"] == "text"
    assert rows[1]["modality"] == "caption"
