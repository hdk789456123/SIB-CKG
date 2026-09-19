from __future__ import annotations

import re
from typing import Any

from langchain_core.documents import Document

from backend.infrastructure.retrieval.metadata_extraction import (
    extract_metadata as retrieval_extract_metadata,
)

_ELEMENT_TOKEN = r"(?:Na|Li|Mn|Fe|Ni|Co|V|Ti|P|O|F|C|Al|Mg|Cu|Zn|Cr)"
FORMULA_PATTERN = re.compile(rf"\b{_ELEMENT_TOKEN}[A-Za-z0-9().\-\+]*\b")
_ELEMENT_SYMBOLS = ("Na", "Li", "Mn", "Fe", "Ni", "Co", "Ti", "Mg", "Cu", "Zn", "Cr", "Al", "V", "P", "O", "F", "C")
CAPACITY_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*mAh\s*g(?:-?1|[-−]\s*1)?", re.IGNORECASE)
RETENTION_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*%", re.IGNORECASE)
C_RATE_PATTERN = re.compile(r"\b(\d+(?:\.\d+)?)\s*C\b", re.IGNORECASE)
CYCLE_PATTERN = re.compile(r"\b(\d+)\s*cycles?\b", re.IGNORECASE)
TEMP_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*(?:°C|degC|C)\b")
CURRENT_DENSITY_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*(?:mA|A)\s*g(?:-?1|[-−]\s*1)?", re.IGNORECASE)
NUMBER_PATTERN = re.compile(r"[-+]?\d*\.?\d+(?:e[-+]?\d+)?", re.IGNORECASE)

# 词边界匹配 Na 元素，避免误匹配 natural/national/binary 等词
_NA_PATTERN = re.compile(r"\bNa\b")
_SODIUM_PATTERN = re.compile(r"\bsodium\b", re.IGNORECASE)

HEADER_ALIASES = {
    "material_name": ("material", "sample", "compound", "composition", "active material"),
    "formula": ("formula", "chemical formula", "composition"),
    "cathode_family": ("cathode type", "cathode family", "family", "family type", "framework"),
    "structure_type": ("structure", "crystal structure", "structure type", "structural type"),
    "dopant": ("doped", "dopant", "dopant element"),
    "synthesis_method": ("method", "synthesis", "preparation", "route"),
    "characterization_method": ("characterization", "characterization method", "analysis"),
    "capacity_mAh_g": ("capacity", "specific capacity", "discharge capacity", "reversible capacity"),
    "retention_pct": ("retention", "capacity retention"),
    "cycle_count": ("cycles", "cycle number", "cycle life"),
    "c_rate": ("rate", "c-rate", "rate capability"),
    "current_density": ("current density", "current", "density", "a g", "ma g"),
    "temperature_c": ("temperature", "temp"),
    "voltage_window": ("voltage", "window", "potential"),
    "electrolyte": ("electrolyte",),
}


def _extract_formulas(text: str) -> list[str]:
    formulas: list[str] = []
    seen: set[str] = set()
    for match in FORMULA_PATTERN.finditer(text):
        candidate = match.group(0).strip().rstrip(".,;:")
        if not candidate or candidate in seen:
            continue
        if not _is_formula_candidate(candidate):
            continue
        seen.add(candidate)
        formulas.append(candidate)
    return formulas[:10]


def _has_sodium_signal(text: str, formulas: list[str] | None = None) -> bool:
    if _SODIUM_PATTERN.search(text) or _NA_PATTERN.search(text):
        return True
    formula_candidates = formulas if formulas is not None else _extract_formulas(text)
    return any("Na" in formula for formula in formula_candidates)


def _consume_formula_group(candidate: str, index: int) -> int | None:
    for symbol in _ELEMENT_SYMBOLS:
        if not candidate.startswith(symbol, index):
            continue
        next_index = index + len(symbol)
        while next_index < len(candidate) and (candidate[next_index].isdigit() or candidate[next_index] == "."):
            next_index += 1
        return next_index
    return None


def _is_formula_candidate(candidate: str) -> bool:
    index = 0
    consumed_group = False

    while index < len(candidate):
        char = candidate[index]

        if char == "(":
            depth = 1
            inner_start = index + 1
            inner_end = inner_start
            while inner_end < len(candidate) and depth > 0:
                if candidate[inner_end] == "(":
                    depth += 1
                elif candidate[inner_end] == ")":
                    depth -= 1
                inner_end += 1
            if depth != 0:
                return False
            inner_text = candidate[inner_start:inner_end - 1]
            if not inner_text or not _is_formula_candidate(inner_text):
                return False
            index = inner_end
            while index < len(candidate) and (candidate[index].isdigit() or candidate[index] == "."):
                index += 1
            consumed_group = True
            continue

        next_index = _consume_formula_group(candidate, index)
        if next_index is not None:
            index = next_index
            consumed_group = True
            continue

        if char in "+-" and index == len(candidate) - 1 and consumed_group:
            index += 1
            continue

        return False

    return consumed_group


