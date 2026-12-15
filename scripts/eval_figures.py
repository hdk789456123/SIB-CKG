"""Score frozen R2b labels and CLIP/VLM top-5 rankings without running any models.

Usage: python scripts/eval_figures.py --contract CONTRACT.json --out-dir NEW_DIRECTORY
See docs/thesis_planning/2026-12-13-r2b-offline-eval-contract.md for the strict schema.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.eval.figures import FigureEvaluationError, run_evaluation


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        report = run_evaluation(args.contract, args.out_dir)
    except (FigureEvaluationError, OSError) as exc:
        print(f"R2b evaluation rejected: {exc}", file=sys.stderr)
        return 1
    print(
        f"R2b {report['scope']}: wrote {args.out_dir}; "
        "quality_certified=false; plan_acceptance_claimed=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
