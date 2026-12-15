"""Read adapted full inputs through original v0.5 BM25/GraphRAG; block models/network."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.infrastructure.eval.historical_input_probe import probe_historical_inputs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    report = probe_historical_inputs(args.inputs, args.out_dir)
    print(
        json.dumps(
            {
                "status": report["status"],
                "chunks": report["chunks_read"],
                "records": report["records_read"],
                "model_api_calls": 0,
                "full_s2_verified": False,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