def _section_label(metadata: dict[str, Any]) -> str | None:
    return metadata.get("section_label") or metadata.get("section")


def _first_float(text: str) -> float | None:
    match = NUMBER_PATTERN.search(text)
    return float(match.group()) if match else None


def _extract_capacity_value(text: str) -> float | None:
    match = CAPACITY_PATTERN.search(text)
    if match:
        return float(match.group(1))
    return _first_float(text)


def _extract_retention_value(text: str) -> float | None:
    match = RETENTION_PATTERN.search(text)
    if match:
        return float(match.group(1))
    return _first_float(text)


def _extract_cycle_value(text: str) -> int | None:
    match = CYCLE_PATTERN.search(text)
    if match:
        return int(match.group(1))
    value = _first_float(text)
    return int(value) if value is not None else None


def _extract_rate_value(text: str) -> float | None:
    match = C_RATE_PATTERN.search(text)
    if match:
        return float(match.group(1))
    return _first_float(text)


def _extract_temperature_value(text: str) -> float | None:
    match = TEMP_PATTERN.search(text)
    if match:
        return float(match.group(1))
    return _first_float(text)


def _extract_current_density_value(text: str) -> float | None:
    match = CURRENT_DENSITY_PATTERN.search(text)
    if match:
        return float(match.group(1))
    return _first_float(text)


