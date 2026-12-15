"""Encode a frozen corpus with existing local BGE-M3 weights on CPU; no API/downloads.

Each source-bound shard commits both dense and sparse output. Explicit --resume
reuses only intact shards under the identical source/model/code/parameter contract.
STOP in the output directory stops after the current shard. No partial build is ready
for retrieval; encoding and index materialization are separate stages.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--local-model-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--shard-size", type=int, default=256)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--max-length", type=int, default=1024)
    parser.add_argument("--max-new-shards", type=int, default=0)
    args = parser.parse_args(argv)
    if not args.local_model_dir.is_absolute() or not args.local_model_dir.is_dir():
        parser.error("--local-model-dir requires an existing absolute local directory")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    network_attempts = []
    def guard(event, event_args):
        if event in {"socket.connect", "socket.getaddrinfo"}:
            network_attempts.append(event)
            raise RuntimeError("bound index encoding is offline-only")
    sys.addaudithook(guard)
    from backend.infrastructure.retrieval.bound_hybrid_index import build_encoding
    result = build_encoding(args.corpus, args.local_model_dir, args.out_dir, resume=args.resume,
                            batch_size=args.batch_size, shard_size=args.shard_size, threads=args.threads,
                            max_length=args.max_length, max_new_shards=args.max_new_shards)
    if network_attempts:
        raise RuntimeError("network access was attempted during encoding")
    return 0 if result["encoding_complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
