"""Build a new offline registry-bound chunk snapshot; never writes a vector database."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def guard(event, args):
    if event in {"socket.connect", "socket.getaddrinfo"}:
        raise RuntimeError("retrieval corpus construction is offline-only")


sys.addaudithook(guard)
from backend.infrastructure.ingestion.retrieval_corpus import build_retrieval_corpus  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--registry", type=Path, default=ROOT / "data/processed/corpus_registry.jsonl"
    )
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--chunk-size", type=int, default=900)
    parser.add_argument("--overlap", type=int, default=150)
    parser.add_argument("--expected-primary", type=int, default=2253)
    parser.add_argument("--known-incomplete", action="append", default=[])
    args = parser.parse_args(argv)
    try:
        report = build_retrieval_corpus(
            args.registry,
            args.out_dir,
            root=ROOT,
            chunk_size=args.chunk_size,
            overlap=args.overlap,
            expected_primary=args.expected_primary,
            known_incomplete=set(args.known_incomplete),
        )
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(2, f"retrieval corpus failed: {error}\n")
    print(
        json.dumps(
            {k: v for k, v in report.items() if k not in ("inputs_sha256", "artifacts_sha256")},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
