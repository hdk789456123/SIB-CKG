from __future__ import annotations

import csv
import io
import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@")


def _escape_csv_cell(value: object) -> object:
    if not isinstance(value, str):
        return value
    if value.lstrip(" \t\r\n").startswith(_CSV_FORMULA_PREFIXES):
        return "'" + value
    return value


@dataclass(slots=True)
class ExportService:
    processed_dir: Path

    def _jsonl_path(self) -> Path:
        return self.processed_dir / "extraction_preview.jsonl"

    def export_jsonl(self) -> Iterator[bytes]:
        path = self._jsonl_path()
        if not path.exists():
            raise FileNotFoundError("extraction_preview.jsonl 不存在，请先运行 build_index。")

        def _stream() -> Iterator[bytes]:
            with path.open("rb") as handle:
                while True:
                    chunk = handle.read(65536)
                    if not chunk:
                        break
                    yield chunk

        return _stream()

    def export_csv(self) -> Iterator[str]:
        path = self._jsonl_path()
        if not path.exists():
            raise FileNotFoundError("extraction_preview.jsonl 不存在，请先运行 build_index。")

        fieldnames: list[str] = []
        seen: set[str] = set()
        valid_count = 0
        for record in self._iter_valid_records(path):
            valid_count += 1
            for key in record:
                if key not in seen:
                    seen.add(key)
                    fieldnames.append(key)

        if valid_count == 0:
            raise ValueError("抽取记录为空。")

        def _generate() -> Iterator[str]:
            buffer = io.StringIO()
            writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate(0)

            for record in self._iter_valid_records(path):
                normalized: dict[str, object] = {}
                for key in fieldnames:
                    value = record.get(key)
                    if isinstance(value, (list, dict)):
                        normalized[key] = _escape_csv_cell(json.dumps(value, ensure_ascii=False))
                    else:
                        normalized[key] = _escape_csv_cell(value)
                writer.writerow(normalized)
                yield buffer.getvalue()
                buffer.seek(0)
                buffer.truncate(0)

        return _generate()

    def _iter_valid_records(self, path: Path) -> Iterator[dict[str, object]]:
        with path.open("r", encoding="utf-8") as handle:
            for line_no, raw_line in enumerate(handle, start=1):
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as exc:
                    logger.warning("跳过损坏 JSONL 行: %s (line=%s)", exc.msg, line_no)
                    continue
                if isinstance(record, dict):
                    yield record
                else:
                    logger.warning("跳过非对象 JSONL 行: line=%s", line_no)
