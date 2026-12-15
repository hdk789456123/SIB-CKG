"""Build a new offline figure-description index from existing VLM records.

Requires a registry for publication identity. An optional existing absolute local
model directory enables dense search; no model is downloaded and no VLM is called.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_NETWORK = []


def _network_guard(event, args):
    if event in {"socket.connect", "socket.getaddrinfo"}:
        _NETWORK.append(event)
        raise RuntimeError("figure index build is offline-only")


sys.addaudithook(_network_guard)

from backend.infrastructure.retrieval.figure_index import build_figure_index  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figures", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--local-model-dir", type=Path)
    parser.add_argument("--candidate-catalog", type=Path)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--figure-types", type=Path)
    parser.add_argument("--run-manifest", type=Path)
    args = parser.parse_args(argv)
    sample_paths = (args.candidate_catalog, args.predictions, args.figure_types, args.run_manifest)
    if any(sample_paths) and not all(sample_paths):
        parser.error(
            "candidate catalog, predictions, figure types and run manifest must be supplied together"
        )
    publications = {}
    for line in args.registry.read_text().splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        paper_id = record["paper_id"]
        if paper_id in publications:
            raise ValueError(f"duplicate publication identity: {paper_id}")
        record_sha256 = hashlib.sha256(
            json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        publications[paper_id] = {
            "title": record["title"],
            "doi": record.get("doi"),
            "record_sha256": record_sha256,
        }
    manifest = build_figure_index(
        args.figures,
        args.out_dir,
        publications=publications,
        model_path=args.local_model_dir,
        publication_registry_path=args.registry.resolve(),
        publication_registry_sha256=hashlib.sha256(args.registry.read_bytes()).hexdigest(),
        candidate_catalog_path=args.candidate_catalog,
        predictions_path=args.predictions,
        figure_types_path=args.figure_types,
        run_manifest_path=args.run_manifest,
    )
    if _NETWORK:
        raise RuntimeError("network activity was attempted during figure index build")
    print(json.dumps({k: v for k, v in manifest.items() if k != "model"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
