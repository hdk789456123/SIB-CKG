from __future__ import annotations

import csv
from pathlib import Path

import pytest

from backend.infrastructure.eval.ledger import LEDGER_FIELDS, append_numbers


@pytest.mark.parametrize("bom", [False, True])
@pytest.mark.parametrize("final_newline", [False, True])
def test_append_preserves_existing_eight_column_ledger(
    tmp_path: Path, bom: bool, final_newline: bool,
) -> None:
    path = tmp_path / "numbers.csv"
    original = ",".join(LEDGER_FIELDS) + "\r\nold,0.816,ratio,旧命令,原文件,2026-12-11,第三章,measured"
    if final_newline:
        original += "\r\n"
    before = (b"\xef\xbb\xbf" if bom else b"") + original.encode("utf-8")
    path.write_bytes(before)
    append_numbers(path, [{"metric": "kg_precision", "value": "0.95", "unit": "ratio"}],
                   source_command="人工抽检", source_file="sample.csv", used_in="第四章",
                   date="2026-12-12")
    assert path.read_bytes().startswith(before)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    assert tuple(reader.fieldnames) == LEDGER_FIELDS
    assert len(rows) == 2
    assert rows[0]["value"] == "0.816" and rows[0]["used_in"] == "第三章"
    assert rows[1] == dict(zip(LEDGER_FIELDS, (
        "kg_precision", "0.95", "ratio", "人工抽检", "sample.csv", "2026-12-12", "第四章", "measured",
    ), strict=True))
    assert all(None not in row for row in rows)


@pytest.mark.parametrize("original", [
    "key,value,source,status\nold,1,file,measured\n",
    ",".join(LEDGER_FIELDS) + "\nold,1,only_three\n",
])
def test_invalid_existing_schema_is_rejected_without_changing_file(tmp_path: Path, original: str) -> None:
    path = tmp_path / "numbers.csv"
    path.write_text(original)
    before = path.read_bytes()
    with pytest.raises(ValueError):
        append_numbers(path, [{"metric": "new", "value": 1, "unit": "rows"}],
                       source_command="cmd", source_file="file", used_in="4")
    assert path.read_bytes() == before


def test_new_ledger_uses_the_same_eight_columns(tmp_path: Path) -> None:
    path = tmp_path / "numbers.csv"
    append_numbers(path, [{"metric": "nodes", "value": 100, "unit": "nodes"}],
                   source_command="build", source_file="stats.json", used_in="4")
    assert tuple(next(csv.reader(path.open()))) == LEDGER_FIELDS
