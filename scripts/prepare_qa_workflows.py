"""Prepare isolated S3/S4 candidate configurations and inspect local files; never run models.

    python scripts/prepare_qa_workflows.py --protocol protocol.json --out-dir NEW_DIRECTORY

Credentials and endpoints are read only from explicitly named environment variables
(process variables override --env-file). Output contains presence flags and endpoint
hashes, never credential values. An output matrix is preparation, not a runnable or
scientifically approved experiment. Historical S2 is intentionally unsupported.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import dotenv_values  # noqa: E402

from backend.infrastructure.eval.workflow_protocol import (  # noqa: E402
    WorkflowProtocol,
    credential_names,
    prepare_matrix,
)
from backend.infrastructure.ingestion.retrieval_corpus import file_sha  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--env-file", type=Path, default=PROJECT_ROOT / ".env")
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    protocol_bytes = args.protocol.read_bytes()
    protocol = WorkflowProtocol.model_validate_json(protocol_bytes)
    if args.out_dir.exists():
        raise FileExistsError("preparation requires a new output directory")
    names = credential_names(protocol)
    # Do not interpolate unrelated secrets or modify the caller's process environment.
    env = dotenv_values(args.env_file, interpolate=False) if args.env_file.is_file() else {}
    credentials = {key: str(os.environ[key] if key in os.environ else env.get(key) or "") for key in names}
    matrix = prepare_matrix(protocol, credentials)
    if args.protocol.read_bytes() != protocol_bytes:
        raise ValueError("protocol changed during preparation")
    matrix["protocol_file_sha256"] = hashlib.sha256(protocol_bytes).hexdigest()
    matrix["implementation_sha256"] = {
        name: file_sha(PROJECT_ROOT / name) for name in (
            "backend/infrastructure/eval/workflow_protocol.py", "backend/config/containers.py",
            "backend/config/settings.py", "backend/config/v2_features.py", "scripts/prepare_qa_workflows.py")}
    args.out_dir.mkdir(parents=True, exist_ok=False)
    (args.out_dir / "matrix.json").write_text(json.dumps(matrix, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"output": str(args.out_dir), "candidate_recipes": len(matrix["recipes"]),
                      "bound_input_integrity_passed": matrix["inputs"]["bound_input_integrity_passed"],
                      "runtime_verified": False, "model_api_calls": 0}, ensure_ascii=False))
    return 0 if matrix["inputs"]["bound_input_integrity_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
