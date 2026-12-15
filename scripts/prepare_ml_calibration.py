"""Prepare a retrospective R3b split/schema protocol without training or calibration.

Input targets are byte-bound for provenance but are never used to select membership.
Only source/group lists, a fit-only feature schema and protocol metadata are exported.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ml.calibration import (
    CANDIDATE_STATUS,
    POLICY_VERSION,
    SplitConfig,
    canonical_sha256,
    prepare_calibration_protocol,
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _jsonl_bytes(rows: list[dict]) -> bytes:
    return b"".join((json.dumps(row, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8") for row in rows)


def _plain_path(path: Path) -> Path:
    path = path.expanduser().absolute()
    if ".." in path.parts:
        raise ValueError("parent traversal is not allowed in input/output paths")
    for component in (*reversed(path.parents), path):
        if component.is_symlink():
            raise ValueError(f"symbolic links are not allowed in input/output paths: {component}")
    return path


def _read_regular(path: Path) -> tuple[Path, bytes]:
    path = _plain_path(path)
    if not path.is_file():
        raise ValueError(f"input must be a regular file: {path}")
    return path, path.read_bytes()


def _csv_rows(data: bytes, label: str) -> tuple[list[dict[str, str]], list[str]]:
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    fields = reader.fieldnames
    if not fields or any(not field or field != field.strip() for field in fields) or len(fields) != len(set(fields)):
        raise ValueError(f"{label}: missing, duplicate or invalid CSV column names")
    rows = list(reader)
    if any(None in row or any(value is None for value in row.values()) for row in rows):
        raise ValueError(f"{label}: CSV row width does not match header")
    return rows, fields


def _registry_rows(data: bytes) -> list[dict]:
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"registry contains duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid_constant(value):
        raise ValueError(f"registry contains a non-finite JSON constant: {value}")

    rows = []
    for line in data.decode("utf-8-sig").splitlines():
        if not line.strip():
            continue
        value = json.loads(line, object_pairs_hook=unique_object, parse_constant=invalid_constant)
        if not isinstance(value, dict):
            raise ValueError("registry JSONL rows must be objects")
        rows.append(value)
    return rows


def _check_destination(out_dir: Path, inputs: list[Path]) -> None:
    _plain_path(out_dir)
    if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
        raise ValueError(f"refusing to overwrite a nonempty or non-independent output directory: {out_dir}")
    if any(out_dir == path or out_dir in path.parents for path in inputs):
        raise ValueError("output directory must be independent of all inputs")


def _publish(out_dir: Path, artifacts: dict[str, bytes], inputs: list[Path]) -> None:
    """Write a same-filesystem staging directory, then atomically rename it into place."""
    _check_destination(out_dir, inputs)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    _check_destination(out_dir, inputs)
    staging = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}.staging-", dir=out_dir.parent))
    try:
        for name, data in artifacts.items():
            with (staging / name).open("xb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        _check_destination(out_dir, inputs)
        # POSIX rename replaces an existing *empty* directory atomically. It refuses a
        # directory made nonempty concurrently; no input/output contents are cleared.
        os.replace(staging, out_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--modelling-table", "--table", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--gold-csv", "--gold-papers", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--calibration-fraction", type=float, default=0.2)
    parser.add_argument("--test-fraction", type=float, default=0.2)
    parser.add_argument("--min-fit-groups", type=int, default=5)
    parser.add_argument("--min-calibration-groups", type=int, default=20)
    parser.add_argument("--min-test-groups", type=int, default=20)
    parser.add_argument("--coverage", type=float, default=0.8)
    args = parser.parse_args(argv)
    try:
        out_dir = _plain_path(args.out_dir)
        table_path, table_data = _read_regular(args.modelling_table)
        registry_path, registry_data = _read_regular(args.registry)
        gold_path, gold_data = _read_regular(args.gold_csv)
        input_paths = [table_path, registry_path, gold_path]
        _check_destination(out_dir, input_paths)
        rows, columns = _csv_rows(table_data, "modelling table")
        if not {"paper_id", "target"} <= set(columns):
            raise ValueError("modelling table must include paper_id and target columns")
        gold_rows, gold_columns = _csv_rows(gold_data, "gold CSV")
        if "paper_id" not in gold_columns:
            raise ValueError("gold CSV must include paper_id")
        config = SplitConfig(
            seed=args.seed, fit_fraction=1 - (args.calibration_fraction + args.test_fraction),
            calibration_fraction=args.calibration_fraction, test_fraction=args.test_fraction,
            min_fit_groups=args.min_fit_groups, min_calibration_groups=args.min_calibration_groups,
            min_test_groups=args.min_test_groups, coverage=args.coverage,
        )
        prepared = prepare_calibration_protocol(
            rows, _registry_rows(registry_data), [row["paper_id"] for row in gold_rows],
            config=config, feature_columns=[column for column in columns if column.startswith("feature:")],
        )
        source_files = {
            "backend/infrastructure/ml/calibration.py": PROJECT_ROOT / "backend/infrastructure/ml/calibration.py",
            "scripts/prepare_ml_calibration.py": Path(__file__),
            "backend/infrastructure/graph/formula.py": PROJECT_ROOT / "backend/infrastructure/graph/formula.py",
        }
        protocol = {
            **CANDIDATE_STATUS, "policy_version": POLICY_VERSION,
            "mode": "protocol_only", "config": prepared["config"],
            "split_algorithm": (
                "connected components of equal paper_id or registry PDF SHA; hash-order groups with seed; "
                "floor calibration/test fractions, remaining groups fit; never split a source group"
            ),
            "split_inputs": "paper/PDF identities and fixed config only; targets and feature values do not select membership",
            "pdf_identity_verification": "registry SHA mapping checked; source PDF bytes are not reread or rehashed",
            "fit_scope": "future model fit, imputation and model selection may consume fit only",
            "calibration_scope": "future interval offset may consume calibration only; never reuse test residuals",
            "test_scope": "evaluation only after freezing model and offset; not a new untouched blind test",
            "calibration_algorithm": {
                "score": "one worst nonnegative residual per group: max_rows(max(low-y, y-high, 0))",
                "rank": "ceil((n_calibration_groups + 1) * coverage), one-based; reject rank > group count",
                "apply": "closed interval [low - offset, high + offset]",
                "minimum_groups": config.min_calibration_groups,
                "crossed_bounds": "reject; do not silently reorder bounds",
            },
            "interpretation": (
                "retrospective protocol candidate over previously analysed extracted values; no coverage guarantee, "
                "experimental correctness claim, new blind test claim, or model-training authorization"
            ),
            "future_metrics": ["row_coverage", "macro_group_coverage", "whole_group_coverage", "mean_width", "median_width", "macro_group_mean_width"],
            "model_or_calibration_bundle_exported": False,
        }
        artifacts = {
            "membership.jsonl": _jsonl_bytes(prepared["memberships"]),
            "groups.jsonl": _jsonl_bytes(prepared["groups"]),
            "feature_schema.json": _json_bytes(prepared["feature_schema"]),
            "protocol.json": _json_bytes(protocol),
        }
        manifest = {
            **CANDIDATE_STATUS, "policy_version": POLICY_VERSION, "mode": "protocol_only",
            "created_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
            "inputs": {
                "modelling_table": {"path": str(table_path), "sha256": _sha256(table_data)},
                "registry": {"path": str(registry_path), "sha256": _sha256(registry_data)},
                "gold_csv": {"path": str(gold_path), "sha256": _sha256(gold_data)},
            },
            "config": prepared["config"], "config_sha256": prepared["config_sha256"],
            "code_sha256": {name: _sha256(path.read_bytes()) for name, path in source_files.items()},
            "membership_sha256": prepared["membership_sha256"],
            "feature_schema_sha256": canonical_sha256(prepared["feature_schema"]),
            "counts": prepared["counts"],
            "excluded_gold_ids": prepared["excluded_gold_ids"],
            "excluded_gold_pdf_sha256": prepared["excluded_gold_pdf_sha256"],
            "artifacts": {name: {"sha256": _sha256(data), "bytes": len(data)} for name, data in artifacts.items()},
        }
        artifacts["split_manifest.json"] = _json_bytes(manifest)
        _publish(out_dir, artifacts, input_paths)
    except (OSError, ValueError, UnicodeError, TypeError) as error:
        print(f"calibration preparation failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({
        "output": str(out_dir), "mode": "protocol_only", "counts": prepared["counts"],
        "membership_sha256": prepared["membership_sha256"], **CANDIDATE_STATUS,
    }, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
