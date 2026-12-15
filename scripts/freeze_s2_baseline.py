"""Export and SHA-bind the real public v0.5 source for S2, without touching the checkout.

This establishes code identity, not historical model/corpus configuration or QA results.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.infrastructure.eval.historical_baseline import PUBLIC_V05_REVISION, freeze_baseline


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, default=ROOT)
    parser.add_argument("--revision", default=PUBLIC_V05_REVISION)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    manifest = freeze_baseline(args.repository, args.revision, args.out_dir)
    print(json.dumps({"revision": manifest["revision"], "source_files": len(manifest["files"]),
        "public_v05_release_identified": manifest["public_v05_release_identified"], "qa_evaluated": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
