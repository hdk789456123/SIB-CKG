"""Normalize scientific text emitted by PDF parsers (MinerU) into a canonical plain form.

MinerU renders many quantities as inline LaTeX, e.g. ``1000 mA $g ^ { - 1 }$`` or
``$1 . 5 \\ – 4 . 5 \\mathrm { V }$``. Regex extraction, evidence grounding and
evaluation all need the same canonical text, so every consumer should go through
:func:`normalize_scientific_text`.

Rules (applied in order):

1. Unicode dashes/minus signs become ``-``; non-breaking/thin spaces become spaces.
2. Inside ``$...$`` / ``$$...$$`` math segments: drop formatting commands
   (``\\mathrm``, ``\\mathbf`` ...), map symbol commands (``\\times`` -> ``×``),
   drop braces, ``^`` and ``_``, and remove all whitespace, so ``1 . 5`` -> ``1.5``
   and ``N a _ { 2 / 3 }`` -> ``Na2/3``.
3. Unit spellings are unified: ``mAh g-1`` / ``mA h g-1`` / ``mAh·g-1`` -> ``mAh/g``,
   ``mA g-1`` -> ``mA/g``, ``A g-1`` -> ``A/g``, ``Wh kg-1`` -> ``Wh/kg``.
4. Whitespace is collapsed.
"""

from __future__ import annotations

import re
import unicodedata

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−﹣－"), "-")
_SPACES = dict.fromkeys(map(ord, "       　"), " ")

_MATH_SEGMENT = re.compile(r"\$\$(.+?)\$\$|\$(.+?)\$", re.DOTALL)

_SYMBOL_COMMANDS = {
    "times": "×",
    "cdot": "·",
    "sim": "~",
    "approx": "≈",
    "pm": "±",
    "circ": "°",
    "degree": "°",
    "AA": "Å",
    "mu": "μ",
    "alpha": "α",
    "beta": "β",
    "gamma": "γ",
    "delta": "δ",
    "Delta": "Δ",
    "le": "≤",
    "leq": "≤",
    "ge": "≥",
    "geq": "≥",
    "%": "%",
    "rightarrow": "→",
    "to": "→",
}
_COMMAND = re.compile(r"\\([A-Za-z]+|%)")
_ESCAPED_SPACE = re.compile(r"\\[ ,;:!]")

# Unit unification (applied after math normalization). Order matters: longest first.
_UNIT_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bm\s?A\s?h\s*(?:/\s*g|·?\s*g\s*-\s*1)\b", re.IGNORECASE), "mAh/g"),
    (re.compile(r"\bA\s?h\s*(?:/\s*g|·?\s*g\s*-\s*1)\b"), "Ah/g"),
    (re.compile(r"\bW\s?h\s*(?:/\s*kg|·?\s*kg\s*-\s*1)\b", re.IGNORECASE), "Wh/kg"),
    (re.compile(r"\bmA\s*(?:/\s*g|·?\s*g\s*-\s*1)\b"), "mA/g"),
    (re.compile(r"\bA\s*(?:/\s*g|·?\s*g\s*-\s*1)\b"), "A/g"),
    (re.compile(r"\bcm\s*2\s*(?:/\s*s|·?\s*s\s*-\s*1)\b"), "cm2/s"),
)
_CASE_SENSITIVE_UNIT_RULES = tuple(
    (re.compile(pattern.pattern, pattern.flags & ~re.IGNORECASE), replacement)
    for pattern, replacement in _UNIT_RULES
)
_MULTISPACE = re.compile(r"[ \t]+")


_SIGN = r"([-+−–]?)"
_DIGITS = r"((?:\d\s*)+)"
# "2.5 \times 10^{-11}" -> "2.5e-11"
_SCI_WITH_MANTISSA = re.compile(
    rf"(\d+(?:\s*\.\s*\d+)?)\s*(?:\\times|×|\\cdot|·)\s*1\s*0\s*\^\s*\{{?\s*{_SIGN}\s*{_DIGITS}\}}?"
)
# "10^{-11}" -> "1e-11"
_SCI_BARE = re.compile(rf"(?<![\d.])1\s*0\s*\^\s*\{{?\s*{_SIGN}\s*{_DIGITS}\}}?")
# "10$^{-11}$" (base outside the math segment) -> "1e-11"
_SCI_SPLIT = re.compile(
    rf"(?:(\d+(?:\.\d+)?)\s*(?:×|\\times)\s*)?(?<![\d.])10\s*\$\s*\^\s*\{{?\s*{_SIGN}\s*{_DIGITS}\}}?\s*\$"
)


