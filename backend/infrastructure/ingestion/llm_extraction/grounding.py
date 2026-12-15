"""Programmatic evidence grounding for extracted values (plan v2, R2 / ADR-3).

An LLM-extracted value is accepted only if

1. its ``evidence_quote`` occurs in the text that was actually sent to the model
   (exact match after normalization, or fuzzy match with similarity >= ``QUOTE_THRESHOLD``
   to tolerate whitespace / punctuation drift), and
2. the quote and its matched source chunk both contain the number (allowing the x1000
   conversions the prompt asks for, e.g. 0.13 Ah/g -> 130 mAh/g).

Status:
* ``pass``    quote found and the value is in both the quote and matched source
* ``partial`` quote found but the value is not in it (often a value computed or moved
              from elsewhere), or a weaker fuzzy match that does contain the value
* ``fail``    quote not found (fabricated or paraphrased evidence)

This check needs no second LLM call, is deterministic and auditable, and is what the
"grounded" variant (ablation D) filters on.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from backend.infrastructure.ingestion.llm_extraction.router import Chunk
from backend.infrastructure.ingestion.text_normalization import (
    extract_numbers,
    normalize_scientific_text,
)

GroundingStatus = Literal["pass", "partial", "fail"]

QUOTE_THRESHOLD = 0.90
WEAK_QUOTE_THRESHOLD = 0.75
VALUE_TOLERANCE = 0.005
# Fragments shorter than this, left over from splitting an abbreviated quote on "...", are
# too short to be evidence on their own (a unit, a lone number) and are not order-checked.
_MIN_FRAGMENT = 4
# An abbreviated quote must still carry some real text, or two stray words could score 1.0.
_MIN_MATCHED = 12
_UNIT_FACTORS = (1.0, 1000.0, 0.001)
_SQUASH = re.compile(r"[\s,;:()\[\]{}\"'`]+")
# Inline markup ("mAh g<sup>-1</sup>") carries no meaning for a similarity check and
# the tags survive the glyph cleanup as empty "<sup></sup>" once the ligature is gone.
_MARKUP = re.compile(r"<[^<>]{0,15}>")
# MinerU encodes ligatures from embedded fonts as private-use characters
# (e.g. the "fi" in "specific" survives as U+E103), while a model quoting
# the same sentence writes the Unicode ligature (U+FB01) or plain letters.
# Drop both forms so the same sentence compares equal either way.
_GLYPH_NOISE = re.compile("[\ue000-\uf8ff\ufb00-\ufb06]")


@dataclass(frozen=True)
class GroundingResult:
    status: GroundingStatus
    similarity: float
    value_in_quote: bool
    chunk: Chunk | None


def _squash(text: str) -> str:
    return _SQUASH.sub("", _MARKUP.sub("", _GLYPH_NOISE.sub("", text))).lower()


def _best_window_similarity(needle: str, haystack: str) -> float:
    """Max similarity of ``needle`` against same-length windows of ``haystack``."""
    return _best_window(needle, haystack)[0]


def _best_window(needle: str, haystack: str) -> tuple[float, int]:
    """Best similarity and the offset of the window that produced it."""
    if not needle or not haystack:
        return 0.0, 0
    if len(needle) >= len(haystack):
        return SequenceMatcher(None, needle, haystack, autojunk=False).ratio(), 0
    width = len(needle)
    step = max(1, width // 4)
    best, best_start = 0.0, 0
    for start in range(0, len(haystack) - width + step, step):
        window = haystack[start : start + width]
        ratio = SequenceMatcher(None, needle, window, autojunk=False).ratio()
        if ratio > best:
            best, best_start = ratio, start
            if best == 1.0:
                break
    return best, best_start


_ELLIPSIS = re.compile(r"\.{2,}|…")


def _ellipsis_similarity(needle: str, haystack: str) -> float:
    """Similarity for a quote the model abbreviated with ``...``.

    The prompt asks for a supporting quote, and models routinely elide the parts of a
    sentence they do not need — ``"deliver ... 137.0 ... mAh/g at ... 0.5 ... C"``. Compared
    as one contiguous string that can never clear the threshold, so a correct extraction is
    rejected for being abbreviated. Each surviving fragment must instead be found in the
    text, in order, which still rejects a quote stitched together from unrelated sentences
    (their order would not line up) or one that is mostly invented.

    Fragments shorter than ``_MIN_FRAGMENT`` (units, stray numbers) are ignored for the
    ordering test: they carry no evidence on their own and are covered by the value check.
    Returns 0.0 when the quote has no ellipsis or any fragment fails.
    """
    fragments = [part for part in _ELLIPSIS.split(needle) if len(part) >= _MIN_FRAGMENT]
    if len(fragments) < 2:
        return 0.0
    scores: list[float] = []
    matched = 0
    skipped = 0
    first_start: int | None = None
    last_end = 0
    cursor = 0
    for fragment in fragments:
        direct = haystack.find(fragment, cursor)
        if direct >= 0:
            ratio, start = 1.0, direct
        else:
            ratio, start = _best_window(fragment, haystack)
            if ratio < QUOTE_THRESHOLD or start < cursor:
                return 0.0
        if first_start is None:
            first_start = start
        else:
            skipped += start - last_end
        matched += len(fragment)
        last_end = start + len(fragment)
        cursor = last_end
        scores.append(ratio)
    # Abbreviation may elide a clause, not hop around the article: the text skipped between
    # quoted fragments must stay comparable to the text actually quoted. Without this a
    # handful of common words picked from anywhere in the passage would score 1.0.
    if first_start is None or matched < _MIN_MATCHED or skipped > matched:
        return 0.0
    return sum(scores) / len(scores)


def quote_similarity(quote: str, text: str) -> float:
    needle, haystack = _squash(normalize_scientific_text(quote)), _squash(text)
    if not needle:
        return 0.0
    if needle in haystack:
        return 1.0
    return max(
        _best_window_similarity(needle, haystack),
        _ellipsis_similarity(needle, haystack),
    )


def exact_quote_chunk_ids(quote: str, chunks: list[Chunk]) -> list[str]:
    """Return chunks containing a verbatim normalized quote.

    This locates text only. It deliberately does not check whether the quote supports a
    material/dopant/control claim, and it rejects abbreviated or merely fuzzy matches.
    """
    needle = _squash(normalize_scientific_text(quote))
    if len(needle) < _MIN_MATCHED:
        return []
    return [chunk.chunk_id for chunk in chunks if needle in _squash(chunk.text)]


def value_in_text(value: float, text: str, *, tolerance: float = VALUE_TOLERANCE) -> bool:
    for number in extract_numbers(normalize_scientific_text(text)):
        for factor in _UNIT_FACTORS:
            candidate = number * factor
            scale = max(abs(candidate), abs(value))
            if scale == 0 or abs(candidate - value) / scale <= tolerance:
                return True
    return False


def ground_value(value: float, evidence_quote: str, chunks: list[Chunk]) -> GroundingResult:
    best_chunk: Chunk | None = None
    best_similarity = 0.0
    for chunk in chunks:
        similarity = quote_similarity(evidence_quote, chunk.text)
        if similarity > best_similarity:
            best_similarity, best_chunk = similarity, chunk
            if similarity == 1.0:
                break
    in_quote = bool(evidence_quote) and value_in_text(value, evidence_quote)
    # The value must exist in the source text itself; otherwise a fabricated quote that
    # merely resembles a real sentence ("capacity of 150 mAh/g" vs "... 130 mAh/g") could
    # pass on structural similarity alone.
    in_source = best_chunk is not None and value_in_text(value, best_chunk.text)
    if best_similarity >= QUOTE_THRESHOLD and in_quote and in_source:
        status: GroundingStatus = "pass"
    elif best_similarity >= QUOTE_THRESHOLD and in_source:
        status = "partial"  # real quote, value taken from elsewhere in the passage
    elif best_similarity >= WEAK_QUOTE_THRESHOLD and in_quote and in_source:
        status = "partial"  # paraphrased quote, but the number is genuinely in the passage
    else:
        status = "fail"
    return GroundingResult(
        status=status,
        similarity=round(best_similarity, 4),
        value_in_quote=in_quote,
        chunk=best_chunk if best_similarity >= WEAK_QUOTE_THRESHOLD else None,
    )
