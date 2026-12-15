"""Unit-bearing numeric evidence, isolated from the historical grounding path.

This parser produces lexical candidates, not accepted measurements. It keeps exact
source offsets, SI case, and scalar/range roles, and never normalizes the input text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from typing import Literal

NUMERIC_EVIDENCE_VERSION = "unit_bearing_numeric_evidence_v1"
_SIGN = r"[+−–-]?"
_UNSIGNED_DECIMAL = r"(?:\d+(?:\.\d+)?|\.\d+)"
_DECIMAL = _SIGN + _UNSIGNED_DECIMAL
_SIGNED_EXP = r"[+−–-]\s*\d+"
_POWER = rf"(?:\^\s*\{{\s*{_SIGN}\s*\d+\s*\}}|\^\s*{_SIGN}\s*\d+|<(?i:sup)>\s*{_SIGN}\s*\d+\s*</(?i:sup)>|{_SIGNED_EXP})"
_TIMES = r"(?:×|\*|x|X|\\times)"
_NUMBER = rf"{_DECIMAL}(?:\s*{_TIMES}\s*10\s*{_POWER}|\s*[eE]\s*{_SIGN}\s*\d+)?"
_NEGATIVE_ONE = r"(?:[-−–]\s*1|\^\s*\{\s*[-−–]\s*1\s*\}|\^\s*[-−–]\s*1|⁻¹|<(?i:sup)>\s*[-−–]\s*1\s*</(?i:sup)>)"
_AREA_TWO = r"(?:2|\^\s*\{\s*2\s*\}|\^\s*2|²|<(?i:sup)>\s*2\s*</(?i:sup)>)"
_PER_GRAM = rf"(?:/\s*g|[·⋅]?\s*g\s*{_NEGATIVE_ONE})"
_PER_KG = rf"(?:/\s*kg|[·⋅]?\s*kg\s*{_NEGATIVE_ONE})"
_UNIT_RULES = (
    ("mAh/g", rf"m\s*A\s*h\s*{_PER_GRAM}"),
    ("Ah/g", rf"A\s*h\s*{_PER_GRAM}"),
    ("mA/g", rf"m\s*A\s*{_PER_GRAM}"),
    ("A/g", rf"A\s*{_PER_GRAM}"),
    ("Wh/kg", rf"W\s*h\s*{_PER_KG}"),
    ("cm2/s", rf"cm\s*{_AREA_TWO}\s*(?:/\s*s|[·⋅]?\s*s\s*{_NEGATIVE_ONE})"),
    ("°C", r"°\s*C"),
    ("%", r"%"),
    ("V", r"V"),
    ("C", r"C"),
)
_UNITS = "(?:" + "|".join(pattern for _, pattern in _UNIT_RULES) + ")"
_UNIT_PATTERNS = [(unit, re.compile(pattern)) for unit, pattern in _UNIT_RULES]
_QUANTITY = re.compile(
    rf"(?P<first>{_NUMBER})(?:\s*(?P<first_unit>{_UNITS})?\s*"
    rf"(?P<separator>to|[-−–—~])\s*(?P<second>{_NUMBER}))?"
    rf"\s*(?P<unit>{_UNITS})(?![\w/⁻^+−–·⋅*-]|\.\w)"
)
_PLAIN = re.compile(rf"(?P<mantissa>{_DECIMAL})")
_EXPONENTIAL = re.compile(rf"(?P<mantissa>{_DECIMAL})\s*[eE]\s*(?P<exponent>{_SIGN}\s*\d+)")
_PRODUCT = re.compile(rf"(?P<mantissa>{_DECIMAL})\s*{_TIMES}\s*10\s*(?P<power>{_POWER})")
_GLUED_CONTEXT = re.compile(
    r"(?<![\w-])(?P<property>capacity retention|retention|capacity|(?:average )?voltage|"
    r"energy density|diffusion coefficient|(?:initial )?coulombic efficiency)\s+of$",
    re.IGNORECASE,
)
_CONTEXT_UNITS = {
    "capacity retention": {"%"}, "retention": {"%"}, "capacity": {"mAh/g", "Ah/g"},
    "voltage": {"V"}, "average voltage": {"V"}, "energy density": {"Wh/kg"},
    "diffusion coefficient": {"cm2/s"}, "coulombic efficiency": {"%"},
    "initial coulombic efficiency": {"%"},
}
_UNSUPPORTED_PREFIX = re.compile(
    r"\b(?:approximately|approx\.?|about|around|roughly|near|ca\.?|at least|at most|"
    r"up to|greater than|less than|more than|below|above)\s*$|"
    r"\bbetween\b[^.!?;\n]{0,80}\band\s*$", re.IGNORECASE,
)


@dataclass(frozen=True)
class EvidenceNumber:
    value: Decimal
    role: Literal["scalar", "first_endpoint", "second_endpoint"]
    start: int
    end: int
    raw: str


@dataclass(frozen=True)
class NumericEvidence:
    unit: str
    kind: Literal["scalar", "range"]
    numbers: tuple[EvidenceNumber, ...]
    start: int
    end: int
    raw: str
    unit_start: int
    unit_end: int


def _decimal(raw: str) -> Decimal | None:
    if len(raw) > 160:
        return None
    raw = raw.translate(str.maketrans({"−": "-", "–": "-"}))
    plain, exponential, product = _PLAIN.fullmatch(raw), _EXPONENTIAL.fullmatch(raw), _PRODUCT.fullmatch(raw)
    exponent = "0"
    if plain:
        mantissa = plain["mantissa"]
    elif exponential:
        mantissa, exponent = exponential["mantissa"], exponential["exponent"]
    elif product:
        mantissa = product["mantissa"]
        power = re.sub(r"</?sup>|[\^{}\s]", "", product["power"], flags=re.IGNORECASE)
        exponent = power
    else:
        return None
    exponent = "".join(exponent.split())
    try:
        if len(mantissa) > 64 or len(exponent) > 5 or abs(int(exponent)) > 308:
            return None
        value = Decimal(f"{mantissa}e{exponent}")
    except (InvalidOperation, ValueError):
        return None
    return value if value.is_finite() else None


def _left_allowed(text: str, start: int, unit: str) -> bool:
    if start == 0:
        return True
    before = text[:start]
    immediate = before[-1]
    if immediate.isalnum() or immediate == "_":
        context = _GLUED_CONTEXT.search(before)
        return context is not None and unit in _CONTEXT_UNITS[context["property"].lower()]
    # Do not salvage fragments of malformed exponents, identifiers, inequalities,
    # approximation expressions, or uncertainty values as independent scalars.
    if immediate in ".+−–-×*":
        return False
    stripped = before.rstrip()
    if _UNSUPPORTED_PREFIX.search(before):
        return False
    if re.search(r"\d\s*[,/:]\s*$", before):
        return False
    if stripped.endswith(("×", "*", "^", "+", "−", "–", "-", "±", "<", ">", "≤", "≥", "≈", "~")):
        return False
    return re.search(r"(?:\b[xX]|\\times|</sup>)$", stripped, flags=re.IGNORECASE) is None


def parse_numeric_evidence(text: str) -> list[NumericEvidence]:
    """Parse explicit quantities without changing text or accepting scientific claims.

    Formats with missing exponents, units, operators or ambiguous boundaries are
    left unparsed. Scalar matches and the two endpoints of a range remain distinct.
    Units preserve SI case; ``Ah/g`` and ``mAh/g`` are not silently interchanged.
    """
    result = []
    for match in _QUANTITY.finditer(text):
        unit = next(unit for unit, pattern in _UNIT_PATTERNS if pattern.fullmatch(match["unit"]))
        if match["first_unit"] is not None and not any(
            name == unit and pattern.fullmatch(match["first_unit"]) for name, pattern in _UNIT_PATTERNS
        ):
            continue
        if not _left_allowed(text, match.start(), unit):
            continue
        if re.match(r"\s*(?:±|\+\s*/\s*-)", text[match.end():]):
            continue
        groups = ("first", "second") if match["second"] is not None else ("first",)
        values = [_decimal(match[group]) for group in groups]
        if any(value is None for value in values):
            continue
        numbers = tuple(
            EvidenceNumber(
                value=value,
                role="scalar" if len(groups) == 1 else "first_endpoint" if index == 0 else "second_endpoint",
                start=match.start(group), end=match.end(group), raw=match[group],
            )
            for index, (group, value) in enumerate(zip(groups, values, strict=True))
        )
        result.append(NumericEvidence(
            unit=unit, kind="range" if len(groups) == 2 else "scalar", numbers=numbers,
            start=match.start(), end=match.end(), raw=match.group(0),
            unit_start=match.start("unit"), unit_end=match.end("unit"),
        ))
    # A repeated unit must not turn each end of "1.5 V to 4.5 V" into a scalar.
    # Mixed-unit intervals and chains are left unsupported as complete groups.
    merged = []
    index = 0
    while index < len(result):
        end = index + 1
        while end < len(result) and text[result[end - 1].end:result[end].start].strip() in {"to", "-", "–", "—", "~"}:
            end += 1
        group = result[index:end]
        if len(group) == 1:
            merged.append(group[0])
        elif len(group) == 2 and all(item.kind == "scalar" for item in group) and group[0].unit == group[1].unit:
            first, second = group
            merged.append(NumericEvidence(
                unit=first.unit, kind="range",
                numbers=(replace(first.numbers[0], role="first_endpoint"), replace(second.numbers[0], role="second_endpoint")),
                start=first.start, end=second.end, raw=text[first.start:second.end],
                unit_start=second.unit_start, unit_end=second.unit_end,
            ))
        index = end
    return merged
