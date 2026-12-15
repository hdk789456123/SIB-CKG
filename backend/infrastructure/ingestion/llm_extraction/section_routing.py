"""Explicit candidate routing policy for papers with front-positioned declarations.

The frozen ``router.route_paper`` remains the default for extraction and replay.
This module is opt-in and contains no client, cache mutation, or model invocation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.infrastructure.ingestion.llm_extraction.router import (
    _CAPTION,
    _IMAGE,
    _TABLE,
    RoutingResult,
    _route_body,
)
from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text

POLICY_VERSION = "section_aware_v2"
_ATX = re.compile(r"^(#{1,6})[ \t]+([^\n]*)$", re.MULTILINE)
_CAPTION_LINE = re.compile(r"^[ \t]*(?:fig(?:ure)?\.?\s*\d+|table\s*\d+)", re.IGNORECASE | re.MULTILINE)
_NUMBER = re.compile(r"^(?:\d+(?:\.\d+)*[.)]?|[IVXLCDM]+[.)])[ \t]+", re.IGNORECASE)
_ADMIN = re.compile(
    r"^(?:acknowledgements?|acknowledgments?|conflicts? of interest|"
    r"declaration of (?:competing )?interests?|competing interests?)(?:\s|$)", re.IGNORECASE,
)
_REFERENCES = re.compile(r"(?:references?|bibliography|literature cited)(?: and notes)?", re.IGNORECASE)
_BODY = re.compile(
    r"^(?:abstract|introduction|introduce|background|experimental|materials and methods|"
    r"methods|results|discussion|conclusions?)(?:\s|$)", re.IGNORECASE,
)


@dataclass(frozen=True)
class SectionExclusion:
    start: int
    end: int
    heading: str
    reason: str


@dataclass(frozen=True)
class FilteredPaper:
    text: str
    exclusions: tuple[SectionExclusion, ...]
    preserved_floats: tuple[PreservedFloat, ...] = ()
    policy_version: str = POLICY_VERSION


@dataclass(frozen=True)
class _Heading:
    start: int
    level: int
    title: str
    normalized: str


@dataclass(frozen=True)
class PreservedFloat:
    start: int
    end: int
    kind: str
    section_heading: str


def _floating_ranges(markdown: str, section: SectionExclusion) -> list[PreservedFloat]:
    """Keep detached captions/tables laid out among declarations or after references."""
    text = markdown[section.start:section.end]
    ranges = [(m.start(), m.end(), "table") for m in _TABLE.finditer(text)]
    for match in re.finditer(r"\S[\s\S]*?(?=\n[ \t]*\n|\Z)", text):
        content = normalize_scientific_text(_IMAGE.sub("", match.group()).strip())
        if _CAPTION.match(content):
            ranges.append((match.start(), match.end(), "caption"))
        else:
            # A panel label and image can share a block with the caption. The old
            # router removes the image first, exposing the caption as a new block.
            caption = _CAPTION_LINE.search(match.group())
            if caption is not None:
                ranges.append((match.start() + caption.start(), match.end(), "caption"))
    merged: list[tuple[int, int, str]] = []
    for start, end, kind in sorted(ranges):
        # Preserve paragraph separators so two detached captions do not concatenate.
        while start > 0 and text[start - 1] in " \t\r\n":
            start -= 1
        while end < len(text) and text[end] in " \t\r\n":
            end += 1
        if merged and start <= merged[-1][1]:
            previous = merged.pop()
            merged.append((previous[0], max(previous[1], end), kind if kind == previous[2] else "caption_and_table"))
        else:
            merged.append((start, end, kind))
    return [PreservedFloat(section.start + start, section.start + end, kind, section.heading)
            for start, end, kind in merged]


def filter_sections(markdown: str) -> FilteredPaper:
    """Remove administrative sections, preserving later body sections verbatim.

    ATX section levels determine the end of a declaration. A recognized body heading
    also resumes the body when OCR gives it an inconsistent, deeper heading level.
    Reference prose remains excluded. Explicit figure captions and HTML tables can
    float into declarations or past the references in publisher layouts; retain those
    blocks with their source offsets, without retaining the surrounding reference prose.
    """
    headings = []
    for match in _ATX.finditer(markdown):
        title = re.sub(r"[ \t]+#+[ \t]*$", "", match[2]).strip()
        normalized = _NUMBER.sub("", title).rstrip(" .:\t")
        headings.append(_Heading(match.start(), len(match[1]), title, normalized))
    reference = next((h for h in headings if _REFERENCES.fullmatch(h.normalized)), None)
    cutoff = reference.start if reference is not None else len(markdown)
    exclusions: list[SectionExclusion] = []
    for index, heading in enumerate(headings):
        if heading.start >= cutoff:
            break
        if exclusions and heading.start < exclusions[-1].end:
            continue
        if not _ADMIN.match(heading.normalized):
            continue
        end = cutoff
        for following in headings[index + 1:]:
            if following.start >= cutoff:
                break
            if following.level <= heading.level or _BODY.match(following.normalized):
                end = following.start
                break
        exclusions.append(SectionExclusion(heading.start, end, heading.title, "administrative_section"))
    if reference is not None:
        exclusions.append(SectionExclusion(reference.start, len(markdown), reference.title, "terminal_references"))
    coarse = exclusions
    exclusions = []
    floats: list[PreservedFloat] = []
    for section in coarse:
        cursor = section.start
        for kept in _floating_ranges(markdown, section):
            if cursor < kept.start:
                exclusions.append(SectionExclusion(cursor, kept.start, section.heading, section.reason))
            floats.append(kept)
            cursor = kept.end
        if cursor < section.end:
            exclusions.append(SectionExclusion(cursor, section.end, section.heading, section.reason))
    parts = []
    cursor = 0
    for excluded in exclusions:
        parts.append(markdown[cursor:excluded.start])
        cursor = excluded.end
    parts.append(markdown[cursor:])
    return FilteredPaper("".join(parts), tuple(exclusions), tuple(floats))


def route_paper_v2(paper_id: str, markdown: str, *, title: str = "") -> RoutingResult:
    """Run the opt-in section-aware candidate without changing legacy defaults."""
    return _route_body(paper_id, filter_sections(markdown).text, title=title)
