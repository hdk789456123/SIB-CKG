"""Recover an already-submitted MinerU batch whose polling timed out (plan v2, R1).

``convert_pdfs_with_mineru`` polls each 50-file batch with a hard timeout. If MinerU is slow
the script aborts before downloading, but the batch keeps running on the server and the
finished items can be fetched afterwards without paying for a re-upload. This script queries
the batch status, downloads every ``done`` item with a ``full_zip_url`` into
``data/processed/mineru/<data_id>/`` and writes the same manifest entries the normal path
would have written, so later runs see the paper as parsed.

Usage:
    python scripts/recover_mineru_batch.py --batch-id <uuid>             # dry run
    python scripts/recover_mineru_batch.py --batch-id <uuid> --run       # download + manifest
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import httpx  # noqa: E402

from backend.config.settings import AppSettings  # noqa: E402
from backend.infrastructure.ingestion.mineru_api import (  # noqa: E402
    MinerUApiClient,
    load_mineru_manifest,
    save_mineru_manifest,
)

QUEUE_DIR = PROJECT_ROOT / "data/raw/mineru_queue"


def _safe_stem(path: Path) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", path.stem).strip(".-_")
    return stem or "document"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _slug(text: str, limit: int = 60) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")[:limit]
    return slug or "untitled"


def _data_id_stem(paper_id: str, title: str) -> str:
    """Reproduce the ``data_id`` prefix the upload path builds.

    Upload names the queued symlink ``<paper_id>_<slug>.pdf`` and then runs it through
    ``_safe_stem``, which strips the trailing ``.``/``-``/``_``. A 60-character title slug
    often ends in ``_``, so the recovered id loses it too.
    """
    return re.sub(r"[^A-Za-z0-9._-]+", "-", f"{paper_id}_{_slug(title)}").strip(".-_")


def build_data_id_map(queue_dir: Path) -> dict[str, Path]:
    """Map every queued ``data_id`` to its PDF.

    The queue holds symlinks for the current retry round only, and a ``data_id`` is built
    from the paper title, not the PDF filename, so a queue-only scan misses batches queued in
    an earlier round. Fall back to the full registry so old batches stay recoverable.
    """
    mapping: dict[str, Path] = {}
    for path in sorted(queue_dir.iterdir()):
        if path.is_file() and path.suffix.lower() == ".pdf":
            mapping[f"{_safe_stem(path)}-{_sha256(path)[:12]}"] = path
    registry_path = PROJECT_ROOT / "data/processed/corpus_registry.jsonl"
    if not registry_path.exists():
        return mapping
    for line in registry_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        paths = entry.get("paths") or []
        if not paths:
            continue
        pdf_path = (PROJECT_ROOT / paths[0]).resolve()
        if not pdf_path.is_file():
            continue
        stem = _data_id_stem(entry.get("paper_id") or "", entry.get("title") or entry.get("file_name") or "")
        mapping[f"{stem}-{_sha256(pdf_path)[:12]}"] = pdf_path
    return mapping


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--queue-dir", default=str(QUEUE_DIR))
    parser.add_argument("--run", action="store_true", help="download and write manifest (default: dry run)")
    args = parser.parse_args(argv)

    settings = AppSettings()
    output_root = settings.resolve_mineru_output_dir()
    manifest_path = output_root / "manifest.json"
    manifest = load_mineru_manifest(manifest_path)
    files_manifest = manifest.setdefault("files", {})

    id_map = build_data_id_map(Path(args.queue_dir))
    api_client = MinerUApiClient(settings)

    with httpx.Client(timeout=httpx.Timeout(settings.mineru_timeout_seconds)) as client:
        response = client.get(
            f"{api_client.base_url}/api/v4/extract-results/batch/{args.batch_id}",
            headers=api_client._headers(),
        )
        response.raise_for_status()
        body = response.json()
        if body.get("code") != 0:
            print(f"batch query failed: code={body.get('code')}")
            return 1
        items = api_client._parse_result_items(body.get("data") or {})

        print(f"{len(items)} items in batch {args.batch_id}")
        done = [item for item in items if item.state.lower() in {"done", "success", "completed"}]
        pending = [item for item in items if item not in done and item.state.lower() != "failed"]
        failed = [item for item in items if item.state.lower() == "failed"]
        print(f"done={len(done)} pending={len(pending)} failed={len(failed)}")

        recovered = 0
        missing_pdf: list[str] = []
        errors: list[str] = []
        for item in done:
            pdf_path = id_map.get(item.data_id)
            if pdf_path is None:
                missing_pdf.append(item.data_id)
                continue
            if not item.full_zip_url:
                errors.append(f"{item.data_id}: no full_zip_url")
                continue
            output_dir = output_root / item.data_id
            full_md = output_dir / "full.md"
            if full_md.exists():
                print(f"  skip {item.data_id} (already extracted)")
            else:
                if not args.run:
                    print(f"  would download {item.data_id} <- {pdf_path.name}")
                    continue
                try:
                    full_md = api_client.download_and_extract(client, item, output_dir)
                except Exception as exc:  # noqa: BLE001 - report and continue
                    errors.append(f"{item.data_id}: {type(exc).__name__}: {exc}")
                    continue
                print(f"  downloaded {item.data_id}")
            files_manifest[str(pdf_path.resolve())] = {
                "sha256": _sha256(pdf_path),
                "status": "done",
                "data_id": item.data_id,
                "batch_id": args.batch_id,
                "output_md": str(full_md),
                "updated_at": datetime.now(UTC).astimezone().isoformat(timespec="seconds"),
                "error": "",
            }
            recovered += 1
            if args.run:
                save_mineru_manifest(manifest, manifest_path)

    print(f"recovered {recovered}/{len(done)} done items")
    if missing_pdf:
        print(f"  {len(missing_pdf)} data_ids have no PDF in {args.queue_dir}: {missing_pdf[:5]}")
    for note in errors:
        print(f"  error {note}")
    if args.run and recovered:
        save_mineru_manifest(manifest, manifest_path)
        print(f"manifest updated -> {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
