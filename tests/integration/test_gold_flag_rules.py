from __future__ import annotations

import importlib.util
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_script(name: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, PROJECT_ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_conflict_values_parse_four_char_ids(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    script = _load_script("flag_gold_rows")
    (tmp_path / "conflicts.md").write_text(
        "## P089（MnHCF@PEDOT，PBA）\n\n| 10C | 100.3 |\n## P0131（layered）\n\n80.89\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(script, "DRAFT_DIR", tmp_path)

    values = script.conflict_values()
    assert "100.3" in values["P089"]
    assert "80.89" in values["P0131"]
    assert "P089（" not in values


def test_approx_ignores_temperature_tilde() -> None:
    script = _load_script("flag_gold_rows")
    assert script.is_approx({"value_raw": "25~°C", "notes": ""}) is False
    assert script.is_approx({"value_raw": "about 120 mAh/g", "notes": ""}) is True
    assert script.is_approx({"value_raw": "<30 mAh/g", "notes": ""}) is True
    assert script.is_approx({"value_raw": "126.2 mAh/g", "notes": ""}) is False
