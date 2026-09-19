from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

from langchain_core.documents import Document

SUPPORTED_EXTENSIONS = {".md"}
IMAGE_PATTERN = re.compile(r"!\[(.*?)\]\((.*?)\)")
HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.*)$")
FIGURE_CAPTION_PATTERN = re.compile(
    r"^(fig(?:ure)?\.?|scheme\.?|photo\.?|图|附图|示意图)\s*\d+",
    re.IGNORECASE,
)
TAG_PATTERN = re.compile(r"<.*?>", re.DOTALL)
# 公式块：$$ ... $$ 或 \[ ... \]（跨行），以及行内单行 $...$ 独占一行的情况
EQUATION_BLOCK_START = re.compile(r"^\s*(\$\$|\\\[)\s*$")
EQUATION_BLOCK_END   = re.compile(r"^\s*(\$\$|\\\])\s*$")
# GFM 管道表格：行首为 | 且至少含一个 | 分隔符
GFM_TABLE_ROW = re.compile(r"^\|(.+\|)+\s*$")
GFM_SEPARATOR_ROW = re.compile(r"^\|[\s\-:|]+\|[\s\-:|]*$")
# 正文对图表的引用（中英文）：图3b / Fig. 3a / Figure 12 / 表2 / Table 2
FIGURE_REF_PATTERN = re.compile(
    r"(?:图|Figure|Fig\.?)\s*(\d+[a-zA-Z]?)", re.IGNORECASE
)
TABLE_REF_PATTERN = re.compile(
    r"(?:表|Table)\s*(\d+[a-zA-Z]?)", re.IGNORECASE
)
FIELD_HINTS: dict[str, tuple[str, ...]] = {
    "material_name": ("material", "sample", "compound", "cathode", "composition"),
    "formula": ("formula", "chemical formula"),
    "capacity_mAh_g": ("capacity", "specific capacity", "discharge capacity", "reversible capacity"),
    "retention_pct": ("retention", "capacity retention"),
    "cycle_count": ("cycle", "cycle number", "cycle life"),
    "c_rate": ("c-rate", "rate", "rate capability"),
    "current_density": ("current density", "current", "ma g", "a g"),
    "temperature_c": ("temperature", "temp"),
    "voltage_window": ("voltage", "window", "potential"),
    "electrolyte": ("electrolyte",),
    "cathode_family": ("structure", "type", "framework"),
}
_PANEL_LABEL_PATTERN = re.compile(r"(?:panel[-_\s]*|[\(\[])([a-z])(?:[\)\]]|$)", re.IGNORECASE)
_LEADING_PANEL_NOTE_PATTERN = re.compile(r"^\s*[\(\[]?([a-z])[\)\].:\-]\s*", re.IGNORECASE)
_CAPTION_PREFIX_PATTERN = re.compile(
    r"^(?:fig(?:ure)?\.?|scheme\.?|photo\.?|图|附图|示意图)\s*\d+\s*[:.\-]?\s*",
    re.IGNORECASE,
)
_CAPTION_PANEL_PATTERN = re.compile(r"[\(\[]([a-z])[\)\]]\s*", re.IGNORECASE)
_UNIT_PATTERN = re.compile(r"\(([^()]*)\)")
_FIGURE_ID_IN_TEXT_PATTERN = re.compile(
    r"(?:fig(?:ure)?\.?|scheme\.?|photo\.?|图|附图|示意图)\s*(\d+)(?:\s*[\(\[]?\s*([a-z])[\)\]]?)?",
    re.IGNORECASE,
)

# ── 公式变量提取 ────────────────────────────────────────────────────
_LATEX_SYMBOL_PATTERN = re.compile(
    r"\\(?:Delta|delta|sigma|alpha|beta|gamma|eta|lambda|mu|nu|rho|tau|phi|omega|epsilon|kappa|theta|chi|psi|zeta)"
    r"(?:\s*[_^]\s*\{[^}]*\}|\s*[_^]\s*[A-Za-z0-9])?"
    r"|[A-Z][a-z]?\s*[_^]\s*\{[^}]*\}"
    r"|[A-Z][a-z]?\s*[_^]\s*[A-Za-z0-9]"
    r"|\\mathrm\{[^}]+\}"
)

_KNOWN_SYMBOLS: dict[str, list[str]] = {
    "E_g": ["band gap", "bandgap", "带隙"],
    "E_a": ["activation energy", "活化能"],
    "\\Delta G": ["Gibbs free energy", "吉布斯自由能", "自由能"],
    "\\Delta H": ["enthalpy", "焓变"],
    "\\Delta E": ["energy barrier", "migration barrier", "迁移势垒", "能垒"],
    "\\Delta S": ["entropy", "熵变"],
    "D": ["diffusion coefficient", "扩散系数", "离子扩散"],
    "D_{Na": ["sodium diffusion coefficient", "钠离子扩散系数"],
    "D_{Li": ["lithium diffusion coefficient", "锂离子扩散系数"],
    "\\sigma": ["conductivity", "电导率", "ionic conductivity"],
    "C": ["capacity", "容量", "specific capacity"],
    "R_{ct}": ["charge transfer resistance", "电荷转移电阻"],
    "I_p": ["peak current", "峰值电流"],
    "E_{TS}": ["transition state energy", "过渡态能量"],
    "E_{IS}": ["initial state energy", "初始态能量"],
    "V": ["voltage", "电压"],
    "T": ["temperature", "温度"],
    "\\eta": ["overpotential", "过电位", "coulombic efficiency"],
    "\\alpha": ["transfer coefficient", "传递系数"],
    "\\lambda": ["wavelength", "波长"],
    "k": ["rate constant", "速率常数"],
}


