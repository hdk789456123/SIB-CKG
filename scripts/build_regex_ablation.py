"""Build and verify an isolated legacy-regex graph; never generate or approve QA results."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.infrastructure.eval.controlled_resources import ControlledProtocol
from backend.infrastructure.eval.regex_ablation import build_regex_graph, verify_regex_graph
from backend.infrastructure.eval.workflow_protocol import BoundFile
from backend.infrastructure.ingestion.retrieval_corpus import file_sha
from backend.infrastructure.retrieval.bound_hybrid_index import write_json


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--common-protocol", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--graph-version", default="v2.2-regex-data")
    args = parser.parse_args(argv)
    common = BoundFile(path=args.common_protocol.resolve(), sha256=file_sha(args.common_protocol))
    report = build_regex_graph(common, args.out_dir, graph_version=args.graph_version)
    data = ControlledProtocol.model_validate_json(args.common_protocol.read_bytes()).model_dump(
        mode="json"
    )
    for field, name in (
        ("graph_nodes", "nodes.jsonl"),
        ("graph_edges", "edges.jsonl"),
        ("regex_data_manifest", "manifest.json"),
    ):
        data[field] = {
            "path": str((args.out_dir / name).resolve()),
            "sha256": file_sha(args.out_dir / name),
        }
    protocol = ControlledProtocol.model_validate(data)
    verification = verify_regex_graph(protocol)
    write_json(args.out_dir / "protocol.json", protocol.model_dump(mode="json"))
    write_json(args.out_dir / "verification.json", verification)
    print(
        json.dumps(
            {
                "output": str(args.out_dir),
                "counts": report["counts"],
                "graph": report["graph"],
                "api_calls": 0,
                "quality_certified": False,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
