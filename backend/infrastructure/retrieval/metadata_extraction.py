from __future__ import annotations

import re
from typing import Any

_ELEMENT_TOKEN = r"(?:Na|Li|Mn|Fe|Ni|Co|V|Ti|P|O|F|C|Al|Mg|Cu|Zn|Cr)"
_ELEMENT_SYMBOLS = ("Na", "Li", "Mn", "Fe", "Ni", "Co", "Ti", "Mg", "Cu", "Zn", "Cr", "Al", "V", "P", "O", "F", "C")

FORMULA_PATTERN = re.compile(rf"\b{_ELEMENT_TOKEN}[A-Za-z0-9().\-\+]*\b")
CAPACITY_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*mAh\s*g(?:-?1|[-−]\s*1)?", re.IGNORECASE)
RETENTION_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*%", re.IGNORECASE)
C_RATE_PATTERN = re.compile(r"\b(\d+(?:\.\d+)?)\s*C\b", re.IGNORECASE)
CYCLE_PATTERN = re.compile(r"\b(\d+)\s*cycles?\b", re.IGNORECASE)
TEMP_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*(?:°C|degC)\b", re.IGNORECASE)
_RETENTION_CONTEXT_PATTERNS = (
    re.compile(r"(?:capacity\s+)?retention[^.%\n]{0,40}?(\d+(?:\.\d+)?)\s*%", re.IGNORECASE),
    re.compile(r"(\d+(?:\.\d+)?)\s*%\s*(?:capacity\s+)?retention\b", re.IGNORECASE),
    re.compile(r"retain(?:s|ed|ing)?[^.%\n]{0,20}?(\d+(?:\.\d+)?)\s*%", re.IGNORECASE),
    re.compile(r"(\d+(?:\.\d+)?)\s*%[^.%\n]{0,10}?retain(?:ed|s|ing)?\b", re.IGNORECASE),
)
_LABELED_C_RATE_PATTERN = re.compile(r"\b(\d+(?:\.\d+)?)\s*C(?:\s*[- ]?\s*rate)\b", re.IGNORECASE)
_PLAIN_C_PATTERN = re.compile(r"\b(\d+(?:\.\d+)?)\s*C\b", re.IGNORECASE)

_NA_PATTERN = re.compile(r"\bNa\b")
_SODIUM_PATTERN = re.compile(r"\bsodium\b", re.IGNORECASE)
_DOPANT_PATTERN = re.compile(r"\b([A-Z][a-z]?)\s*(?:[-–— ]\s*)?doped\b", re.IGNORECASE)
_VOLTAGE_WINDOW_PATTERN = re.compile(r"\b(\d+(?:\.\d+)?)\s*[-–~]\s*(\d+(?:\.\d+)?)\s*V\b", re.IGNORECASE)

_STRUCTURE_PATTERNS = (
    ("P2", ("p2", "p2-type")),
    ("O3", ("o3", "o3-type")),
    ("NASICON", ("nasicon",)),
)

_SYNTHESIS_KEYWORDS = (
    "solid-state reaction",
    "sol-gel",
    "hydrothermal",
    "coprecipitation",
)

_CHARACTERIZATION_KEYWORDS = ("XRD", "SEM", "TEM", "XPS", "Raman", "EIS", "CV", "GCD")

_CATHODE_KEYWORDS = {
    "layered oxide": ("layered oxide", "p2-type", "o3-type", "p2/o3"),
    "prussian blue analog": ("prussian blue", "pba", "hexacyanoferrate"),
    "polyanion": ("polyanion", "nasicon", "phosphate", "pyrophosphate", "olivine"),
}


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
            inner_text = candidate[inner_start : inner_end - 1]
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


def _extract_formulas(text: str) -> list[str]:
    formulas: list[str] = []
    seen: set[str] = set()

    for match in FORMULA_PATTERN.finditer(text):
        candidate = match.group(0).strip().rstrip(".,;:")
        if not candidate or candidate in seen:
            continue
        if len(candidate) == 1:
            continue
        if not _is_formula_candidate(candidate):
            continue
        seen.add(candidate)
        formulas.append(candidate)

    return formulas[:10]


def _has_sodium_signal(text: str, formulas: list[str]) -> bool:
    if _SODIUM_PATTERN.search(text) or _NA_PATTERN.search(text):
        return True
    return any("Na" in formula for formula in formulas)