def _extract_equation_variables(latex: str) -> list[str]:
    symbols: list[str] = []
    seen: set[str] = set()
    for match in _LATEX_SYMBOL_PATTERN.finditer(latex):
        sym = match.group(0).strip()
        if sym and sym not in seen:
            seen.add(sym)
            symbols.append(sym)
    return symbols


def _match_variable_meanings(
    symbols: list[str], context: str,
) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    context_lower = context.lower() if context else ""
    for sym in symbols:
        meaning = ""
        for known_sym, known_meanings in _KNOWN_SYMBOLS.items():
            if known_sym in sym or sym in known_sym:
                for m in known_meanings:
                    if m.lower() in context_lower:
                        meaning = m
                        break
                if not meaning:
                    meaning = known_meanings[0]
                break
        results.append({"symbol": sym, "meaning": meaning})
    return results


@dataclass(slots=True)
class TableCell:
    text: str
    is_header: bool
    rowspan: int = 1
    colspan: int = 1


@dataclass(slots=True)
class PendingFigureItem:
    figure_id: str
    alt_text: str
    relative_image_path: str
    absolute_image_path: str
    local_notes: list[str]
    panel_label: str | None = None


class HTMLTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[TableCell]] = []
        self._in_row = False
        self._in_cell = False
        self._current_row: list[TableCell] = []
        self._current_cell_text: list[str] = []
        self._current_is_header = False
        self._current_colspan = 1
        self._current_rowspan = 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lowered = tag.lower()
        if lowered == "tr":
            self._in_row = True
            self._current_row = []
            return

        if lowered not in {"td", "th"} or not self._in_row:
            return

        self._in_cell = True
        self._current_is_header = lowered == "th"
        self._current_colspan = 1
        self._current_rowspan = 1
        self._current_cell_text = []
        for key, value in attrs:
            lowered_key = key.lower()
            if lowered_key == "colspan" and value and value.isdigit():
                self._current_colspan = max(1, int(value))
            if lowered_key == "rowspan" and value and value.isdigit():
                self._current_rowspan = max(1, int(value))

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._current_cell_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        lowered = tag.lower()
        if lowered in {"td", "th"} and self._in_cell:
            text = re.sub(r"\s+", " ", unescape(" ".join(self._current_cell_text))).strip()
            if text:
                self._current_row.append(
                    TableCell(
                        text=text,
                        is_header=self._current_is_header,
                        rowspan=self._current_rowspan,
                        colspan=self._current_colspan,
                    )
                )
            self._in_cell = False
            self._current_cell_text = []
            self._current_colspan = 1
            self._current_rowspan = 1
            self._current_is_header = False
            return

        if lowered == "tr" and self._in_row:
            if self._current_row:
                self.rows.append(self._current_row)
            self._in_row = False
            self._current_row = []


