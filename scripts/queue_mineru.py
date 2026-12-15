"""Queue screened papers for MinerU parsing and sync parse status back (plan v2, R1).

Selection: primary (non-duplicate) registry entries whose screening label is included
(default: cathode_research), not yet parsed, and whose content hash is not already done in
the MinerU manifest under some other path (the manifest is keyed by path, so the same PDF
stored twice would otherwise be parsed twice).

The queue is a folder of symlinks named ``<paper_id>_<slug>.pdf`` so MinerU output folders
start with the paper id (``data/processed/mineru/P0101_...``), which is what the extraction
scripts look up. Source PDFs are never moved or modified.

Usage:
    python scripts/queue_mineru.py --max 300                 # build queue (no upload)
    python scripts/queue_mineru.py --max 300 --run           # build queue and run MinerU
    python scripts/queue_mineru.py --sync                    # only sync parse status
    python scripts/queue_mineru.py --include review --max 100
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.corpus.registry import (  # noqa: E402
    RegistryEntry,
    load_registry,
    save_registry,
    write_summary,
)

REGISTRY = PROJECT_ROOT / "data/processed/corpus_registry.jsonl"
MANIFEST = PROJECT_ROOT / "data/processed/mineru/manifest.json"
QUEUE_DIR = PROJECT_ROOT / "data/raw/mineru_queue"
FAMILY_ORDER = {"pba": 0, "polyanion": 1, "layered_oxide": 2}  # under-represented first


def slug(text: str, limit: int = 60) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:limit] or "untitled"


def load_manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}


def sync_status(entries: dict[str, RegistryEntry], manifest: dict) -> int:
    """Copy MinerU status into the registry by content hash; returns entries marked done."""
    by_sha: dict[str, tuple[str, str]] = {}
    for item in (manifest.get("files") or {}).values():
        if isinstance(item, dict) and item.get("sha256"):
            md = str(item.get("output_md") or "")
            status = str(item.get("status") or "")
            if status == "done" and md and not Path(md).exists():
                status = "missing_output"
            if by_sha.get(item["sha256"], ("",))[0] != "done":
                by_sha[item["sha256"]] = (status, md)
    done = 0
    for entry in entries.values():
        if entry.sha256 in by_sha:
            entry.parse_status, entry.md_path = by_sha[entry.sha256]
            done += entry.parse_status == "done"
    return done


def select(
    entries: dict[str, RegistryEntry],
    include: set[str],
    limit: int,
    families: set[str] | None = None,
) -> list[RegistryEntry]:
    candidates = [
        entry
        for entry in entries.values()
        if entry.is_primary
        and entry.screen_label in include
        and entry.parse_status != "done"
        and entry.paths
        and (not families or entry.screen_family in families)
    ]
    candidates.sort(key=lambda e: (FAMILY_ORDER.get(e.screen_family, 3), e.paper_id))
    return candidates[:limit] if limit else candidates


def build_queue(selected: list[RegistryEntry]) -> int:
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    for stale in QUEUE_DIR.glob("*.pdf"):
        if stale.is_symlink():
            stale.unlink()
    for entry in selected:
        target = (PROJECT_ROOT / entry.paths[0]).resolve()
        link = QUEUE_DIR / f"{entry.paper_id}_{slug(entry.title or entry.file_name)}.pdf"
        link.symlink_to(target)
        entry.parse_status = "queued"
    return len(selected)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--include", action="append", default=[], help="screen labels to parse (default cathode_research)")
    parser.add_argument(
        "--family",
        action="append",
        default=[],
        help="only these cathode families (layered_oxide / polyanion / pba), repeatable",
    )
    parser.add_argument("--max", type=int, default=0, help="max papers this round (daily MinerU quota)")
    parser.add_argument("--run", action="store_true", help="upload the queue to MinerU now")
    parser.add_argument("--sync", action="store_true", help="only sync status from the manifest")
    args = parser.parse_args(argv)

    entries = load_registry(REGISTRY)
    done = sync_status(entries, load_manifest())
    if args.sync:
        save_registry(entries, REGISTRY)
        print(f"synced: {done} entries parsed")
        print(json.dumps(write_summary(entries, REGISTRY.with_name("corpus_summary.json"))["parse_status"]))
        return 0

    include = set(args.include) or {"cathode_research"}
    families = set(args.family) or None
    selected = select(entries, include, args.max, families)
    queued = build_queue(selected)
    save_registry(entries, REGISTRY)
    pages = sum(entry.page_count or 0 for entry in selected)
    scope = f"labels={sorted(include)}" + (f" families={sorted(families)}" if families else "")
    print(f"queued {queued} papers (~{pages} pages) in {QUEUE_DIR}; {scope}")
    if not args.run:
        print("dry queue only; add --run to upload to MinerU (needs MINERU_ENABLED=true and MINERU_API_TOKEN)")
        return 0

    from backend.config.settings import AppSettings
    from backend.infrastructure.ingestion.mineru_api import convert_pdfs_with_mineru

    settings = AppSettings()
    if not settings.mineru_enabled:
        print("MINERU_ENABLED is false in .env; nothing uploaded")
        return 1
    converted = convert_pdfs_with_mineru(settings, source_dir=QUEUE_DIR, strict=False)
    entries = load_registry(REGISTRY)
    done = sync_status(entries, load_manifest())
    save_registry(entries, REGISTRY)
    print(f"MinerU returned {len(converted)} markdown files; registry now has {done} parsed papers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
