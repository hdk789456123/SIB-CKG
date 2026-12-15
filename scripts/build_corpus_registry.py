"""Build / update the corpus registry from local PDF folders (plan v2, R1).

Incremental: PDFs already registered (same sha256) are not re-read, so this can be re-run
after every new download batch. Read-only on the PDFs: nothing is moved, renamed or deleted.

Usage:
    python scripts/build_corpus_registry.py                         # scans data/raw
    python scripts/build_corpus_registry.py --source-dir ~/Downloads/papers_batch3
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.corpus.registry import (  # noqa: E402
    assign_paper_ids,
    discover_pdfs,
    load_registry,
    mark_duplicates,
    register_pdfs,
    save_registry,
    write_summary,
)

DEFAULT_REGISTRY = PROJECT_ROOT / "data/processed/corpus_registry.jsonl"
QUEUE_DIR = PROJECT_ROOT / "data/raw/mineru_queue"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source-dir", action="append", default=[], help="repeatable; default data/raw")
    parser.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="start from an empty registry instead of merging into the existing one (old entries are dropped; back them up first)",
    )
    parser.add_argument("--refresh-identity", action="store_true", help="re-read title/DOI of known PDFs")
    parser.add_argument(
        "--replace-paths",
        action="store_true",
        help="overwrite stored paths with the ones found in this scan (use after moving the PDFs)",
    )
    parser.add_argument("--manifest", default=str(PROJECT_ROOT / "data/processed/mineru/manifest.json"))
    args = parser.parse_args(argv)

    source_dirs = [Path(item).expanduser() for item in args.source_dir] or [PROJECT_ROOT / "data/raw"]
    registry_path = Path(args.registry)
    entries = {} if args.fresh else load_registry(registry_path)
    manifest_path = Path(args.manifest)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}

    pdfs = discover_pdfs(source_dirs, exclude_dirs=[QUEUE_DIR])
    print(f"found {len(pdfs)} PDF files in {[str(d) for d in source_dirs]}; registry has {len(entries)} entries")
    started = time.time()

    def progress(done: int) -> None:
        if done % 100 == 0:
            print(f"  {done}/{len(pdfs)} ({time.time() - started:.0f}s)", flush=True)

    counters = register_pdfs(
        entries,
        pdfs,
        root=PROJECT_ROOT,
        manifest=manifest,
        progress=progress,
        refresh_identity=args.refresh_identity,
        replace_paths=args.replace_paths,
    )
    assigned = assign_paper_ids(entries)
    duplicates = mark_duplicates(entries)
    save_registry(entries, registry_path)
    summary = write_summary(entries, registry_path.with_name("corpus_summary.json"))

    print(f"registered: {counters}; new ids assigned: {assigned}; duplicates: {duplicates}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