def list_source_files(source_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in source_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def _normalize_text(text: str) -> str:
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _finalize_documents(documents: Iterable[Document], source_path: Path) -> list[Document]:
    finalized: list[Document] = []
    for index, document in enumerate(documents):
        content = _normalize_text(document.page_content)
        if not content:
            continue
        metadata = dict(document.metadata)
        metadata["source"] = str(source_path)
        metadata["source_name"] = source_path.name
        metadata["file_type"] = source_path.suffix.lower()
        metadata["raw_doc_index"] = index
        finalized.append(Document(page_content=content, metadata=metadata))
    return finalized


def _strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", unescape(TAG_PATTERN.sub(" ", text))).strip()


def _parse_html_table_rows(table_html: str) -> list[list[TableCell]]:
    parser = HTMLTableParser()
    parser.feed(table_html)
    parser.close()
    return parser.rows


def _expand_table_grid(rows: list[list[TableCell]]) -> tuple[list[list[str]], list[list[bool]]]:
    pending: dict[int, tuple[int, TableCell]] = {}
    expanded_text_rows: list[list[str]] = []
    expanded_flag_rows: list[list[bool]] = []

    def fill_pending(row_texts: list[str], row_flags: list[bool], col_index: int) -> int:
        while col_index in pending:
            remaining, cell = pending[col_index]
            row_texts.append(cell.text)
            row_flags.append(cell.is_header)
            if remaining > 1:
                pending[col_index] = (remaining - 1, cell)
            else:
                del pending[col_index]
            col_index += 1
        return col_index

    for raw_row in rows:
        row_texts: list[str] = []
        row_flags: list[bool] = []
        col_index = 0
        col_index = fill_pending(row_texts, row_flags, col_index)

        for cell in raw_row:
            col_index = fill_pending(row_texts, row_flags, col_index)
            for offset in range(cell.colspan):
                row_texts.append(cell.text)
                row_flags.append(cell.is_header)
                if cell.rowspan > 1:
                    pending[col_index + offset] = (
                        cell.rowspan - 1,
                        TableCell(text=cell.text, is_header=cell.is_header),
                    )
            col_index += cell.colspan

        col_index = fill_pending(row_texts, row_flags, col_index)
        expanded_text_rows.append(row_texts)
        expanded_flag_rows.append(row_flags)

    _MAX_PENDING_ROWS = 64  # 防止 rowspan 异常数据导致无限循环
    _pending_flush_count = 0
    while pending and _pending_flush_count < _MAX_PENDING_ROWS:
        pending_row_texts: list[str] = []
        pending_row_flags: list[bool] = []
        col_index = 0
        col_index = fill_pending(pending_row_texts, pending_row_flags, col_index)
        expanded_text_rows.append(pending_row_texts)
        expanded_flag_rows.append(pending_row_flags)
        _pending_flush_count += 1

    max_columns = max((len(row) for row in expanded_text_rows), default=0)
    normalized_text_rows = [row + [""] * (max_columns - len(row)) for row in expanded_text_rows]
    normalized_flag_rows = [row + [False] * (max_columns - len(row)) for row in expanded_flag_rows]
    return normalized_text_rows, normalized_flag_rows


def _is_numeric_like(text: str) -> bool:
    cleaned = text.strip().replace(",", "").replace("%", "").replace("±", "").replace("−", "-")
    if not cleaned:
        return False
    return bool(re.fullmatch(r"[-+]?\d*\.?\d+(?:e[-+]?\d+)?", cleaned, re.IGNORECASE))


def _looks_like_header_row(texts: list[str], flags: list[bool]) -> bool:
    nonempty = [text.strip() for text in texts if text.strip()]
    if not nonempty:
        return False
    if any(flags[index] for index, text in enumerate(texts) if text.strip()):
        return True

    keyword_score = sum(
        1
        for text in nonempty
        if any(
            token in text.lower()
            for token in (
                "material",
                "formula",
                "capacity",
                "retention",
                "cycle",
                "rate",
                "method",
                "condition",
                "sample",
                "property",
                "band gap",
                "magnetic",
                "reference",
            )
        )
    )
    short_cell_score = sum(1 for text in nonempty if len(text) <= 32)
    numeric_ratio = sum(1 for text in nonempty if _is_numeric_like(text)) / len(nonempty)
    return (keyword_score >= 1 and short_cell_score == len(nonempty)) or (
        short_cell_score / len(nonempty) >= 0.8 and numeric_ratio < 0.35
    )


def _rows_to_plain_lists(rows: list[list[str]]) -> list[list[str]]:
    return [[cell for cell in row] for row in rows if any(cell.strip() for cell in row)]


def _describe_key_value_rows(rows: list[list[str]]) -> str:
    return " ".join(f"{row[0]} is {row[1]}." for row in rows if len(row) >= 2)


def _describe_matrix_rows(header: list[str], rows: list[list[str]]) -> str:
    descriptions: list[str] = []
    for row in rows:
        pairs = [f"{col}={value}" for col, value in zip(header, row, strict=False) if col and value]
        if pairs:
            descriptions.append("; ".join(pairs) + ".")
    return " ".join(descriptions)


def _infer_header_depth(rows: list[list[str]], flags: list[list[bool]]) -> int:
    depth = 0
    for row_texts, row_flags in zip(rows, flags, strict=False):
        if not any(text.strip() for text in row_texts):
            break
        if _looks_like_header_row(row_texts, row_flags) and depth < 3:
            depth += 1
            continue
        break
    return depth


def _flatten_header_rows(header_rows: list[list[str]]) -> list[str]:
    if not header_rows:
        return []
    column_count = max(len(row) for row in header_rows)
    normalized = [row + [""] * (column_count - len(row)) for row in header_rows]
    flattened: list[str] = []
    for column_index in range(column_count):
        seen_parts: list[str] = []
        for row in normalized:
            cell = row[column_index].strip()
            if cell and cell not in seen_parts:
                seen_parts.append(cell)
        flattened.append(" | ".join(seen_parts) if seen_parts else f"column_{column_index + 1}")
    return flattened


def _infer_table_field(header: str) -> str | None:
    normalized = re.sub(r"\s+", " ", header.strip().lower())
    for field, hints in FIELD_HINTS.items():
        if any(hint in normalized for hint in hints):
            return field
    return None


def _infer_unit(header: str) -> str | None:
    match = _UNIT_PATTERN.search(header)
    if not match:
        return None
    unit = re.sub(r"\s+", " ", match.group(1)).strip()
    return unit or None


def _build_table_schema(headers: list[str]) -> tuple[list[dict[str, object]], dict[str, str], list[str]]:
    schema: list[dict[str, object]] = []
    unit_map: dict[str, str] = {}
    entity_columns: list[str] = []
    for index, header in enumerate(headers):
        field = _infer_table_field(header)
        schema_item: dict[str, object] = {"index": index, "header": header}
        if field:
            schema_item["field"] = field
            if field in {"material_name", "formula"} and field not in entity_columns:
                entity_columns.append(field)
            unit = _infer_unit(header)
            if unit:
                unit_map[field] = unit
                schema_item["unit"] = unit
        schema.append(schema_item)
    return schema, unit_map, entity_columns


def _gfm_table_to_rows(table_lines: list[str]) -> list[list[TableCell]]:
    """将 GFM 管道表格行解析为 TableCell 行列表，跳过分隔符行（:---:|---:）。"""
    rows: list[list[TableCell]] = []
    for line in table_lines:
        stripped = line.strip()
        if not stripped or not stripped.startswith("|"):
            continue
        # 分隔符行：只含 -、:、| 和空格
        if GFM_SEPARATOR_ROW.match(stripped):
            continue
        # 去掉首尾 |，再按 | 分割
        inner = stripped.strip("|")
        cells = [cell.strip() for cell in inner.split("|")]
        if not any(cells):
            continue
        row = [TableCell(text=cell, is_header=False) for cell in cells]
        rows.append(row)
    return rows


def _normalize_figure_id(number: str | None) -> str | None:
    if not number:
        return None
    return f"fig_{number}"


def _extract_figure_identity(text: str) -> tuple[str | None, str | None]:
    match = _FIGURE_ID_IN_TEXT_PATTERN.search(text.strip())
    if match:
        return _normalize_figure_id(match.group(1)), (match.group(2) or "").lower() or None
    return None, None


def _extract_panel_label(*texts: str) -> str | None:
    for text in texts:
        if not text:
            continue
        match = _PANEL_LABEL_PATTERN.search(text)
        if match:
            return match.group(1).lower()
        match = _LEADING_PANEL_NOTE_PATTERN.match(text.strip())
        if match:
            return match.group(1).lower()
    return None


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        unique.append(item)
    return unique


def _extract_figure_refs(text: str) -> list[str]:
    """从正文中提取图/图组引用（如 '图3b'、'Fig. 2a'），返回规范化引用列表。

    返回格式示例：['fig_3', 'fig_2']，与 loaders.py 中生成的 figure_id 对应。
    """
    refs: list[str] = []
    for match in FIGURE_REF_PATTERN.finditer(text):
        num_str = match.group(1).strip()
        # 提取纯数字部分，字母后缀忽略（panel 字母无法提前映射）
        digit_part = re.match(r"(\d+)", num_str)
        if digit_part:
            refs.append(f"fig_{digit_part.group(1)}")
    return _dedupe_preserve_order(refs)


def _extract_panel_refs(text: str) -> list[str]:
    refs: list[str] = []
    for match in FIGURE_REF_PATTERN.finditer(text):
        num_str = match.group(1).strip()
        parsed = re.match(r"(\d+)([a-zA-Z]?)", num_str)
        if parsed and parsed.group(2):
            refs.append(f"fig_{parsed.group(1)}{parsed.group(2).lower()}")
    return _dedupe_preserve_order(refs)


def _extract_table_refs(text: str) -> list[str]:
    """从正文中提取表格引用（如 '表2'、'Table 3'），返回规范化引用列表。"""
    refs: list[str] = []
    for match in TABLE_REF_PATTERN.finditer(text):
        num_str = match.group(1).strip()
        digit_part = re.match(r"(\d+)", num_str)
        if digit_part:
            refs.append(f"table_{digit_part.group(1)}")
    return _dedupe_preserve_order(refs)


def _split_composite_caption_panels(shared_caption: str) -> list[tuple[str, str]]:
    caption_body = _CAPTION_PREFIX_PATTERN.sub("", shared_caption.strip(), count=1)
    matches = list(_CAPTION_PANEL_PATTERN.finditer(caption_body))
    if len(matches) < 2:
        return []

    panels: list[tuple[str, str]] = []
    for index, match in enumerate(matches):
        label = match.group(1).lower()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(caption_body)
        note = caption_body[start:end].strip(" \t\n:;,.")
        panels.append((label, note))
    return panels


def _expand_single_image_composite_panels(
    items: list[PendingFigureItem],
    shared_caption: str,
) -> list[PendingFigureItem]:
    if len(items) != 1:
        return items

    panel_segments = _split_composite_caption_panels(shared_caption)
    if len(panel_segments) < 2:
        return items

    base_item = items[0]
    expanded_items: list[PendingFigureItem] = []
    for panel_label, panel_note in panel_segments:
        local_notes: list[str] = []
        if panel_note:
            local_notes.append(panel_note)
        for extra_note in base_item.local_notes:
            if extra_note and extra_note not in local_notes:
                local_notes.append(extra_note)
        expanded_items.append(
            PendingFigureItem(
                figure_id=base_item.figure_id,
                alt_text=base_item.alt_text,
                relative_image_path=base_item.relative_image_path,
                absolute_image_path=base_item.absolute_image_path,
                local_notes=local_notes,
                panel_label=panel_label,
            )
        )
    return expanded_items


def _html_table_to_text(table_html: str) -> tuple[str, dict]:
    parsed_rows = _parse_html_table_rows(table_html)
    expanded_rows, expanded_flags = _expand_table_grid(parsed_rows)
    rows = _rows_to_plain_lists(expanded_rows)

    if not rows:
        return _strip_html(table_html), {
            "table_rows": [],
            "table_headers": [],
            "table_header_rows": [],
            "table_kind": "empty",
            "table_row_count": 0,
            "table_header_depth": 0,
            "table_column_count": 0,
        }

    all_two_columns = all(len(row) == 2 for row in rows)
    header_depth = _infer_header_depth(rows, expanded_flags)

    if all_two_columns and header_depth == 0:
        text = _describe_key_value_rows(rows)
        return text, {
            "table_rows": rows,
            "table_headers": [],
            "table_header_rows": [],
            "table_kind": "key_value",
            "table_row_count": len(rows),
            "table_header_depth": 0,
            "table_column_count": 2,
        }

    if header_depth > 0:
        header_rows = rows[:header_depth]
        headers = _flatten_header_rows(header_rows)
        body_rows = rows[header_depth:]
        schema, unit_map, entity_columns = _build_table_schema(headers)
        text = _describe_matrix_rows(headers, body_rows) or " ".join("; ".join(row) + "." for row in rows)
        return text, {
            "table_rows": body_rows,
            "table_headers": headers,
            "table_kind": "matrix",
            "table_row_count": len(body_rows),
            "table_header_rows": header_rows,
            "table_header_depth": header_depth,
            "table_column_count": len(headers),
            "table_schema": schema,
            "table_unit_map": unit_map,
            "table_entity_columns": entity_columns,
        }

    text = " ".join("; ".join(row) + "." for row in rows)
    return text, {
        "table_rows": rows,
        "table_headers": [],
        "table_header_rows": [],
        "table_kind": "untyped",
        "table_row_count": len(rows),
        "table_header_depth": 0,
        "table_column_count": max((len(row) for row in rows), default=0),
    }


def _gfm_table_to_text(table_lines: list[str]) -> tuple[str, dict]:
    """将 GFM 管道表格转换为与 _html_table_to_text 兼容的 (text, table_info) 元组。"""
    parsed_rows = _gfm_table_to_rows(table_lines)
    if not parsed_rows:
        raw_text = " ".join(
            " | ".join(cell.strip() for cell in line.strip().strip("|").split("|"))
            for line in table_lines
            if line.strip() and not GFM_SEPARATOR_ROW.match(line.strip())
        )
        return raw_text, {
            "table_rows": [],
            "table_headers": [],
            "table_header_rows": [],
            "table_kind": "empty",
            "table_row_count": 0,
            "table_header_depth": 0,
            "table_column_count": 0,
        }

    # GFM 中第一行习惯上是表头，第二行是分隔符（已被过滤），后续为数据行
    # 判断第一行是否是表头
    first_row_texts = [cell.text for cell in parsed_rows[0]]
    first_row_flags = [False] * len(first_row_texts)
    is_header = _looks_like_header_row(first_row_texts, first_row_flags)

    if is_header and len(parsed_rows) > 1:
        headers = first_row_texts
        body_rows = [[cell.text for cell in row] for row in parsed_rows[1:]]
        schema, unit_map, entity_columns = _build_table_schema(headers)
        text = _describe_matrix_rows(headers, body_rows) or " ".join(
            "; ".join(row) + "." for row in body_rows
        )
        return text, {
            "table_rows": body_rows,
            "table_headers": headers,
            "table_header_rows": [headers],
            "table_kind": "matrix",
            "table_row_count": len(body_rows),
            "table_header_depth": 1,
            "table_column_count": len(headers),
            "table_schema": schema,
            "table_unit_map": unit_map,
            "table_entity_columns": entity_columns,
        }

    all_rows = [[cell.text for cell in row] for row in parsed_rows]
    all_two_col = all(len(row) == 2 for row in all_rows)
    if all_two_col:
        text = _describe_key_value_rows(all_rows)
        return text, {
            "table_rows": all_rows,
            "table_headers": [],
            "table_header_rows": [],
            "table_kind": "key_value",
            "table_row_count": len(all_rows),
            "table_header_depth": 0,
            "table_column_count": 2,
        }

    text = " ".join("; ".join(row) + "." for row in all_rows)
    return text, {
        "table_rows": all_rows,
        "table_headers": [],
        "table_header_rows": [],
        "table_kind": "untyped",
        "table_row_count": len(all_rows),
        "table_header_depth": 0,
        "table_column_count": max((len(row) for row in all_rows), default=0),
    }


def _shorten_context(text: str, limit: int = 320) -> str:
    normalized = _normalize_text(text).replace("\n", " ").strip()
    if len(normalized) <= limit:
        return normalized
    return normalized[: limit - 3].rstrip() + "..."


def _peek_next_paragraph(lines: list[str], start_index: int) -> str:
    collected: list[str] = []
    index = start_index
    while index < len(lines):
        stripped = lines[index].strip()
        if not stripped:
            if collected:
                break
            index += 1
            continue

        if (
            IMAGE_PATTERN.search(stripped)
            or stripped.lower().startswith("<table")
            or GFM_TABLE_ROW.match(stripped)
            or HEADING_PATTERN.match(stripped)
            or FIGURE_CAPTION_PATTERN.match(stripped)
        ):
            break

        collected.append(stripped)
        index += 1

    return _shorten_context(" ".join(collected))


def _looks_like_figure_note(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return False
    if (
        IMAGE_PATTERN.search(stripped)
        or stripped.lower().startswith("<table")
        or GFM_TABLE_ROW.match(stripped)
        or HEADING_PATTERN.match(stripped)
        or FIGURE_CAPTION_PATTERN.match(stripped)
    ):
        return False

    word_count = len(stripped.split())
    if len(stripped) > 180 or word_count > 28:
        return False

    return not (stripped.endswith(".") and word_count > 12)


def _compose_table_text(
    table_text: str,
    section: str,
    previous_context: str,
    next_context: str,
) -> str:
    parts: list[str] = []
    if section and section != "root":
        parts.append(f"Section: {section}.")
    parts.append(f"Table content: {table_text}")
    if previous_context:
        parts.append(f"Previous context: {previous_context}")
    if next_context:
        parts.append(f"Following context: {next_context}")
    return " ".join(part for part in parts if part).strip()


def _compose_figure_text(
    *,
    section: str,
    shared_caption: str,
    local_note: str,
    alt_text: str,
    previous_context: str,
    next_context: str,
    group_size: int,
    panel_index: int,
) -> str:
    parts: list[str] = []
    if section and section != "root":
        parts.append(f"Section: {section}.")
    if shared_caption:
        parts.append(f"Figure caption: {shared_caption}")
    if local_note and local_note != shared_caption:
        parts.append(f"Panel note: {local_note}")
    if alt_text and alt_text not in {shared_caption, local_note}:
        parts.append(f"Alt text: {alt_text}")
    if group_size > 1:
        parts.append(f"Figure group size: {group_size}. This is panel {panel_index}.")
    if previous_context:
        parts.append(f"Previous context: {previous_context}")
    if next_context:
        parts.append(f"Following context: {next_context}")
    return " ".join(part for part in parts if part).strip()


def _emit_figure_group(
    *,
    blocks: list[Document],
    items: list[PendingFigureItem],
    source_path: Path,
    section: str,
    figure_group_id: str,
    shared_caption: str,
    previous_context: str,
    next_context: str,
) -> None:
    if not items:
        return

    normalized_caption = _shorten_context(shared_caption)
    items = _expand_single_image_composite_panels(items, shared_caption)
    normalized_figure_id, caption_panel_label = _extract_figure_identity(normalized_caption)
    if not normalized_figure_id:
        normalized_figure_id = next(
            (
                ref
                for ref in _extract_figure_refs(previous_context)
                if ref
            ),
            None,
        )
    parent_figure_id = normalized_figure_id or items[0].figure_id
    stable_group_id = (
        f"{source_path.stem}::fig::{parent_figure_id.removeprefix('fig_')}"
        if parent_figure_id.startswith("fig_")
        else figure_group_id
    )
    panel_notes = [_shorten_context(" ".join(item.local_notes)) for item in items]
    group_size = len(items)
    panel_ids: list[str] = []

    group_parts: list[str] = []
    if section and section != "root":
        group_parts.append(f"Section: {section}.")
    if normalized_caption:
        group_parts.append(f"Shared figure caption: {normalized_caption}")
    if any(panel_notes):
        joined_panels = " ".join(
            f"Panel {index}: {note}" for index, note in enumerate(panel_notes, start=1) if note
        )
        if joined_panels:
            group_parts.append(joined_panels)
    if previous_context:
        group_parts.append(f"Previous context: {previous_context}")
    if next_context:
        group_parts.append(f"Following context: {next_context}")

    blocks.append(
        Document(
            page_content=" ".join(group_parts).strip() or normalized_caption or f"Figure group {figure_group_id}",
            metadata={
                "modality": "figure_group",
                "figure_id": parent_figure_id,
                "figure_group_id": stable_group_id,
                "evidence_group_id": stable_group_id,
                "figure_group_size": group_size,
                "figure_group_caption": normalized_caption,
                "figure_panel_notes": [note for note in panel_notes if note],
                "figure_ref_mentions": _extract_figure_refs(" ".join(filter(None, [previous_context, next_context, normalized_caption]))),
                "section": section,
                "section_label": section,
                "source": str(source_path),
                "source_name": source_path.name,
                "file_type": source_path.suffix.lower(),
                "previous_context": previous_context,
                "next_context": next_context,
            },
        )
    )

    for panel_index, item in enumerate(items, start=1):
        local_note = panel_notes[panel_index - 1]
        figure_text = _compose_figure_text(
            section=section,
            shared_caption=normalized_caption,
            local_note=local_note,
            alt_text=item.alt_text,
            previous_context=previous_context,
            next_context=next_context,
            group_size=group_size,
            panel_index=panel_index,
        )
        panel_label = item.panel_label or _extract_panel_label(item.alt_text, local_note, normalized_caption) or caption_panel_label
        panel_id = f"{parent_figure_id}{panel_label}" if panel_label else item.figure_id
        panel_ids.append(panel_id)
        blocks.append(
            Document(
                page_content=figure_text or normalized_caption or local_note or item.alt_text or item.figure_id,
                metadata={
                    "modality": "figure_caption",
                    "figure_id": parent_figure_id,
                    "parent_figure_id": parent_figure_id,
                    "panel_label": panel_label,
                    "panel_id": panel_id,
                    "figure_group_id": stable_group_id,
                    "evidence_group_id": stable_group_id,
                    "figure_group_size": group_size,
                    "figure_group_caption": normalized_caption,
                    "image_label": local_note,
                    "section": section,
                    "section_label": section,
                    "image_path": item.absolute_image_path,
                    "image_relative_path": item.relative_image_path,
                    "image_alt_text": item.alt_text,
                    "figure_ref_mentions": _extract_figure_refs(" ".join(filter(None, [previous_context, next_context, normalized_caption, local_note]))),
                    "source": str(source_path),
                    "source_name": source_path.name,
                    "file_type": source_path.suffix.lower(),
                    "previous_context": previous_context,
                    "next_context": next_context,
                },
            )
        )

    if panel_ids:
        blocks[-(group_size + 1)].metadata["panel_ids"] = panel_ids


def _flush_text_block(
    blocks: list[Document],
    buffer: list[str],
    source_path: Path,
    section: str,
) -> str:
    text = "\n".join(buffer).strip()
    if not text:
        buffer.clear()
        return ""
    # 提取正文中对图/表的引用，用于后续检索时建立交叉模态关联
    referenced_figures = _extract_figure_refs(text)
    referenced_panels = _extract_panel_refs(text)
    referenced_tables = _extract_table_refs(text)
    metadata: dict = {
        "modality": "text",
        "section": section,
        "section_label": section,
        "source": str(source_path),
        "source_name": source_path.name,
        "file_type": source_path.suffix.lower(),
    }
    if referenced_figures:
        metadata["referenced_figures"] = referenced_figures
    if referenced_panels:
        metadata["referenced_panels"] = referenced_panels
    if referenced_tables:
        metadata["referenced_tables"] = referenced_tables
    blocks.append(Document(page_content=text, metadata=metadata))
    buffer.clear()
    return _shorten_context(text)


def _parse_markdown_multimodal(path: Path) -> list[Document]:
    # 优先 UTF-8，失败时降级 Latin-1，避免混合编码文件崩溃
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        text = path.read_text(encoding="latin-1")
    lines = text.splitlines()                 #将 Markdown 文件按行分割成列表。
    blocks: list[Document] = []               #创建一个空列表，存解析出的所有文档块。
    buffer: list[str] = []                    #普通正文缓冲区。
    current_section = "root"                  #当前章节名称。如果还没读到标题，就在 root 下。
    figure_counter = 0                        #图片编号。
    figure_group_counter = 0                  #图片组编号。
    table_counter = 0                         #表格编号。
    last_text_context = ""                    #保存最近一次 flush 的正文摘要。后面表格、图片可以引用它作为前文。
    #这三个变量用来缓存“已经遇到但还没输出的图片组”。
    pending_figures: list[PendingFigureItem] = []
    pending_figure_group_id = ""
    pending_figure_previous_context = ""
    i = 0

    def flush_text_buffer() -> None:
        nonlocal last_text_context
        flushed_text = _flush_text_block(blocks, buffer, path, current_section)
        if flushed_text:
            last_text_context = flushed_text
    #负责把当前缓存的图片组真正发射出去。
    def flush_pending_figures(shared_caption: str, next_index: int) -> None:
        nonlocal pending_figures, pending_figure_group_id, pending_figure_previous_context
        if not pending_figures:
            return
        _emit_figure_group(
            blocks=blocks,
            items=pending_figures,
            source_path=path,
            section=current_section,
            figure_group_id=pending_figure_group_id,
            shared_caption=shared_caption,
            previous_context=pending_figure_previous_context,
            next_context=_peek_next_paragraph(lines, next_index),
        )
        pending_figures = []
        pending_figure_group_id = ""
        pending_figure_previous_context = ""

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        """
        
        """
        if pending_figures:
            if not stripped:
                i += 1
                continue
            #IMAGE_PATTERN = re.compile(r"!\[(.*?)\]\((.*?)\)")
            image_match = IMAGE_PATTERN.search(stripped)
            if image_match:
                figure_counter += 1
                pending_figures.append(
                    PendingFigureItem(
                        figure_id=f"fig_{figure_counter}",
                        alt_text=image_match.group(1).strip(),
                        relative_image_path=image_match.group(2).strip(),
                        absolute_image_path=str((path.parent / image_match.group(2).strip()).resolve()),
                        local_notes=[],
                        panel_label=_extract_panel_label(image_match.group(1).strip(), image_match.group(2).strip()),
                    )
                )
                i += 1
                continue
            FIGURE_CAPTION_PATTERN = re.compile(
    r"^(fig(?:ure)?\.?|scheme\.?|photo\.?|图|附图|示意图)\s*\d+",
    re.IGNORECASE,
)
            if FIGURE_CAPTION_PATTERN.match(stripped):
                caption_lines = [stripped]
                j = i + 1
                while j < len(lines):
                    candidate = lines[j].strip()
                    if not candidate:
                        break
                    if (
                        IMAGE_PATTERN.search(candidate)
                        or candidate.lower().startswith("<table")
                        or GFM_TABLE_ROW.match(candidate)
                        or HEADING_PATTERN.match(candidate) #HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.*)$")
                    ):
                        break
                    caption_lines.append(candidate)
                    j += 1

                flush_pending_figures(" ".join(caption_lines).strip(), j)
                i = j
                continue
            #HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.*)$")
            if stripped.lower().startswith("<table") or GFM_TABLE_ROW.match(stripped) or HEADING_PATTERN.match(stripped):
                flush_pending_figures("", i)
                continue

            if _looks_like_figure_note(stripped):
                pending_figures[-1].local_notes.append(stripped)
                pending_figures[-1].panel_label = pending_figures[-1].panel_label or _extract_panel_label(stripped)
                i += 1
                continue

            flush_pending_figures("", i)
            continue

        heading_match = HEADING_PATTERN.match(stripped)
        if heading_match:
            flush_text_buffer()
            current_section = heading_match.group(2).strip()
            buffer.append(stripped)
            i += 1
            continue

        # ── 公式块：$$ ... $$ 或 \[ ... \] ─────────────────────────────
        if EQUATION_BLOCK_START.match(stripped):
            flush_text_buffer()
            equation_lines: list[str] = []
            i += 1
            while i < len(lines):
                eq_line = lines[i]
                if EQUATION_BLOCK_END.match(eq_line.strip()):
                    i += 1
                    break
                equation_lines.append(eq_line)
                i += 1
            equation_text = "\n".join(equation_lines).strip()
            if equation_text:
                eq_variables = _extract_equation_variables(equation_text)
                eq_var_meanings = _match_variable_meanings(eq_variables, last_text_context)
                blocks.append(
                    Document(
                        page_content=f"Equation: {equation_text}\nContext: {last_text_context}",
                        metadata={
                            "modality": "equation",
                            "section": current_section,
                            "section_label": current_section,
                            "equation_latex": equation_text,
                            "equation_variables": eq_variables,
                            "equation_variable_meanings": eq_var_meanings,
                            "previous_context": last_text_context,
                            "source": str(path),
                            "source_name": path.name,
                            "file_type": path.suffix.lower(),
                        },
                    )
                )
            continue

        # ── GFM 管道表格：| col | col | ─────────────────────────────────
        if GFM_TABLE_ROW.match(stripped):
            flush_text_buffer()
            gfm_lines = [line]
            i += 1
            while i < len(lines):
                next_stripped = lines[i].strip()
                if GFM_TABLE_ROW.match(next_stripped) or GFM_SEPARATOR_ROW.match(next_stripped):
                    gfm_lines.append(lines[i])
                    i += 1
                else:
                    break
            table_counter += 1
            table_text, table_info = _gfm_table_to_text(gfm_lines)
            next_context = _peek_next_paragraph(lines, i)
            blocks.append(
                Document(
                    page_content=_compose_table_text(
                        table_text=table_text,
                        section=current_section,
                        previous_context=last_text_context,
                        next_context=next_context,
                    ),
                    metadata={
                        "modality": "table",
                        "table_id": f"table_{table_counter}",
                        "evidence_group_id": f"table_{table_counter}",
                        "section": current_section,
                        "section_label": current_section,
                        "table_raw": "\n".join(gfm_lines),
                        "table_text": table_text,
                        "table_headers": table_info["table_headers"],
                        "table_rows": table_info["table_rows"],
                        "table_kind": table_info["table_kind"],
                        "table_row_count": table_info["table_row_count"],
                        "table_header_rows": table_info["table_header_rows"],
                        "table_header_depth": table_info["table_header_depth"],
                        "table_column_count": table_info["table_column_count"],
                        "table_schema": table_info.get("table_schema", []),
                        "table_unit_map": table_info.get("table_unit_map", {}),
                        "table_entity_columns": table_info.get("table_entity_columns", []),
                        "previous_context": last_text_context,
                        "next_context": next_context,
                        "source": str(path),
                        "source_name": path.name,
                        "file_type": path.suffix.lower(),
                    },
                )
            )
            continue

        if stripped.lower().startswith("<table"):
            flush_text_buffer()
            table_lines = [line]
            i += 1
            while i < len(lines) and "</table>" not in table_lines[-1].lower():
                table_lines.append(lines[i])
                i += 1
            if i < len(lines) and "</table>" not in table_lines[-1].lower():
                table_lines.append(lines[i])
                i += 1
            table_counter += 1
            table_html = "\n".join(table_lines)
            table_text, table_info = _html_table_to_text(table_html)
            next_context = _peek_next_paragraph(lines, i)
            blocks.append(
                Document(
                    page_content=_compose_table_text(
                        table_text=table_text,
                        section=current_section,
                        previous_context=last_text_context,
                        next_context=next_context,
                    ),
                    metadata={
                        "modality": "table",
                        "table_id": f"table_{table_counter}",
                        "evidence_group_id": f"table_{table_counter}",
                        "section": current_section,
                        "section_label": current_section,
                        "table_html": table_html,
                        "table_text": table_text,
                        "table_headers": table_info["table_headers"],
                        "table_rows": table_info["table_rows"],
                        "table_kind": table_info["table_kind"],
                        "table_row_count": table_info["table_row_count"],
                        "table_header_rows": table_info["table_header_rows"],
                        "table_header_depth": table_info["table_header_depth"],
                        "table_column_count": table_info["table_column_count"],
                        "table_schema": table_info.get("table_schema", []),
                        "table_unit_map": table_info.get("table_unit_map", {}),
                        "table_entity_columns": table_info.get("table_entity_columns", []),
                        "previous_context": last_text_context,
                        "next_context": next_context,
                        "source": str(path),
                        "source_name": path.name,
                        "file_type": path.suffix.lower(),
                    },
                )
            )
            continue

        image_match = IMAGE_PATTERN.search(stripped)
        if image_match:
            flush_text_buffer()
            if not pending_figures:
                figure_group_counter += 1
                pending_figure_group_id = f"fig_group_{figure_group_counter}"
                pending_figure_previous_context = last_text_context

            figure_counter += 1
            pending_figures.append(
                PendingFigureItem(
                    figure_id=f"fig_{figure_counter}",
                    alt_text=image_match.group(1).strip(),
                    relative_image_path=image_match.group(2).strip(),
                    absolute_image_path=str((path.parent / image_match.group(2).strip()).resolve()),
                    local_notes=[],
                    panel_label=_extract_panel_label(image_match.group(1).strip(), image_match.group(2).strip()),
                )
            )
            i += 1
            continue

        buffer.append(line)
        i += 1

    flush_pending_figures("", len(lines))
    flush_text_buffer()
    return _finalize_documents(blocks, path)


def load_file(path: Path) -> list[Document]:
    suffix = path.suffix.lower()
    if suffix == ".md":
        return _parse_markdown_multimodal(path)

    raise ValueError(f"Unsupported file type: {path.suffix} (only .md is supported)")


def load_documents(source_dir: Path) -> list[Document]:
    documents: list[Document] = []
    for path in list_source_files(source_dir):
        documents.extend(load_file(path))
    return documents
