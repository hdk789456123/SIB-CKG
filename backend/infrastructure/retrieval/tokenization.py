"""Domain tokenizer for sparse (BM25) retrieval (plan v2, R4).

Fixes two defects of the old ``[A-Za-z0-9\\-\\+\\.]+`` tokenizer:

1. **Chinese queries produced no tokens** (CJK characters were dropped). CJK runs are now
   indexed as character unigrams + bigrams, the standard dependency-free approach for
   Chinese BM25 (jieba can be plugged in later behind the same function).
2. **formula spellings did not match** (``Na2/3Ni1/3Mn2/3O2`` vs ``Na0.67Ni0.33Mn0.67O2``).
   Every token that parses as a chemical formula additionally emits a canonical
   composition token ``chem:<canonical>`` (amounts rounded to 2 decimals) so both
   spellings meet in the index.

Text is passed through ``normalize_scientific_text`` first, so LaTeX residue from MinerU
(``N a _ { 2 / 3 }``) becomes ordinary tokens.
"""

from __future__ import annotations

import math
import re
from functools import lru_cache

from backend.infrastructure.graph.formula import parse_formula
from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text

_CJK = r"㐀-䶿一-鿿豈-﫿"
_TOKEN = re.compile(rf"[{_CJK}]+|[A-Za-z0-9][A-Za-z0-9\-\+\./()\[\]·]*")
_CJK_RUN = re.compile(rf"^[{_CJK}]+$")
_FORMULA_HINT = re.compile(r"[A-Z][a-z]?\d")
_STRIP = "-+./()[]·"


@lru_cache(maxsize=65536)
def _chem_token(token: str) -> str | None:
    if not _FORMULA_HINT.search(token):
        return None
    try:
        parsed = parse_formula(token)
    except (ArithmeticError, ValueError):
        return None
    if parsed is None:
        return None
    if any(not math.isfinite(amount) for amount in parsed.composition.values()):
        return None
    parts = []
    for symbol in sorted(parsed.composition):
        amount = round(parsed.composition[symbol], 2)
        parts.append(symbol if amount == 1 else f"{symbol}{amount:g}")
    return "chem:" + "".join(parts)


def _cjk_tokens(run: str) -> list[str]:
    tokens = list(run)
    tokens += [run[index : index + 2] for index in range(len(run) - 1)]
    return tokens


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for raw in _TOKEN.findall(normalize_scientific_text(text or "")):
        if _CJK_RUN.match(raw):
            tokens.extend(_cjk_tokens(raw))
            continue
        token = raw.strip(_STRIP)
        if not token:
            continue
        tokens.append(token.lower())
        chem = _chem_token(token)
        if chem is not None:
            tokens.append(chem)
    return tokens
