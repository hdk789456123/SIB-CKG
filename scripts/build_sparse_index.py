"""Build the bge-m3 sparse index over chunk_preview.jsonl (plan v2, R4).

Downloads BAAI/bge-m3 (~2 GB) on first use and encodes every chunk on CPU, so expect a long
run on a large corpus; rerun after every `build_index.py`, because chunk order must match.
Enable at query time with BGE_SPARSE_ENABLED=1.

Usage:
    python scripts/build_sparse_index.py [--limit N]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.retrieval.loader import load_chunk_documents  # noqa: E402
from backend.infrastructure.retrieval.sparse import (  # noqa: E402
    INDEX_FILE,
    BGEM3SparseEncoder,
    build_sparse_index_file,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--processed-dir", default=str(PROJECT_ROOT / "data/processed"))
    parser.add_argument("--limit", type=int, default=0, help="debug: encode only the first N chunks (index will be rejected as stale)")
    args = parser.parse_args(argv)
    processed = Path(args.processed_dir)
    documents = load_chunk_documents(processed / "chunk_preview.jsonl")
    if args.limit:
        documents = documents[: args.limit]
    print(f"encoding {len(documents)} chunks with bge-m3 sparse head")
    count = build_sparse_index_file(documents, BGEM3SparseEncoder(), processed / INDEX_FILE)
    print(f"wrote {count} vectors -> {processed / INDEX_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
