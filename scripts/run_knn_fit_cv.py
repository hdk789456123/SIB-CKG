"""Run the fixed, fit-only R3b kNN family comparison on CPU."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ml.calibrated_experiment import partition_from_rows  # noqa: E402
from backend.infrastructure.ml.knn_fit_cv import (  # noqa: E402
    FIXED_FEATURE_COLUMNS,
    PINNED_PROTOCOL_MANIFEST_SHA256,
    PINNED_TABLE_SHA256,
    PROTOCOL_SEED,
    predeclared_config,
    run_fit_cv,
)

CODE_FILES = (
    "backend/infrastructure/ml/knn_fit_cv.py",
    "scripts/run_knn_fit_cv.py",
    "scripts/run_ml_calibration.py",
    "backend/infrastructure/ml/calibrated_experiment.py",
    "backend/infrastructure/ml/calibration.py",
    "backend/infrastructure/graph/formula.py",
    "scripts/prepare_ml_calibration.py",
)
INPUT_NAMES = {"modelling_table", "registry", "gold_csv"}
PROTOCOL_ARTIFACT_NAMES = {
    "membership.jsonl",
    "groups.jsonl",
    "feature_schema.json",
    "protocol.json",
}
PROTOCOL_DIR_NAMES = {
    "specific_capacity": "specific_capacity_protocol_v2",
    "capacity_retention": "capacity_retention_protocol_v2",
}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    ).encode("utf-8")


def _jsonl_bytes(rows: list[dict[str, Any]]) -> bytes:
    return b"".join(
        (json.dumps(row, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n").encode(
            "utf-8"
        )
        for row in rows
    )


def _plain_path(value: Path) -> Path:
    path = value.expanduser().absolute()
    if ".." in path.parts:
        raise ValueError("parent traversal is not allowed")
    for component in (*reversed(path.parents), path):
        if component.is_symlink():
            raise ValueError(f"symbolic links are not allowed: {component}")
    return path


def _load_verified(protocol_dir: Path, property_name: str, supplied_pin: str):
    expected_pin = PINNED_PROTOCOL_MANIFEST_SHA256[property_name]
    if supplied_pin != expected_pin:
        raise ValueError("manifest SHA must match the externally pinned protocol_v2 digest")
    protocol_dir = _plain_path(protocol_dir)
    if protocol_dir.name != PROTOCOL_DIR_NAMES[property_name]:
        raise ValueError("protocol directory does not match the requested property")
    from scripts.run_ml_calibration import load_verified_protocol

    verified = load_verified_protocol(protocol_dir, expected_pin)
    if verified.manifest_sha256 != expected_pin:
        raise ValueError("verified protocol digest differs from the pinned digest")
    if verified.manifest.get("config", {}).get("seed") != PROTOCOL_SEED:
        raise ValueError("protocol seed differs from the predeclared comparison seed")
    table_sha = verified.manifest.get("inputs", {}).get("modelling_table", {}).get("sha256")
    if table_sha != PINNED_TABLE_SHA256[property_name]:
        raise ValueError("modelling table SHA differs from the externally reviewed input digest")
    return verified


def _fit_partition(verified):
    """Construct exactly the fit role with a data-independent feature schema."""
    memberships = verified.memberships
    fit_members = [row for row in memberships if row.get("split") == "fit"]
    if not fit_members:
        raise ValueError("verified protocol has no fit rows")
    fit_ids = {row["source_row_id"] for row in fit_members}
    if len(fit_ids) != len(fit_members):
        raise ValueError("fit membership contains duplicate source row identities")
    excluded_role_groups = {row["group_id"] for row in memberships if row.get("split") != "fit"}
    partition = partition_from_rows(
        verified.rows,
        memberships,
        FIXED_FEATURE_COLUMNS,
        "fit",
    )
    used_ids = set(partition.sources["source_row_id"])
    if used_ids != fit_ids:
        raise ValueError("constructed partition does not exactly match fit membership")
    used_groups = set(partition.sources["group_id"])
    if used_groups & excluded_role_groups:
        raise ValueError("fit partition overlaps calibration, test or excluded gold source groups")
    if partition.role != "fit":
        raise ValueError("partition constructor returned a non-fit role")
    if tuple(partition.features.columns) != FIXED_FEATURE_COLUMNS:
        raise ValueError("partition constructor did not apply the fixed feature schema")
    return partition


def _current_input_hashes(verified) -> dict[str, str]:
    inputs = verified.manifest.get("inputs")
    if not isinstance(inputs, dict) or set(inputs) != INPUT_NAMES:
        raise ValueError("verified protocol input set is incomplete")
    result = {}
    for name, reference in inputs.items():
        path = _plain_path(Path(reference["path"]))
        if not path.is_file():
            raise ValueError(f"protocol input is no longer a regular file: {name}")
        digest = _sha256(path.read_bytes())
        if digest != reference["sha256"]:
            raise ValueError(f"protocol input changed during candidate run: {name}")
        result[name] = digest
    return result


def _current_code_hashes() -> dict[str, str]:
    result = {}
    for name in CODE_FILES:
        path = _plain_path(PROJECT_ROOT / name)
        result[name] = _sha256(path.read_bytes())
    return result


def _current_protocol_snapshot(verified) -> dict[str, dict[str, str | int]]:
    """Recheck all five frozen files against the externally pinned manifest."""
    directory = _plain_path(verified.directory)
    expected_names = PROTOCOL_ARTIFACT_NAMES | {"split_manifest.json"}
    if not directory.is_dir() or {path.name for path in directory.iterdir()} != expected_names:
        raise ValueError("protocol directory must retain exactly its five frozen files")
    manifest_path = _plain_path(directory / "split_manifest.json")
    if not manifest_path.is_file():
        raise ValueError("protocol manifest is no longer a regular file")
    manifest_data = manifest_path.read_bytes()
    manifest_digest = _sha256(manifest_data)
    if manifest_digest != verified.manifest_sha256:
        raise ValueError("pinned protocol manifest changed during candidate run")
    artifacts = verified.manifest.get("artifacts")
    if not isinstance(artifacts, dict) or set(artifacts) != PROTOCOL_ARTIFACT_NAMES:
        raise ValueError("verified protocol artifact set is incomplete")
    snapshot = {
        "split_manifest.json": {"bytes": len(manifest_data), "sha256": manifest_digest},
    }
    for name, reference in sorted(artifacts.items()):
        if not isinstance(reference, dict) or set(reference) != {"bytes", "sha256"}:
            raise ValueError(f"invalid frozen protocol artifact descriptor: {name}")
        path = _plain_path(directory / name)
        if not path.is_file():
            raise ValueError(f"protocol artifact is no longer a regular file: {name}")
        data = path.read_bytes()
        digest = _sha256(data)
        if (
            type(reference["bytes"]) is not int
            or len(data) != reference["bytes"]
            or digest != reference["sha256"]
        ):
            raise ValueError(f"frozen protocol artifact changed during candidate run: {name}")
        snapshot[name] = {"bytes": len(data), "sha256": digest}
    return snapshot


def _check_output_directory(path: Path, protocol_dir: Path, input_paths: tuple[Path, ...]) -> Path:
    path = _plain_path(path)
    protocol_dir = _plain_path(protocol_dir)
    if path == protocol_dir or path in protocol_dir.parents or protocol_dir in path.parents:
        raise ValueError("output must be independent of the protocol directory")
    for source in input_paths:
        source = _plain_path(source)
        if path == source or path in source.parents or source in path.parents:
            raise ValueError("output must be independent of protocol inputs")
    if path.exists():
        raise ValueError(f"refusing to overwrite existing output path: {path}")
    return path


def _publish(
    path: Path, artifacts: dict[str, bytes], protocol_dir: Path, input_paths: tuple[Path, ...]
) -> None:
    path = _check_output_directory(path, protocol_dir, input_paths)
    path.parent.mkdir(parents=True, exist_ok=True)
    _check_output_directory(path, protocol_dir, input_paths)
    staging = Path(tempfile.mkdtemp(prefix=f".{path.name}.staging-", dir=path.parent))
    try:
        for name, data in artifacts.items():
            with (staging / name).open("xb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        _check_output_directory(path, protocol_dir, input_paths)
        os.replace(staging, path)
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def _build_artifacts(
    verified,
    property_name: str,
    result: dict[str, Any],
    input_sha256: dict[str, str],
    code_sha256: dict[str, str],
    protocol_snapshot: dict[str, dict[str, str | int]],
) -> dict[str, bytes]:
    config = predeclared_config(property_name)
    report = {
        "artifact_status": "candidate_only",
        "protocol_status": "retrospective_protocol_candidate",
        "quality_certified": False,
        "gpu_training_authorized": False,
        "training_performed": True,
        "model_search_performed": False,
        "device": "CPU",
        "gpu_used": False,
        "external_model_calls": 0,
        "test_data_accessed_for_metrics": False,
        "test_partition_constructed": False,
        "calibration_used": False,
        "calibration_partition_constructed": False,
        "gold_data_accessed_for_metrics": False,
        "roles_used": ["fit"],
        "roles_excluded": ["calibration", "test", "excluded_gold_and_pdf_aliases"],
        "new_blind_test": False,
        "property": property_name,
        "rows": result["rows"],
        "fit_source_groups": result["groups"],
        "splitter": {
            "type": "GroupKFold",
            "n_splits": result["folds"],
            "group": "protocol group_id",
        },
        "summary": result["summary"],
        "interpretation": (
            "retrospective fit-only OOF on previously analyzed extracted values; not a new blind test, "
            "scientific correctness certification or causal result"
        ),
        "weighting_caveat": config["weighting_policy"]["comparison_caveat"],
        "protocol_manifest_sha256": verified.manifest_sha256,
        "protocol_files_snapshot": protocol_snapshot,
        "protocol_files_unchanged": True,
        "input_sha256": input_sha256,
        "code_sha256": code_sha256,
    }
    flat_oof = [
        {"model": model, **row}
        for model, rows in result["fit_oof_predictions"].items()
        for row in rows
    ]
    flat_oof.sort(key=lambda row: (row["model"], row["source_row_id"]))
    artifacts = {
        "PREDECLARED_CONFIG.json": _json_bytes(config),
        "fit_oof_predictions.jsonl": _jsonl_bytes(flat_oof),
        "fit_fold_metrics.jsonl": _jsonl_bytes(result["fit_fold_metrics"]),
        "fit_group_metrics.jsonl": _jsonl_bytes(result["fit_group_metrics"]),
        "fit_preprocessing_audit.json": _json_bytes(result["preprocessing"]),
        "candidate_report.json": _json_bytes(report),
    }
    manifest = {
        "artifact_status": "candidate_only",
        "protocol_status": "retrospective_protocol_candidate",
        "quality_certified": False,
        "gpu_training_authorized": False,
        "training_performed": True,
        "model_search_performed": False,
        "device": "CPU",
        "gpu_used": False,
        "external_model_calls": 0,
        "test_data_accessed_for_metrics": False,
        "test_partition_constructed": False,
        "calibration_used": False,
        "calibration_partition_constructed": False,
        "gold_data_accessed_for_metrics": False,
        "roles_used": ["fit"],
        "roles_excluded": ["calibration", "test", "excluded_gold_and_pdf_aliases"],
        "new_blind_test": False,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "property": property_name,
        "protocol_manifest_sha256": verified.manifest_sha256,
        "protocol_files_snapshot": protocol_snapshot,
        "protocol_files_unchanged": True,
        "input_sha256": input_sha256,
        "code_sha256": code_sha256,
        "scikit_learn_version": version("scikit-learn"),
        "numpy_version": version("numpy"),
        "pandas_version": version("pandas"),
        "artifacts": {
            name: {"bytes": len(data), "sha256": _sha256(data)} for name, data in artifacts.items()
        },
    }
    artifacts["experiment_manifest.json"] = _json_bytes(manifest)
    return artifacts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--property", required=True, choices=tuple(PROTOCOL_DIR_NAMES))
    parser.add_argument("--protocol-dir", required=True, type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        verified = _load_verified(args.protocol_dir, args.property, args.manifest_sha256)
        output_path = _check_output_directory(
            args.out_dir,
            verified.directory,
            tuple(Path(row["path"]) for row in verified.manifest["inputs"].values()),
        )
        input_sha_before = _current_input_hashes(verified)
        code_sha_before = _current_code_hashes()
        protocol_snapshot_before = _current_protocol_snapshot(verified)
        partition = _fit_partition(verified)
        result = run_fit_cv(partition, property_name=args.property)
        input_sha_after = _current_input_hashes(verified)
        code_sha_after = _current_code_hashes()
        protocol_snapshot_after = _current_protocol_snapshot(verified)
        if input_sha_before != input_sha_after:
            raise ValueError("protocol inputs changed during candidate run")
        if code_sha_before != code_sha_after:
            raise ValueError("candidate or dependency code changed during candidate run")
        if protocol_snapshot_before != protocol_snapshot_after:
            raise ValueError("frozen protocol files changed during candidate run")
        artifacts = _build_artifacts(
            verified,
            args.property,
            result,
            input_sha_after,
            code_sha_after,
            protocol_snapshot_after,
        )
        _publish(
            output_path,
            artifacts,
            verified.directory,
            tuple(Path(row["path"]) for row in verified.manifest["inputs"].values()),
        )
        print(json.dumps(result["summary"], ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError, ImportError, OverflowError) as error:
        print(f"R3b kNN fit-only CV failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
