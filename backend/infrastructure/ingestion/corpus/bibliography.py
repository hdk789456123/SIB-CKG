"""Parse bibliography exports from Web of Science, Scopus and RIS (plan v2, R1).

Supported:
* WoS "Plain text file" (``FN Clarivate``... two-letter tags, ``ER`` record end)
* WoS "Tab-delimited file" (header row of two-letter tags)
* RIS (``TY  - JOUR`` ... ``ER  -``), also what Zotero / EndNote export
* Scopus CSV (``Title``, ``Year``, ``DOI``, ``Document Type`` ...)
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from pathlib import Path

from backend.infrastructure.ingestion.corpus.identifiers import normalize_doi


@dataclass
class BibRecord:
    title: str
    doi: str | None = None
    year: int | None = None
    journal: str = ""
    doc_type: str = ""
    abstract: str = ""
    authors: str = ""
    source_file: str = ""

    @property
    def is_review(self) -> bool:
        return "review" in self.doc_type.lower()


def _year(value: str | None) -> int | None:
    match = re.search(r"(19|20)\d{2}", value or "")
    return int(match.group(0)) if match else None


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-16", "gb18030", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_wos_plaintext(text: str) -> list[BibRecord]:
    records: list[BibRecord] = []
    fields: dict[str, list[str]] = {}
    tag = ""
    for line in text.splitlines():
        if line.startswith("ER"):
            if fields:
                records.append(_wos_fields_to_record(fields))
            fields, tag = {}, ""
            continue
        if len(line) >= 2 and line[:2].strip() and (len(line) == 2 or line[2] == " "):
            tag = line[:2]
            fields.setdefault(tag, []).append(line[3:].strip())
        elif line.startswith("   ") and tag:
            fields[tag].append(line.strip())
    return records


def _wos_fields_to_record(fields: dict[str, list[str]]) -> BibRecord:
    def joined(tag: str, sep: str = " ") -> str:
        return sep.join(fields.get(tag, [])).strip()

    return BibRecord(
        title=joined("TI"),
        doi=normalize_doi(joined("DI")),
        year=_year(joined("PY")),
        journal=joined("SO"),
        doc_type=joined("DT"),
        abstract=joined("AB"),
        authors=joined("AU", "; "),
    )


def parse_wos_tabdelimited(text: str) -> list[BibRecord]:
    reader = csv.DictReader(io.StringIO(text), delimiter="\t")
    return [
        BibRecord(
            title=(row.get("TI") or "").strip(),
            doi=normalize_doi(row.get("DI")),
            year=_year(row.get("PY")),
            journal=(row.get("SO") or "").strip(),
            doc_type=(row.get("DT") or "").strip(),
            abstract=(row.get("AB") or "").strip(),
            authors=(row.get("AU") or "").strip(),
        )
        for row in reader
        if (row.get("TI") or "").strip()
    ]


def parse_ris(text: str) -> list[BibRecord]:
    records: list[BibRecord] = []
    current: dict[str, list[str]] = {}
    for line in text.splitlines():
        match = re.match(r"^([A-Z][A-Z0-9])  -\s?(.*)$", line)
        if not match:
            continue
        tag, value = match.group(1), match.group(2).strip()
        if tag == "ER":
            if current:
                records.append(_ris_to_record(current))
            current = {}
            continue
        current.setdefault(tag, []).append(value)
    if current:
        records.append(_ris_to_record(current))
    return records


def _ris_to_record(fields: dict[str, list[str]]) -> BibRecord:
    def first(*tags: str) -> str:
        for tag in tags:
            if fields.get(tag):
                return fields[tag][0]
        return ""

    ris_type = first("TY")
    return BibRecord(
        title=first("TI", "T1"),
        doi=normalize_doi(first("DO", "DI")),
        year=_year(first("PY", "Y1", "DA")),
        journal=first("JO", "T2", "JF", "JA"),
        doc_type="Review" if ris_type == "RVIEW" else ris_type,
        abstract=first("AB", "N2"),
        authors="; ".join(fields.get("AU", []) or fields.get("A1", [])),
    )


def parse_scopus_csv(text: str) -> list[BibRecord]:
    reader = csv.DictReader(io.StringIO(text))
    return [
        BibRecord(
            title=(row.get("Title") or "").strip(),
            doi=normalize_doi(row.get("DOI")),
            year=_year(row.get("Year")),
            journal=(row.get("Source title") or "").strip(),
            doc_type=(row.get("Document Type") or "").strip(),
            abstract=(row.get("Abstract") or "").strip(),
            authors=(row.get("Authors") or "").strip(),
        )
        for row in reader
        if (row.get("Title") or "").strip()
    ]


def load_bibliography(path: Path) -> list[BibRecord]:
    """Detect the export format from content and parse it."""
    text = _read_text(path)
    head = text.lstrip()[:2000]
    if re.search(r"^TY  - ", head, re.MULTILINE):
        records = parse_ris(text)
    elif head.startswith("FN ") or re.search(r"^PT [A-Z]$", head, re.MULTILINE):
        records = parse_wos_plaintext(text)
    elif "\t" in head.splitlines()[0] and re.search(r"\bTI\b", head.splitlines()[0]):
        records = parse_wos_tabdelimited(text)
    elif "Title" in head.splitlines()[0] and "," in head.splitlines()[0]:
        records = parse_scopus_csv(text)
    else:
        raise ValueError(f"unrecognized bibliography format: {path}")
    for record in records:
        record.source_file = path.name
    return records