def _match_cathode_family(text: str) -> str | None:
    lowered = text.lower()
    for label, keywords in _CATHODE_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            return label
    return None


def _extract_structure_type(text: str) -> str | None:
    lowered = text.lower()
    for structure_type, keywords in _STRUCTURE_PATTERNS:
        if any(keyword in lowered for keyword in keywords):
            return structure_type
    return None


def _extract_dopant(text: str) -> str | None:
    match = _DOPANT_PATTERN.search(text)
    if match:
        return match.group(1).capitalize()
    return None


def _extract_voltage_window(text: str) -> str | None:
    match = _VOLTAGE_WINDOW_PATTERN.search(text)
    if match:
        return f"{match.group(1)}-{match.group(2)} V"
    return None


def _extract_synthesis_method(text: str) -> str | None:
    lowered = text.lower()
    for keyword in _SYNTHESIS_KEYWORDS:
        if keyword in lowered:
            return keyword
    return None


def _extract_characterization_method(text: str) -> str | None:
    methods = [keyword for keyword in _CHARACTERIZATION_KEYWORDS if re.search(rf"\b{re.escape(keyword)}\b", text, re.IGNORECASE)]
    return "; ".join(methods) if methods else None


def _extract_retention_values(text: str) -> list[float]:
    values: list[float] = []
    for pattern in _RETENTION_CONTEXT_PATTERNS:
        values.extend(float(match.group(1)) for match in pattern.finditer(text))
    return values


def _is_high_plain_c_rate(text: str, match: re.Match[str]) -> bool:
    context_before = text[max(0, match.start() - 64) : match.start()].lower()
    context_after = text[match.end() : min(len(text), match.end() + 64)].lower()

    if "rate capability" in context_before or "rate capability" in context_after:
        return True
    if re.search(r"\bc[- ]?rate\b", context_before) or re.search(r"\bc[- ]?rate\b", context_after):
        return True
    has_capacity_context = "mah" in context_before or "delivered" in context_before or "capacity" in context_before
    has_cycle_phrase = re.search(r"\bafter\s+\d+\s*cycles?\b", context_after) is not None
    return has_capacity_context and has_cycle_phrase


def _extract_c_rates(text: str) -> list[float]:
    values: list[float] = []
    labeled_spans: list[tuple[int, int]] = []
    for match in _LABELED_C_RATE_PATTERN.finditer(text):
        values.append(float(match.group(1)))
        labeled_spans.append(match.span())

    for match in C_RATE_PATTERN.finditer(text):
        if any(start <= match.start() and match.end() <= end for start, end in labeled_spans):
            continue
        value = float(match.group(1))
        if value > 10 and not _is_high_plain_c_rate(text, match):
            continue
        values.append(value)
    return values


def _extract_temperatures(text: str) -> list[float]:
    values = [float(match) for match in TEMP_PATTERN.findall(text)]
    labeled_spans = [match.span() for match in _LABELED_C_RATE_PATTERN.finditer(text)]
    values.extend(
        float(match.group(1))
        for match in _PLAIN_C_PATTERN.finditer(text)
        if not any(start <= match.start() and match.end() <= end for start, end in labeled_spans)
        if float(match.group(1)) > 10 and not _is_high_plain_c_rate(text, match)
    )
    return values


def extract_metadata(text: str) -> dict[str, Any]:
    formulas = _extract_formulas(text)
    capacities = [float(match) for match in CAPACITY_PATTERN.findall(text)]
    retentions = _extract_retention_values(text)
    c_rates = _extract_c_rates(text)
    cycles = [int(match) for match in CYCLE_PATTERN.findall(text)]
    temperatures = _extract_temperatures(text)

    return {
        "material_system": "sodium-ion" if _has_sodium_signal(text, formulas) else None,
        "cathode_family": _match_cathode_family(text),
        "formulas": formulas,
        "max_capacity_mAh_g": max(capacities) if capacities else None,
        "best_retention_pct": max(retentions) if retentions else None,
        "max_c_rate": max(c_rates) if c_rates else None,
        "max_cycle_count": max(cycles) if cycles else None,
        "temperature_c": temperatures[0] if temperatures else None,
        "structure_type": _extract_structure_type(text),
        "dopant": _extract_dopant(text),
        "voltage_window": _extract_voltage_window(text),
        "synthesis_method": _extract_synthesis_method(text),
        "characterization_method": _extract_characterization_method(text),
    }
