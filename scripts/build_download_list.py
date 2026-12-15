"""Turn WoS / Scopus / RIS exports into a prioritized, de-duplicated download list (plan v2, R1).

Records already in the corpus registry (same DOI, or title similarity >= 0.92) are dropped.
Remaining records get a priority (1 = download first):

    1  research article, 2018+, cathode family detected, family under-represented in corpus
    2  research article, 2018+
    3  research article, 2015-2017 (time span for the R4b hold-out validation)
    4  review (RAG corpus only, no performance extraction)
    5  probably off-topic (anode / electrolyte / Li-ion wording) - check before downloading

Usage:
    python scripts/build_download_list.py --export ~/Downloads/savedrecs.txt --export ~/Downloads/scopus.csv
Output: data/processed/download_todo.csv (open in Excel; import DOIs into Zotero).
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.corpus.bibliography import (  # noqa: E402
    BibRecord,
    load_bibliography,
)
from backend.infrastructure.ingestion.corpus.identifiers import (  # noqa: E402
    normalize_title,
    title_similarity,
)
from backend.infrastructure.ingestion.corpus.registry import load_registry  # noqa: E402

REGISTRY = PROJECT_ROOT / "data/processed/corpus_registry.jsonl"
OUT = PROJECT_ROOT / "data/processed/download_todo.csv"
TITLE_MATCH = 0.92

FAMILY_PATTERNS = {
    "pba": re.compile(r"prussian|hexacyano|\bPBAs?\b|ferrocyanide", re.IGNORECASE),
    "polyanion": re.compile(r"phosphate|NASICON|pyrophosphate|sulfate|silicate|fluorophosphate|\(PO4\)|P2O7|polyanion", re.IGNORECASE),
    "layered_oxide": re.compile(r"layered|\bP2\b|\bO3\b|\bP3\b|NaxMO2|transition[- ]metal oxide", re.IGNORECASE),
}
OFF_TOPIC = re.compile(r"\banode|hard carbon|electrolyte|lithium-ion|Li-ion|potassium|zinc-ion|separator", re.IGNORECASE)
CATHODE = re.compile(r"cathode|positive electrode", re.IGNORECASE)


def guess_family(record: BibRecord) -> str:
    text = f"{record.title} {record.abstract}"
    for family, pattern in FAMILY_PATTERNS.items():
        if pattern.search(text):
            return family
    return "unknown"


def priority(record: BibRecord, family: str, underrepresented: set[str]) -> int:
    text = f"{record.title} {record.abstract}"
    if OFF_TOPIC.search(record.title) and not CATHODE.search(record.title):
        return 5
    if record.is_review:
        return 4
    if record.year and record.year < 2018:
        return 3
    if family in underrepresented:
        return 1
    return 2 if CATHODE.search(text) else 5


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--export", action="append", required=True, help="WoS/Scopus/RIS export, repeatable")
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args(argv)

    entries = [entry for entry in load_registry(REGISTRY).values() if entry.is_primary]
    have_dois = {entry.doi for entry in entries if entry.doi}
    title_index: dict[str, list[str]] = {}
    for entry in entries:
        normalized = normalize_title(entry.title)
        if len(normalized) >= 20:
            title_index.setdefault(normalized[:20], []).append(entry.title)

    family_counts = Counter(entry.screen_family for entry in entries if entry.screen_label == "cathode_research")
    research_total = sum(family_counts[f] for f in ("layered_oxide", "polyanion", "pba")) or 1
    underrepresented = {f for f in ("layered_oxide", "polyanion", "pba") if family_counts[f] / research_total < 0.25}

    records: list[BibRecord] = []
    for path in args.export:
        loaded = load_bibliography(Path(path).expanduser())
        print(f"{path}: {len(loaded)} records")
        records += loaded

    seen_dois: set[str] = set()
    seen_titles: set[str] = set()
    rows: list[dict[str, object]] = []
    skipped = Counter()
    for record in records:
        normalized = normalize_title(record.title)
        if record.doi and (record.doi in have_dois):
            skipped["already_in_corpus_doi"] += 1
            continue
        if any(title_similarity(record.title, title) >= TITLE_MATCH for title in title_index.get(normalized[:20], [])):
            skipped["already_in_corpus_title"] += 1
            continue
        if (record.doi and record.doi in seen_dois) or normalized in seen_titles:
            skipped["duplicate_across_exports"] += 1
            continue
        if record.doi:
            seen_dois.add(record.doi)
        seen_titles.add(normalized)
        family = guess_family(record)
        rows.append(
            {
                "priority": priority(record, family, underrepresented),
                "family_guess": family,
                "year": record.year or "",
                "doc_type": record.doc_type,
                "title": record.title,
                "journal": record.journal,
                "doi": record.doi or "",
                "doi_url": f"https://doi.org/{record.doi}" if record.doi else "",
                "source_file": record.source_file,
                "downloaded": "",
            }
        )
    rows.sort(key=lambda row: (row["priority"], -(int(row["year"]) if row["year"] else 0)))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]) if rows else ["priority"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"corpus research papers by family: {dict(family_counts)}; under-represented: {sorted(underrepresented)}")
    print(f"skipped: {dict(skipped)}")
    print(f"to download: {len(rows)} by priority {dict(sorted(Counter(r['priority'] for r in rows).items()))} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
