"""DOI and title normalization used for de-duplication (plan v2, R1)."""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

_DOI = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>{}|\\^`\[\]]+)", re.IGNORECASE)
_DOI_PREFIXES = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
_TRAILING = ".,;:)]}'\""
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


_LINE_BROKEN_DOI = re.compile(r"(10\.\d{4,9}/\S*?[/.\-_])\s*\n\s*(?=[A-Za-z0-9])")


def is_plausible_doi(doi: str) -> bool:
    """Reject DOIs truncated by PDF line breaks (``10.1016/j.isci``, ``10.1149/1945-7111/``).

    A real suffix is at least 8 characters, contains a digit and does not end in a
    separator. This loses no real DOI we have seen and removes the false "duplicates"
    produced when several papers' DOIs are cut at the same journal prefix.
    """
    suffix = doi.split("/", 1)[1] if "/" in doi else ""
    return len(suffix) >= 8 and any(ch.isdigit() for ch in suffix) and not suffix.endswith(("/", ".", "-", "_"))


def normalize_doi(value: str | None) -> str | None:
    """Lower-case bare DOI (``10.1016/j.xxx``) or None (also None when implausible)."""
    if not value:
        return None
    text = _DOI_PREFIXES.sub("", value.strip())
    match = _DOI.search(text)
    if not match:
        return None
    doi = match.group(1).rstrip(_TRAILING)
    # Publisher PDFs often glue the DOI to following text ("...12345Received 3 May")
    doi = re.split(r"(?:Received|Accepted|Published|Available|Article|Contents)", doi)[0]
    doi = doi.lower().rstrip(_TRAILING)
    return doi if doi and is_plausible_doi(doi) else None


def extract_dois(text: str) -> list[str]:
    """DOIs in extracted PDF text, repairing DOIs split across a line break."""
    repaired = _LINE_BROKEN_DOI.sub(r"\1", text or "")
    seen: list[str] = []
    for match in _DOI.finditer(repaired):
        doi = normalize_doi(match.group(1))
        if doi and doi not in seen:
            seen.append(doi)
    return seen


def normalize_title(title: str | None) -> str:
    if not title:
        return ""
    text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii").lower()
    return _NON_ALNUM.sub(" ", text).strip()


def title_similarity(left: str | None, right: str | None) -> float:
    a, b = normalize_title(left), normalize_title(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()
