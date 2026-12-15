"""Lightweight chemical-formula parsing and canonicalization for cathode materials.

Handles the spellings that appear in sodium-ion cathode papers:

* fractional stoichiometry: ``Na2/3Ni1/3Mn2/3O2`` == ``Na0.67Ni0.33Mn0.67O2``
* parentheses: ``Na3V2(PO4)3``, ``Na2Fe(SO4)2``
* hydrates / dots: ``Na2MnFe(CN)6·2H2O``
* LaTeX residue from MinerU: ``$\\mathrm{Na}_{2/3}...$``
* composite suffixes: ``Na3V2(PO4)3/C``, ``NVP@C`` -> base formula + ``composite`` tag

Formulas with symbolic stoichiometry (``NaxMnO2``, ``Na1-xMxO2``) are reported as
unparseable rather than guessed. pymatgen can replace this module later; the public
API (``parse_formula`` / ``canonical_formula`` / ``formulas_equivalent``) stays the same.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text

ELEMENTS: frozenset[str] = frozenset(
    ["H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne", "Na", "Mg", "Al", "Si", "P", "S", "Cl", "Ar", "K", "Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Ga", "Ge", "As", "Se", "Br", "Kr", "Rb", "Sr", "Y", "Zr", "Nb", "Mo", "Tc", "Ru", "Rh", "Pd", "Ag", "Cd", "In", "Sn", "Sb", "Te", "I", "Xe", "Cs", "Ba", "La", "Ce", "Pr", "Nd", "Pm", "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb", "Lu", "Hf", "Ta", "W", "Re", "Os", "Ir", "Pt", "Au", "Hg", "Tl", "Pb", "Bi", "Po", "At", "Rn", "Fr", "Ra", "Ac", "Th", "Pa", "U", "Np", "Pu"]
)

_AMOUNT = r"(?:\d+(?:\.\d+)?(?:/\d+(?:\.\d+)?)?|\.\d+)"
_TOKEN = re.compile(rf"([A-Z][a-z]?)({_AMOUNT})?|(\()|(\))({_AMOUNT})?|(\[)|(\])({_AMOUNT})?")
_COMPOSITE_SPLIT = re.compile(r"(?:@|/(?=[A-Za-z])|-(?=(?:C|rGO|CNT|G|NC)\b))")
_HYDRATE_SPLIT = re.compile(r"[·•∙*]")
_TOLERANCE = 0.02


@dataclass(frozen=True)
class ParsedFormula:
    raw: str
    base: str
    composition: dict[str, float]
    composite: tuple[str, ...] = field(default_factory=tuple)

    @property
    def canonical(self) -> str:
        return composition_to_string(self.composition)


def _amount(text: str | None) -> float:
    if not text:
        return 1.0
    if "/" in text:
        numerator, denominator = text.split("/", 1)
        return float(numerator) / float(denominator)
    return float(text)


def _parse_simple(formula: str) -> dict[str, float] | None:
    """Parse a formula without hydrate dots. Returns None if anything is unrecognized."""
    stack: list[dict[str, float]] = [{}]
    position = 0
    while position < len(formula):
        match = _TOKEN.match(formula, position)
        if match is None:
            return None
        element, element_amount, open_paren, close_paren, paren_amount, open_br, close_br, br_amount = (
            match.groups()
        )
        if element:
            if element not in ELEMENTS:
                return None
            stack[-1][element] = stack[-1].get(element, 0.0) + _amount(element_amount)
        elif open_paren or open_br:
            stack.append({})
        elif close_paren or close_br:
            if len(stack) == 1:
                return None
            group = stack.pop()
            multiplier = _amount(paren_amount if close_paren else br_amount)
            for symbol, count in group.items():
                stack[-1][symbol] = stack[-1].get(symbol, 0.0) + count * multiplier
        position = match.end()
    if len(stack) != 1 or not stack[0]:
        return None
    return stack[0]


def clean_formula_text(text: str) -> str:
    cleaned = normalize_scientific_text(text)
    cleaned = cleaned.replace("$", "").replace(" ", "")
    return cleaned.strip(".,;:")


def parse_formula(text: str) -> ParsedFormula | None:
    """Parse a cathode formula; returns None for symbolic or unrecognized formulas."""
    if not text or not text.strip():
        return None
    cleaned = clean_formula_text(text)
    parts = _COMPOSITE_SPLIT.split(cleaned)
    base, composite = parts[0], tuple(part for part in parts[1:] if part)
    if not base or not any(character.isdigit() for character in base):
        # Digit-free strings are almost always abbreviations (NVP, NFM, PB) that happen to
        # spell element symbols; they are resolved through the alias table, not parsed.
        return None

    total: dict[str, float] = {}
    for index, piece in enumerate(_HYDRATE_SPLIT.split(base)):
        if not piece:
            continue
        multiplier = 1.0
        if index > 0:
            leading = re.match(rf"^({_AMOUNT})", piece)
            if leading:
                multiplier = _amount(leading.group(1))
                piece = piece[leading.end() :]
        composition = _parse_simple(piece)
        if composition is None:
            return None
        for symbol, count in composition.items():
            total[symbol] = total.get(symbol, 0.0) + count * multiplier
    if not total:
        return None
    return ParsedFormula(raw=text, base=base, composition=total, composite=composite)


def composition_to_string(composition: dict[str, float]) -> str:
    """Deterministic string: elements in alphabetical order, amounts rounded to 3 decimals."""
    parts: list[str] = []
    for symbol in sorted(composition):
        amount = round(composition[symbol], 3)
        if abs(amount - 1.0) < 1e-9:
            parts.append(symbol)
        else:
            parts.append(f"{symbol}{amount:g}")
    return "".join(parts)


def canonical_formula(text: str) -> str | None:
    parsed = parse_formula(text)
    return parsed.canonical if parsed else None


def compositions_equivalent(
    left: dict[str, float], right: dict[str, float], *, tolerance: float = _TOLERANCE
) -> bool:
    if set(left) != set(right):
        return False
    return all(abs(left[symbol] - right[symbol]) <= tolerance for symbol in left)


def formulas_equivalent(left: str, right: str, *, tolerance: float = _TOLERANCE) -> bool:
    """True when both formulas parse to the same composition (within rounding tolerance)."""
    parsed_left, parsed_right = parse_formula(left), parse_formula(right)
    if parsed_left is None or parsed_right is None:
        return False
    return compositions_equivalent(
        parsed_left.composition, parsed_right.composition, tolerance=tolerance
    )
