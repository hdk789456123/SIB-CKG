"""Versioned, loss-auditable HTML unit rewriting for candidate extraction inputs.

Only complete supported unit/exponent pairs are rewritten. Charges, formula
subscripts, citation superscripts and incomplete exponents remain untouched.
The shared historical scientific-text normalizer is not changed.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass

_OPEN = r"<(?i:sup)\b[^>]*>"
_CLOSE = r"</(?i:sup)\s*>"
_MASS = re.compile(
    rf"(?<!\w)(?P<quantity>m\s*A[\s·⋅]*h|A[\s·⋅]*h|m\s*A|A|W[\s·⋅]*h)"
    rf"\s*[·⋅]?\s*(?P<mass>kg|g)\s*{_OPEN}(?P<power>[^<]*){_CLOSE}"
)
_DIFFUSION = re.compile(
    rf"(?<!\w)cm\s*{_OPEN}(?P<area>[^<]*){_CLOSE}"
    rf"\s*[·⋅]?\s*s\s*{_OPEN}(?P<time>[^<]*){_CLOSE}"
)
_DIFFUSION_PLAIN_AREA = re.compile(
    rf"(?<!\w)cm\s*2\s*[·⋅]?\s*s\s*{_OPEN}(?P<time>[^<]*){_CLOSE}"
)
_MASS_UNITS = {("mAh", "g"): "mAh/g", ("Ah", "g"): "Ah/g",
               ("mA", "g"): "mA/g", ("A", "g"): "A/g", ("Wh", "kg"): "Wh/kg"}


@dataclass(frozen=True)
class UnitReplacement:
    start: int
    end: int
    original: str
    replacement: str


@dataclass(frozen=True)
class UnitMarkupResult:
    text: str
    replacements: tuple[UnitReplacement, ...]


def _power(value: str) -> str:
    value = unicodedata.normalize("NFKC", html.unescape(value))
    value = value.translate(dict.fromkeys(map(ord, "‐‑‒–—―−﹣－"), "-"))
    return "".join(value.split())


def rewrite_html_units(text: str) -> UnitMarkupResult:
    matches: list[tuple[int, int, str]] = []
    for match in _MASS.finditer(text):
        quantity = re.sub(r"[\s·⋅]", "", match["quantity"])
        unit = _MASS_UNITS.get((quantity, match["mass"]))
        if unit is not None and _power(match["power"]) == "-1":
            matches.append((match.start(), match.end(), unit))
    for match in _DIFFUSION.finditer(text):
        if _power(match["area"]) == "2" and _power(match["time"]) == "-1":
            matches.append((match.start(), match.end(), "cm2/s"))
    for match in _DIFFUSION_PLAIN_AREA.finditer(text):
        if _power(match["time"]) == "-1":
            matches.append((match.start(), match.end(), "cm2/s"))
    parts, replacements = [], []
    cursor = 0
    for start, end, unit in sorted(matches):
        if start < cursor:
            continue
        parts.extend((text[cursor:start], unit))
        replacements.append(UnitReplacement(start, end, text[start:end], unit))
        cursor = end
    parts.append(text[cursor:])
    return UnitMarkupResult("".join(parts), tuple(replacements))
