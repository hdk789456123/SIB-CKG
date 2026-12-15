from __future__ import annotations

import csv
import importlib.util
import shutil
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DRAFT = PROJECT_ROOT / "data/gold/drafts/P064_draft.csv"


def _load_script(name: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, PROJECT_ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _copy_draft(directory: Path, name: str) -> Path:
    target = directory / name
    shutil.copy(DRAFT, target)
    return target


def test_template_is_header_only_and_refuses_overwrite(tmp_path: Path) -> None:
    script = _load_script("make_reannotation_template")
    assert script.main(["--out", str(tmp_path)]) == 0

    files = sorted(tmp_path.glob("*_reannotation.csv"))
    assert len(files) == 5
    for path in files:
        assert _read_rows(path) == []
        header = path.read_text(encoding="utf-8-sig").splitlines()[0]
        assert header.startswith("paper_id,material_mention,formula,property,value")
    assert (tmp_path / "README.md").exists()

    assert script.main(["--out", str(tmp_path)]) == 1
    assert script.main(["--out", str(tmp_path), "--force"]) == 0


def test_identical_reannotation_scores_one(tmp_path: Path) -> None:
    original = tmp_path / "original"
    reannotation = tmp_path / "reannotation"
    original.mkdir()
    reannotation.mkdir()
    _copy_draft(original, "P064_draft.csv")
    _copy_draft(reannotation, "P064_reannotation.csv")

    script = _load_script("annotation_agreement")
    assert script.main(["--original", str(original), "--reannotation", str(reannotation)]) == 0

    rows = _read_rows(reannotation / "agreement.csv")
    total = rows[-1]
    assert total["paper_id"] == "ALL"
    assert float(total["f1"]) == 1.0
    assert float(total["relaxed_f1"]) == 1.0
    expected_rows = len(_read_rows(DRAFT))
    assert expected_rows > 0
    assert int(total["n_original"]) == int(total["n_second"]) == expected_rows


def test_one_wrong_value_lowers_agreement(tmp_path: Path) -> None:
    original = tmp_path / "original"
    reannotation = tmp_path / "reannotation"
    original.mkdir()
    reannotation.mkdir()
    _copy_draft(original, "P064_draft.csv")
    target = _copy_draft(reannotation, "P064_reannotation.csv")

    rows = _read_rows(target)
    fieldnames = list(rows[0])
    rows[0]["value"] = str(float(rows[0]["value"]) * 1.2)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    script = _load_script("annotation_agreement")
    assert script.main(["--original", str(original), "--reannotation", str(reannotation)]) == 0

    total = _read_rows(reannotation / "agreement.csv")[-1]
    assert float(total["f1"]) < 1.0
    assert int(total["fn"]) == 1
    assert int(total["fp"]) == 1
