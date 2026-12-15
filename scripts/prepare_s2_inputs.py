"""Prepare common source data for unchanged historical v0.5 input consumers; no model calls."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.infrastructure.eval.controlled_resources import ControlledProtocol
from backend.infrastructure.eval.historical_inputs import prepare_historical_inputs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    content = args.protocol.read_bytes()
    protocol = ControlledProtocol.model_validate_json(content)
    result = prepare_historical_inputs(
        args.snapshot,
        protocol.corpus_manifest,
        protocol.graph_nodes,
        protocol.graph_edges,
        args.out_dir,
    )
    if args.protocol.read_bytes() != content:
        raise ValueError("protocol changed during input adaptation")
    print(
        json.dumps(
            {
                "output": str(args.out_dir),
                "chunks": result["chunks"],
                "measurements": result["projection"]["source_measurements"],
                "quality_certified": False,
                "model_api_calls": 0,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