def _sign(text: str) -> str:
    return "-" if text in {"-", "−", "–"} else ""


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _scientific(text: str) -> str:
    def _with_mantissa(match: re.Match[str]) -> str:
        mantissa = _compact(match.group(1))
        return f"{mantissa}e{_sign(match.group(2))}{_compact(match.group(3))}"

    def _bare(match: re.Match[str]) -> str:
        return f"1e{_sign(match.group(1))}{_compact(match.group(2))}"

    text = _SCI_WITH_MANTISSA.sub(_with_mantissa, text)
    return _SCI_BARE.sub(_bare, text)


def _scientific_split(text: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        mantissa = match.group(1) or "1"
        return f"{mantissa}e{_sign(match.group(2))}{_compact(match.group(3))}"

    return _SCI_SPLIT.sub(_replace, text)


def _normalize_math(segment: str) -> str:
    segment = _ESCAPED_SPACE.sub(" ", segment)
    segment = _scientific(segment)

    def _command(match: re.Match[str]) -> str:
        name = match.group(1)
        return _SYMBOL_COMMANDS.get(name, "")

    segment = _COMMAND.sub(_command, segment)
    segment = segment.replace("{", "").replace("}", "").replace("^", "").replace("_", "")
    return re.sub(r"\s+", "", segment)


def normalize_math_segments(text: str) -> str:
    """Replace every ``$...$`` segment with its whitespace-free plain form."""

    def _replace(match: re.Match[str]) -> str:
        inner = match.group(1) if match.group(1) is not None else match.group(2)
        return _normalize_math(inner)

    return _MATH_SEGMENT.sub(_replace, text)


def unify_units(text: str, *, case_sensitive_units: bool = False) -> str:
    for pattern, replacement in (_CASE_SENSITIVE_UNIT_RULES if case_sensitive_units else _UNIT_RULES):
        text = pattern.sub(replacement, text)
    return text


def normalize_scientific_text(text: str, *, case_sensitive_units: bool = False) -> str:
    """Return a canonical plain-text form suitable for matching and grounding."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_SPACES)
    text = _scientific_split(text)
    text = text.translate(_DASHES)
    text = normalize_math_segments(text)
    # Stray LaTeX outside math delimiters (seen in MinerU output) gets the same treatment.
    if "\\" in text:
        text = _COMMAND.sub(lambda m: _SYMBOL_COMMANDS.get(m.group(1), ""), text)
    text = unify_units(text, case_sensitive_units=case_sensitive_units)
    text = _MULTISPACE.sub(" ", text)
    return text.strip()


_NUMBER = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
# Papers write small diffusion coefficients as "9.33 × 10-11" (the exponent typed as a plain
# number) about as often as "9.33e-11". Read as separate literals the pair comes out as
# 9.33, 10, 11 and never matches the value the extractor was asked to report, so grounding
# must see the composite number itself.
_SCI_TIMES_TEN = re.compile(
    r"[-+]?\d+(?:\.\d+)?\s*[×xX*]\s*10\s*\^?\s*(\{)?\s*([-+−]?\d+)\s*\}?"
)
# MinerU sometimes keeps the exponent in e-notation: "9.33 × 1e-11~cm2~s-1". The space is
# optional because a line break or markup can land between the coefficient and the exponent.
_SCI_TIMES_EXP = re.compile(r"[-+]?\d+(?:\.\d+)?\s*[×xX*]\s*(\d+(?:\.\d+)?[eE][-+−]?\d+)")
# "9.33 e-11" with no operator at all: the plain-number pass reads only the 9.33.
_SCI_SPACED_EXP = re.compile(r"(?<![\d.])([-+]?\d+(?:\.\d+)?)\s+[eE]\s*([-+−]?\d+)")


def extract_numbers(text: str) -> list[float]:
    """All numeric literals in already-normalized text (used by grounding checks).

    ``"<coefficient> × 10<exponent>"`` is returned as the single value it denotes, in place
    of the coefficient and exponent separately. Both forms are emitted when the source is
    ambiguous, so this only ever adds matches.
    """
    values: list[float] = []
    for match in _NUMBER.finditer(text):
        try:
            values.append(float(match.group(0)))
        except ValueError:
            continue
    for match in _SCI_TIMES_TEN.finditer(text):
        mantissa = _NUMBER.match(text, match.start())
        if mantissa is None:
            continue
        try:
            values.append(float(mantissa.group(0)) * 10.0 ** int(match.group(2).replace("−", "-")))
        except (ValueError, OverflowError):
            continue
    for match in _SCI_TIMES_EXP.finditer(text):
        mantissa = _NUMBER.match(text, match.start())
        if mantissa is None:
            continue
        try:
            values.append(float(mantissa.group(0)) * float(match.group(1).replace("−", "-")))
        except (ValueError, OverflowError):
            continue
    for match in _SCI_SPACED_EXP.finditer(text):
        try:
            values.append(float(match.group(1)) * 10.0 ** int(match.group(2).replace("−", "-")))
        except (ValueError, OverflowError):
            continue
    return values
