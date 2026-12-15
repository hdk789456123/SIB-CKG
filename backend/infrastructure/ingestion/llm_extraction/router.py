"""Chunk routing: send only evidence-bearing parts of a paper to the LLM (plan v2, R2).

A paper (MinerU ``full.md``) is split into blocks; only these are routed:

* **tables** (HTML -> Markdown rows), together with their caption when it precedes them;
* **figure / table captions**;
* **body paragraphs** that state a quantity with a unit of interest.

The reference list / acknowledgements are dropped. Routed blocks are packed into batches
under a character budget, each batch prefixed by a shared paper context (title, abstract and
abbreviation definitions) so the model can resolve sample labels such as "NMCP".

Every chunk carries a content hash, which is the unit for caching, grounding and the R7
train/test leakage guard.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Literal

from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text

ChunkModality = Literal["text", "table", "caption"]

_REFERENCES = re.compile(r"^#+\s*(?:references|acknowledg|conflicts? of interest)", re.IGNORECASE | re.MULTILINE)
_TABLE = re.compile(r"<table>.*?</table>", re.DOTALL | re.IGNORECASE)
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_CAPTION = re.compile(r"^(?:fig(?:ure)?\.?\s*\d+|table\s*\d+)", re.IGNORECASE)
_TABLE_CAPTION = re.compile(r"^table\s*\d+", re.IGNORECASE)
_HEADING = re.compile(r"^#+\s*(.+)$")
_ABSTRACT_HEADING = re.compile(r"^#+\s*abstract\b", re.IGNORECASE)
# Strong signals: units that only appear with electrochemical performance statements.
_STRONG_QUANTITY = re.compile(
    r"\d+(?:\.\d+)?(?:e-?\d+)?\s*(?:mAh/g|mA/g|A/g|Wh/kg|cm2/s)"
    r"|\b\d+\s*cycles?\b"
    r"|(?<![°~\d.])\b\d+(?:\.\d+)?\s?C\b(?!\s*/)",  # C-rate, not "650 °C"
    re.IGNORECASE,
)
# Weak signals count only next to the property they describe.
_CONTEXT_PERCENT = re.compile(
    r"(?:retention|retain|coulombic|efficiency|ICE)[^.]{0,80}?\d+(?:\.\d+)?\s*%"
    r"|\d+(?:\.\d+)?\s*%[^.]{0,80}?(?:retention|retain|coulombic|efficiency)",
    re.IGNORECASE,
)
_CONTEXT_VOLTAGE = re.compile(
    r"(?:average|working|operating|mean|discharge)\s+(?:voltage|potential)[^.]{0,40}?\d+(?:\.\d+)?\s*V\b",
    re.IGNORECASE,
)
# "Na4MnCr(PO4)3 (NMCP)" / "(denoted as NFM-Ti)". Whitespace before "(" is required so
# formula groups such as "Na4MnCr(PO4)3" are not mistaken for abbreviations.
_ABBREVIATION = re.compile(
    r"([A-Z][A-Za-z0-9./()\[\]·]{3,60})\s+\(\s*(?:denoted as |labeled as |labelled as |named |hereafter )?([A-Z][A-Za-z0-9\-]{1,15})\s*\)"
)


def has_performance_signal(text: str) -> bool:
    return bool(
        _STRONG_QUANTITY.search(text) or _CONTEXT_PERCENT.search(text) or _CONTEXT_VOLTAGE.search(text)
    )
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    paper_id: str
    index: int
    modality: ChunkModality
    text: str

    @property
    def chunk_id(self) -> str:
        return content_hash(self.text)


@dataclass
class PaperContext:
    paper_id: str
    title: str
    abstract: str
    abbreviations: dict[str, str] = field(default_factory=dict)

    def render(self, *, max_abstract_chars: int = 1500) -> str:
        lines = [f"Paper title: {self.title}"]
        if self.abstract:
            lines.append(f"Abstract: {self.abstract[:max_abstract_chars]}")
        if self.abbreviations:
            pairs = "; ".join(f"{short} = {full}" for short, full in self.abbreviations.items())
            lines.append(f"Abbreviations defined in the paper: {pairs}")
        return "\n".join(lines)


@dataclass
class Batch:
    paper_id: str
    chunks: list[Chunk]

    @property
    def text(self) -> str:
        return "\n\n".join(f"[{chunk.modality.upper()} #{chunk.index}]\n{chunk.text}" for chunk in self.chunks)

    @property
    def batch_id(self) -> str:
        return content_hash(self.text)


@dataclass
class RoutingResult:
    context: PaperContext
    chunks: list[Chunk]
    body_chars: int

    @property
    def routed_chars(self) -> int:
        return sum(len(chunk.text) for chunk in self.chunks)

    @property
    def routed_ratio(self) -> float:
        return self.routed_chars / self.body_chars if self.body_chars else 0.0


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.rows.append([])
        elif tag in {"td", "th"}:
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._cell is not None:
            if not self.rows:
                self.rows.append([])
            self.rows[-1].append(" ".join("".join(self._cell).split()))
            self._cell = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def table_html_to_markdown(html: str) -> str:
    parser = _TableParser()
    parser.feed(html)
    rows = [row for row in parser.rows if any(row)]
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    lines: list[str] = []
    for index, row in enumerate(rows):
        cells = [normalize_scientific_text(cell) for cell in row] + [""] * (width - len(row))
        lines.append("| " + " | ".join(cells) + " |")
        if index == 0:
            lines.append("|" + "---|" * width)
    return "\n".join(lines)


def strip_back_matter(markdown: str) -> str:
    match = _REFERENCES.search(markdown)
    return markdown[: match.start()] if match else markdown


def _extract_context(paper_id: str, blocks: list[str], fallback_title: str) -> PaperContext:
    title = fallback_title
    abstract = ""
    for index, block in enumerate(blocks):
        heading = _HEADING.match(block)
        if heading and not title:
            title = normalize_scientific_text(heading.group(1))
        if _ABSTRACT_HEADING.match(block) and index + 1 < len(blocks):
            abstract = normalize_scientific_text(blocks[index + 1])
            break
    if not abstract:
        # Many MinerU outputs have no "Abstract" heading: use the first long paragraph.
        for block in blocks[:20]:
            text = normalize_scientific_text(block)
            if len(text) > 250 and not _HEADING.match(block) and not _CAPTION.match(text):
                abstract = text
                break
    return PaperContext(paper_id=paper_id, title=title, abstract=abstract)


def find_abbreviations(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for match in _ABBREVIATION.finditer(text):
        full, short = match.group(1).strip(), match.group(2).strip()
        if short.lower() in {"fig", "figure", "table", "eq", "ref", "si"} or short in found:
            continue
        # Sample abbreviations stand for a composition: the long form must contain a digit
        # (rejects "Perdew-Burke-Ernzerhof (PBE)", "Instrument (MPI)").
        if not any(character.isdigit() for character in full):
            continue
        found[short] = full
    return found


def route_paper(paper_id: str, markdown: str, *, title: str = "") -> RoutingResult:
    # Preserve frozen legacy routing and cache keys. New section policies prepare
    # their own body and reuse only the evidence selection implementation below.
    return _route_body(paper_id, strip_back_matter(markdown), title=title)


def _route_body(paper_id: str, body: str, *, title: str = "") -> RoutingResult:
    tables: list[str] = []

    def _stash(match: re.Match[str]) -> str:
        tables.append(table_html_to_markdown(match.group(0)))
        return f"\n\n@@TABLE{len(tables) - 1}@@\n\n"

    body = _IMAGE.sub("", _TABLE.sub(_stash, body))
    blocks = [block.strip() for block in re.split(r"\n\s*\n", body) if block.strip()]
    context = _extract_context(paper_id, blocks, title)

    chunks: list[Chunk] = []
    normalized_body: list[str] = []
    pending_table_caption: str | None = None
    for index, block in enumerate(blocks):
        table_marker = re.fullmatch(r"@@TABLE(\d+)@@", block)
        if table_marker:
            table_text = tables[int(table_marker.group(1))]
            if table_text:
                if pending_table_caption:
                    table_text = f"{pending_table_caption}\n{table_text}"
                chunks.append(Chunk(paper_id, index, "table", table_text))
            pending_table_caption = None
            continue
        text = normalize_scientific_text(block)
        normalized_body.append(text)
        if _HEADING.match(block):
            continue
        if _CAPTION.match(text):
            if _TABLE_CAPTION.match(text):
                pending_table_caption = text  # attach to the following table
            chunks.append(Chunk(paper_id, index, "caption", text))
            continue
        pending_table_caption = None
        if has_performance_signal(text):
            chunks.append(Chunk(paper_id, index, "text", text))

    full_text = "\n".join(normalized_body)
    context.abbreviations = find_abbreviations(full_text)
    body_chars = len(full_text) + sum(len(table) for table in tables)
    return RoutingResult(context=context, chunks=chunks, body_chars=body_chars)


def pack_batches(paper_id: str, chunks: list[Chunk], *, char_budget: int) -> list[Batch]:
    """Greedy packing in document order; an oversized chunk becomes its own batch."""
    batches: list[Batch] = []
    current: list[Chunk] = []
    size = 0
    for chunk in chunks:
        length = len(chunk.text)
        if current and size + length > char_budget:
            batches.append(Batch(paper_id, current))
            current, size = [], 0
        current.append(chunk)
        size += length
    if current:
        batches.append(Batch(paper_id, current))
    return batches
