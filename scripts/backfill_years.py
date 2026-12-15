"""Backfill publication years from OpenAlex (plan v2, R3 / thesis chapter 4).

The chapter-4 trend figure needs a year per paper. The registry carries 2208 DOIs but no
year field. OpenAlex supports 50 DOIs per request, so 2208 DOIs cost only ~45 requests
instead of 2208 sequential Crossref calls.

Years are written to ``data/processed/publication_years.jsonl`` and consumed by
``analyze_kg.py``; the registry itself stays unchanged.

Usage:
    python scripts/backfill_years.py --dry-run
    python scripts/backfill_years.py                # all primary papers with a DOI
    python scripts/backfill_years.py --limit 100    # smoke test
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REGISTRY = PROJECT_ROOT / "data/processed/corpus_registry.jsonl"
OUT = PROJECT_ROOT / "data/processed/publication_years.jsonl"

OPENALEX_URL = "https://api.openalex.org/works"
USER_AGENT = "SIB-CKG/1.0 (thesis metadata backfill; mailto:research@example.org)"
BATCH = 50


def _primary_papers() -> list[dict]:
    rows = []
    for line in REGISTRY.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        if entry.get("duplicate_of") or entry.get("parse_status") != "done":
            continue
        if entry.get("doi"):
            rows.append(entry)
    return rows


def _done() -> dict[str, dict]:
    if not OUT.exists():
        return {}
    result = {}
    for line in OUT.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            result[row["paper_id"]] = row
    return result


def _fetch_batch(dois: list[str], *, retries: int = 3) -> list[dict]:
    """Return OpenAlex works for a list of DOIs (up to BATCH at a time)."""
    filter_val = "|".join(dois)
    params = urllib.parse.urlencode({
        "filter": f"doi:{filter_val}",
        "per-page": str(BATCH),
        "select": "doi,publication_year,primary_location",
    })
    url = f"{OPENALEX_URL}?{params}"
    delay = 3.0
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp).get("results", [])
        except urllib.error.HTTPError as err:
            if err.code == 429 and attempt < retries:
                time.sleep(delay)
                delay *= 2
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt < retries:
                time.sleep(delay)
                delay *= 2
                continue
            raise
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--rate", type=float, default=5.0, help="requests per second")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    papers = _primary_papers()
    done = _done()
    todo = [p for p in papers if p["paper_id"] not in done]
    if args.limit:
        todo = todo[: args.limit]
    print(f"primary papers with DOI: {len(papers)}; already looked up: {len(done)}; to fetch: {len(todo)}")
    if args.dry_run:
        batches = (len(todo) + BATCH - 1) // BATCH
        print(f"would send {batches} batches at {args.rate} req/s (~{batches / args.rate:.0f}s)")
        return 0
    if not todo:
        print("nothing to do")
        return 0

    # Build DOI -> paper_id index (DOIs are lowercased for matching).
    doi_to_paper: dict[str, str] = {}
    for paper in todo:
        bare = paper["doi"].lower().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
        doi_to_paper[bare] = paper["paper_id"]
        doi_to_paper[paper["doi"].lower()] = paper["paper_id"]

    interval = 1.0 / max(args.rate, 0.1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    found = errors = 0
    started = time.time()

    batches = [todo[i : i + BATCH] for i in range(0, len(todo), BATCH)]
    with OUT.open("a", encoding="utf-8") as handle:
        for batch_index, batch in enumerate(batches, 1):
            dois = [p["doi"] for p in batch]
            seen: set[str] = set()
            try:
                works = _fetch_batch(dois)
                for work in works:
                    raw_doi = (work.get("doi") or "").lower()
                    # OpenAlex returns full URI form; normalise to bare DOI.
                    bare = raw_doi.removeprefix("https://doi.org/").removeprefix("http://doi.org/")
                    paper_id = doi_to_paper.get(bare) or doi_to_paper.get(raw_doi)
                    if not paper_id:
                        continue
                    seen.add(paper_id)
                    source = (work.get("primary_location") or {}).get("source") or {}
                    row = {
                        "paper_id": paper_id,
                        "doi": doi_to_paper.get(bare, bare),
                        "year": work.get("publication_year"),
                        "journal": source.get("display_name", ""),
                        "err": "",
                    }
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                    found += 1 if row["year"] else 0
                # Papers OpenAlex didn't return (not indexed / DOI not found).
                for paper in batch:
                    if paper["paper_id"] in seen:
                        continue
                    row = {"paper_id": paper["paper_id"], "doi": paper["doi"], "year": None, "journal": "", "err": "not_in_openalex"}
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                    errors += 1
            except Exception as exc:
                # On a network error write null rows so the paper isn't retried forever.
                for paper in batch:
                    row = {"paper_id": paper["paper_id"], "doi": paper["doi"], "year": None, "journal": "", "err": type(exc).__name__}
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                    errors += 1
            handle.flush()
            if batch_index % 10 == 0 or batch_index == len(batches):
                n = batch_index * BATCH
                print(f"  batch {batch_index}/{len(batches)} (~{n} papers)  years={found}  errors={errors}  {time.time() - started:.0f}s")
            time.sleep(interval)

    total = len(done) + len(todo)
    print(f"done: {len(batches)} batches, {found} years, {errors} errors, {time.time() - started:.0f}s")
    print(f"wrote {OUT} ({total} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
