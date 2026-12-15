"""Materialize a completed source-bound encoding into an independent Chroma/CSR index.

No models, downloads or API calls. The source encoding must cover its entire corpus;
an interrupted or partial encoding is rejected before constructing any collection.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--encoding-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--collection-name", default="registry_bge_m3")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args(argv)
    def guard(event, event_args):
        if event in {"socket.connect", "socket.getaddrinfo"}:
            raise RuntimeError("index materialization is offline-only")
    sys.addaudithook(guard)
    from backend.infrastructure.retrieval.bound_index_store import materialize_index
    result = materialize_index(args.encoding_dir, args.out_dir, collection_name=args.collection_name, resume=args.resume)
    print(f"materialized {result['rows']} rows; scientific quality remains unverified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
