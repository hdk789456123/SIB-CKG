"""Re-grade an existing extraction run's grounding verdicts without calling the model.

Grounding is a pure function of (value, evidence_quote, the chunks sent to the model), so a
fix to the checker can be applied to a run that has already been produced. This re-routes
each gold paper exactly as the extraction run did (same router, same modality filter, same
chunk packing) and rewrites ``predictions.jsonl`` / ``predictions_grounded.jsonl`` with the
re-graded verdicts into a new directory. No API calls, no new extraction.

ADR-10 note: this does not touch the test split's extraction — the records, their values and
their quotes are unchanged; only the verdict of a deterministic local check is recomputed.
Record that the D-group numbers were regenerated this way in the experiment log.

Usage:
    python scripts/regrade_grounding.py \
        --run outputs/runs/20261212-114912_r2_test_C_routed \
        --out outputs/runs/20261212-114912_r2_test_C_routed_regraded
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings  # noqa: E402
from backend.infrastructure.ingestion.llm_extraction.grounding import ground_value  # noqa: E402
from backend.infrastructure.ingestion.llm_extraction.router import (  # noqa: E402
    pack_batches,
    route_paper,
)

GOLD_PAPERS = PROJECT_ROOT / "data/gold/papers.csv"


def _paper_markdown(paper_id: str, md_path: str) -> str:
    return (PROJECT_ROOT / md_path).read_text(encoding="utf-8", errors="ignore")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", required=True, help="existing run directory")
    parser.add_argument("--out", required=True, help="directory for the re-graded files")
    parser.add_argument("--modalities", default="text,table,caption")
    args = parser.parse_args(argv)

    run_dir = Path(args.run)
    if not run_dir.is_absolute():
        run_dir = PROJECT_ROOT / run_dir
    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = PROJECT_ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    attributes = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    modalities = {item.strip() for item in (attributes.get("modalities") or [])} or {
        item.strip() for item in args.modalities.split(",") if item.strip()
    }
    settings = ExtractionSettings()

    import csv

    papers = {row["paper_id"]: row for row in csv.DictReader(GOLD_PAPERS.open(encoding="utf-8-sig"))}
    records = [json.loads(line) for line in (run_dir / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]

    by_paper: dict[str, list[dict[str, object]]] = {}
    for record in records:
        by_paper.setdefault(str(record["paper_id"]), []).append(record)

    changed = 0
    status_before: dict[str, int] = {}
    status_after: dict[str, int] = {}
    for paper_id, paper_records in by_paper.items():
        row = papers.get(paper_id)
        if row is None:
            print(f"  {paper_id}: not in data/gold/papers.csv, keeping verdicts as-is")
            for record in paper_records:
                status = str(record.get("grounding_status") or "")
                status_before[status] = status_before.get(status, 0) + 1
                status_after[status] = status_after.get(status, 0) + 1
            continue
        routing = route_paper(paper_id, _paper_markdown(paper_id, row["md_path"]), title=row.get("title", ""))
        chunks = [chunk for chunk in routing.chunks if chunk.modality in modalities]
        batches = pack_batches(paper_id, chunks, char_budget=settings.batch_char_budget)
        all_chunks = [chunk for batch in batches for chunk in batch.chunks]
        for record in paper_records:
            before = str(record.get("grounding_status") or "")
            status_before[before] = status_before.get(before, 0) + 1
            result = ground_value(
                float(record["value"]),
                str(record.get("evidence_quote") or ""),
                all_chunks,
            )
            record["grounding_status"] = result.status
            record["grounding_similarity"] = result.similarity
            status_after[result.status] = status_after.get(result.status, 0) + 1
            if result.status != before:
                changed += 1

    with (out_dir / "predictions.jsonl").open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    with (out_dir / "predictions_grounded.jsonl").open("w", encoding="utf-8") as handle:
        for record in records:
            if record.get("grounding_status") == "pass" and not record.get("plausibility"):
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(f"re-graded {len(records)} records from {run_dir.name} (modalities={sorted(modalities)})")
    print(f"  before: {status_before}")
    print(f"  after : {status_after}")
    print(f"  verdict changed on {changed} records")
    print(f"wrote {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
