"""Run the real frozen v0.5 workflow software tests in an isolated offline subprocess."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.infrastructure.eval.historical_probe import probe_baseline


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    result = probe_baseline(args.snapshot, args.out_dir)
    print(json.dumps({"status": result["status"], "original_workflow_tests": result["original_workflow_tests"],
                      "historical_backend_modules": len(result["backend_module_origins"]), "qa_evaluated": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
