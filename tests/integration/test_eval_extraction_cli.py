from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_script(name: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, PROJECT_ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _m(**kwargs: object) -> MeasurementRecord:
    base: dict[str, object] = {
        "paper_id": "P001",
        "material_mention": "pristine",
        "formula": "NaNi0.5Mn0.5O2",
        "property": "specific_capacity",
        "value": 130.0,
    }
    base.update(kwargs)
    return MeasurementRecord.model_validate(base)


def test_error_categories() -> None:
    script = _load_script("eval_extraction")
    gold = [
        _m(value=130.0),  # predicted with wrong material -> wrong_material
        _m(value=100.0),  # predicted 105 -> value_off
        _m(value=50.0),  # never predicted -> missed
        _m(property="capacity_retention", value=88.0, cycle_number=20),
    ]
    pred = [
        _m(value=130.0, material_mention="Ti-doped", formula="NaNi0.5Mn0.48Ti0.02O2"),
        _m(value=105.0),
        _m(value=88.0),  # retention value reported as capacity -> wrong_property
        _m(value=999.0),  # -> spurious
    ]
    rows = script.categorize_errors(gold, pred)
    found = {(row["kind"], row["category"], row["value"]) for row in rows}
    assert ("FN", "wrong_material", 130.0) in found
    assert ("FN", "value_off", 100.0) in found
    assert ("FN", "missed", 50.0) in found
    assert ("FP", "wrong_property", 88.0) in found
    assert ("FP", "spurious", 999.0) in found


def test_cli_writes_reports(tmp_path: Path) -> None:
    gold_dir = tmp_path / "gold"
    gold_dir.mkdir()
    (gold_dir / "papers.csv").write_text("paper_id,split\nP001,test\nP002,dev\n", encoding="utf-8")
    (gold_dir / "measurements.csv").write_text(
        "paper_id,material_mention,formula,property,value,unit,modality\n"
        "P001,NMCP,Na4MnCr(PO4)3,specific_capacity,130,mAh/g,text\n"
        "P001,NMCP,Na4MnCr(PO4)3,average_voltage,3.59,V,text\n"
        "P002,X,,specific_capacity,77,mAh/g,text\n",
        encoding="utf-8",
    )
    pred_path = tmp_path / "pred.jsonl"
    pred_path.write_text(
        "\n".join(
            json.dumps(row)
            for row in [
                {"paper_id": "P001", "material_mention": "Na4MnCr(PO4)3", "property": "specific_capacity", "value": 130.4},
                {"paper_id": "P002", "material_mention": "X", "property": "specific_capacity", "value": 77},
            ]
        ),
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"
    script = _load_script("eval_extraction")
    code = script.main(
        ["--pred", str(pred_path), "--gold-dir", str(gold_dir), "--split", "test",
         "--out-dir", str(out_dir), "--bootstrap", "20"]
    )
    assert code == 0
    report = json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))
    # P002 is dev and must be excluded from a test-split evaluation.
    assert report["strict"]["micro"] == {
        "tp": 1, "fp": 0, "fn": 1, "precision": 1.0, "recall": 0.5, "f1": 0.6667
    }
    assert (out_dir / "per_property.csv").exists()
    assert (out_dir / "errors.csv").exists()
