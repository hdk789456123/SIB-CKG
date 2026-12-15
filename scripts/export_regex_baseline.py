"""Export the legacy regex extractor's output as measurement predictions (plan v2, R0 baseline A).

Usage:
    python scripts/export_regex_baseline.py
    python scripts/eval_extraction.py --pred outputs/eval/regex_baseline/predictions.jsonl \
        --split test --out-dir outputs/eval/regex_baseline/test
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.eval.extraction_io import (  # noqa: E402
    regex_baseline_records,
    write_measurements_jsonl,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--extraction", default=str(PROJECT_ROOT / "data/processed/extraction_preview.jsonl")
    )
    parser.add_argument(
        "--out", default=str(PROJECT_ROOT / "outputs/eval/regex_baseline/predictions.jsonl")
    )
    args = parser.parse_args(argv)

    with open(args.extraction, encoding="utf-8") as handle:
        rows = (json.loads(line) for line in handle if line.strip())
        records = regex_baseline_records(rows)
    count = write_measurements_jsonl(records, Path(args.out))
    by_property = Counter(record.property for record in records)
    print(f"wrote {count} regex baseline records ({dict(by_property)}) -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