def _normalize_header(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _find_header_index(headers: list[str], aliases: tuple[str, ...]) -> int | None:
    normalized_headers = [_normalize_header(header) for header in headers]
    for index, header in enumerate(normalized_headers):
        if any(alias in header for alias in aliases):
            return index
    return None


def _get_row_value(row: list[str], headers: list[str], field_name: str) -> str | None:
    aliases = HEADER_ALIASES.get(field_name, ())
    if not aliases:
        return None
    index = _find_header_index(headers, aliases)
    if index is None or index >= len(row):
        return None
    value = row[index].strip()
    return value or None


def _get_schema_value(row: list[str], metadata: dict[str, Any], field_name: str) -> str | None:
    schema = metadata.get("table_schema", [])
    if not isinstance(schema, list):
        return None
    for column in schema:
        if not isinstance(column, dict) or column.get("field") != field_name:
            continue
        index = column.get("index")
        if not isinstance(index, int) or index >= len(row):
            continue
        value = str(row[index]).strip()
        return value or None
    return None


def _get_table_value(row: list[str], headers: list[str], metadata: dict[str, Any], field_name: str) -> str | None:
    return _get_schema_value(row, metadata, field_name) or _get_row_value(row, headers, field_name)


def _context_payload(metadata: dict[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    previous = metadata.get("previous_context")
    next_context = metadata.get("next_context")
    if previous or next_context:
        payload["context_window"] = {
            "previous": previous,
            "next": next_context,
        }
    if metadata.get("referenced_figures"):
        payload["referenced_figures"] = list(metadata["referenced_figures"])
    if metadata.get("referenced_panels"):
        payload["referenced_panels"] = list(metadata["referenced_panels"])
    if metadata.get("referenced_tables"):
        payload["referenced_tables"] = list(metadata["referenced_tables"])
    for key in ("evidence_group_id", "figure_id", "figure_group_id", "table_id", "panel_id", "panel_label"):
        if metadata.get(key) is not None:
            payload[key] = metadata.get(key)
    return payload


def _cathode_specific_table_fields(
    row_values: list[str],
    headers: list[str],
    metadata: dict[str, Any],
    base_text_metadata: dict[str, Any],
) -> dict[str, Any]:
    fields = {
        "cathode_family": _get_table_value(row_values, headers, metadata, "cathode_family") or base_text_metadata.get("cathode_family"),
        "structure_type": _get_table_value(row_values, headers, metadata, "structure_type") or base_text_metadata.get("structure_type"),
        "dopant": _get_table_value(row_values, headers, metadata, "dopant") or base_text_metadata.get("dopant"),
        "synthesis_method": _get_table_value(row_values, headers, metadata, "synthesis_method") or base_text_metadata.get("synthesis_method"),
        "characterization_method": _get_table_value(row_values, headers, metadata, "characterization_method") or base_text_metadata.get("characterization_method"),
        "voltage_window": _get_table_value(row_values, headers, metadata, "voltage_window") or base_text_metadata.get("voltage_window"),
    }
    return {key: value for key, value in fields.items() if value is not None}


def _extract_table_records(document: Document) -> list[dict[str, Any]]:
    metadata = document.metadata
    headers = [str(header) for header in metadata.get("table_headers", [])]
    rows = metadata.get("table_rows", [])
    table_kind = metadata.get("table_kind")

    records: list[dict[str, Any]] = []
    if table_kind == "matrix" and headers and rows:
        for row_index, row in enumerate(rows):
            if not any(str(cell).strip() for cell in row):
                continue
            row_values = [str(cell).strip() for cell in row]
            merged_text = "; ".join(
                f"{header}={value}" for header, value in zip(headers, row_values, strict=False) if header and value
            )
            base_text = merged_text or document.page_content
            context_text = document.page_content or base_text
            base_text_metadata = retrieval_extract_metadata(context_text)
            material_name = _get_table_value(row_values, headers, metadata, "material_name")
            formula = _get_table_value(row_values, headers, metadata, "formula")
            if not formula and material_name:
                formulas = _extract_formulas(material_name)
                formula = formulas[0] if formulas else None
            sodium_signal_text = " ".join(filter(None, [context_text, material_name, formula]))
            record = {
                "source": metadata.get("source"),
                "source_name": metadata.get("source_name"),
                "page": metadata.get("page"),
                "section_label": _section_label(metadata),
                "table_id": metadata.get("table_id"),
                "table_row_index": row_index,
                "evidence_type": "table",
                "evidence_modality": "table",
                "evidence_text": base_text,
                "material_system": "sodium-ion" if _has_sodium_signal(sodium_signal_text) else None,
                "material_name": material_name,
                "formula": formula,
                "capacity_mAh_g": _extract_capacity_value(_get_table_value(row_values, headers, metadata, "capacity_mAh_g") or ""),
                "retention_pct": _extract_retention_value(_get_table_value(row_values, headers, metadata, "retention_pct") or ""),
                "cycle_count": _extract_cycle_value(_get_table_value(row_values, headers, metadata, "cycle_count") or ""),
                "c_rate": _extract_rate_value(_get_table_value(row_values, headers, metadata, "c_rate") or ""),
                "current_density": _extract_current_density_value(_get_table_value(row_values, headers, metadata, "current_density") or ""),
                "temperature_c": _extract_temperature_value(_get_table_value(row_values, headers, metadata, "temperature_c") or ""),
                "electrolyte": _get_table_value(row_values, headers, metadata, "electrolyte"),
                "table_headers": headers,
                "table_row_values": row_values,
                "table_schema": metadata.get("table_schema", []),
            }
            record.update(_cathode_specific_table_fields(row_values, headers, metadata, base_text_metadata))
            record.update(_context_payload(metadata))
            records.append(record)

        return records

    if table_kind == "key_value" and rows:
        key_values = {str(row[0]).strip(): str(row[1]).strip() for row in rows if len(row) >= 2}
        records.append(
            {
                "source": metadata.get("source"),
                "source_name": metadata.get("source_name"),
                "page": metadata.get("page"),
                "section_label": _section_label(metadata),
                "table_id": metadata.get("table_id"),
                "evidence_type": "table",
                "evidence_modality": "table",
                "evidence_text": document.page_content,
                "table_key_values": key_values,
                "table_headers": [],
                "table_row_values": rows,
                **_cathode_specific_table_fields([], [], metadata, retrieval_extract_metadata(document.page_content)),
                **_context_payload(metadata),
            }
        )
    return records


def enrich_documents(documents: list[Document]) -> tuple[list[Document], list[dict[str, Any]]]:
    enriched: list[Document] = []
    extraction_rows: list[dict[str, Any]] = []

    for document in documents:
        metadata = dict(document.metadata)
        modality = str(metadata.get("modality", "text")).lower()

        extracted = retrieval_extract_metadata(document.page_content)
        metadata.update(
            {
                key: value
                for key, value in extracted.items()
                if value is not None and (not isinstance(value, list) or len(value) > 0)
            }
        )
        enriched_document = Document(page_content=document.page_content, metadata=metadata)
        enriched.append(enriched_document)

        if modality == "table":
            table_records = _extract_table_records(enriched_document)
            if table_records:
                extraction_rows.extend(table_records)
                continue

        row = {
            "source": metadata.get("source"),
            "source_name": metadata.get("source_name"),
            "page": metadata.get("page"),
            "section_label": _section_label(metadata),
            "evidence_type": modality,
            "evidence_modality": modality,
            "evidence_text": enriched_document.page_content,
        }
        row.update(extracted)
        row.update(_context_payload(metadata))
        extraction_rows.append(row)

    return enriched, extraction_rows
