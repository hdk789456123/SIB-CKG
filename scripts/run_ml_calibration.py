"""Run one fixed CPU quantile experiment from a pinned, frozen preparation protocol.

Requires the SHA256 of split_manifest.json as an external trust anchor. This command
does not tune models, activate recommendation or modify any historical model artifact.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import pickle
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ml.calibrated_experiment import (
    BUNDLE_VERSION,
    EXPERIMENT_STATUS,
    FIXED_QUANTILE_PARAMETERS,
    calibrate_quantiles,
    evaluate_test,
    fit_quantiles,
    model_metadata,
    partition_from_rows,
)
from backend.infrastructure.ml.calibration import (
    CANDIDATE_STATUS,
    POLICY_VERSION,
    SplitConfig,
    canonical_sha256,
    prepare_calibration_protocol,
)

PREPARATION_FILES = {"membership.jsonl", "groups.jsonl", "feature_schema.json", "protocol.json"}
PREPARATION_CODE = {
    "backend/infrastructure/ml/calibration.py", "scripts/prepare_ml_calibration.py",
    "backend/infrastructure/graph/formula.py",
}
INPUT_NAMES = {"modelling_table", "registry", "gold_csv"}
EXPERIMENT_CODE = (
    "backend/infrastructure/ml/calibrated_experiment.py", "scripts/run_ml_calibration.py",
    "backend/infrastructure/ml/calibration.py", "backend/infrastructure/graph/formula.py",
)
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _jsonl_bytes(rows: list[dict]) -> bytes:
    return b"".join((json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode("utf-8") for row in rows)


def _plain_path(value: Path) -> Path:
    path = value.expanduser().absolute()
    if ".." in path.parts:
        raise ValueError("parent traversal is not allowed")
    for component in (*reversed(path.parents), path):
        if component.is_symlink():
            raise ValueError(f"symbolic links are not allowed: {component}")
    return path


def _read_file(path: Path) -> tuple[Path, bytes]:
    path = _plain_path(path)
    if not path.is_file():
        raise ValueError(f"expected regular input file: {path}")
    return path, path.read_bytes()


def _object(data: bytes) -> dict:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid_constant(value):
        raise ValueError(f"non-finite JSON constant: {value}")

    result = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique, parse_constant=invalid_constant)
    if not isinstance(result, dict):
        raise ValueError("expected a JSON object")
    return result


def _jsonl(data: bytes) -> list[dict]:
    return [_object(line.encode("utf-8")) for line in data.decode("utf-8-sig").splitlines() if line.strip()]


def _csv(data: bytes, label: str) -> tuple[list[dict], list[str]]:
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    fields = reader.fieldnames
    if not fields or len(fields) != len(set(fields)) or any(not field or field != field.strip() for field in fields):
        raise ValueError(f"invalid {label} CSV header")
    rows = list(reader)
    if any(None in row or any(value is None for value in row.values()) for row in rows):
        raise ValueError(f"invalid {label} CSV row width")
    return rows, fields


def _digest(value: object, label: str) -> str:
    if not isinstance(value, str) or not _DIGEST.fullmatch(value):
        raise ValueError(f"invalid SHA256: {label}")
    return value


@dataclass(frozen=True)
class VerifiedProtocol:
    directory: Path
    manifest_sha256: str
    manifest: dict
    protocol: dict
    feature_schema: dict
    memberships: list[dict]
    rows: list[dict]
    input_paths: tuple[Path, ...]


def load_verified_protocol(directory: Path, expected_manifest_sha256: str) -> VerifiedProtocol:
    """Pin the manifest then rederive all identities and fit-only schema before fitting."""
    expected_manifest_sha256 = _digest(expected_manifest_sha256, "pinned preparation manifest")
    directory = _plain_path(directory)
    if not directory.is_dir() or {path.name for path in directory.iterdir()} != PREPARATION_FILES | {"split_manifest.json"}:
        raise ValueError("preparation directory must contain exactly its five frozen files")
    manifest_path, manifest_data = _read_file(directory / "split_manifest.json")
    if _sha256(manifest_data) != expected_manifest_sha256:
        raise ValueError("pinned preparation manifest SHA mismatch")
    manifest = _object(manifest_data)
    for key, value in CANDIDATE_STATUS.items():
        if type(manifest.get(key)) is not type(value) or manifest.get(key) != value:
            raise ValueError(f"preparation status mismatch: {key}")
    if manifest.get("policy_version") != POLICY_VERSION or manifest.get("mode") != "protocol_only":
        raise ValueError("unsupported preparation policy or mode")
    config_raw = manifest.get("config")
    if not isinstance(config_raw, dict) or canonical_sha256(config_raw) != manifest.get("config_sha256"):
        raise ValueError("preparation config SHA mismatch")
    config = SplitConfig(**config_raw)
    config.validate()
    if config.coverage != 0.8:
        raise ValueError("this fixed experiment requires frozen 80 percent coverage")
    code = manifest.get("code_sha256")
    if not isinstance(code, dict) or set(code) != PREPARATION_CODE:
        raise ValueError("preparation code SHA set is incomplete")
    for name, sha in code.items():
        _, data = _read_file(PROJECT_ROOT / name)
        if _sha256(data) != _digest(sha, name):
            raise ValueError(f"preparation source code SHA mismatch: {name}")
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict) or set(artifacts) != PREPARATION_FILES:
        raise ValueError("preparation artifact SHA set is incomplete")
    artifact_data = {}
    for name, reference in artifacts.items():
        _, data = _read_file(directory / name)
        if not isinstance(reference, dict) or set(reference) != {"bytes", "sha256"}:
            raise ValueError("invalid preparation artifact descriptor")
        if type(reference["bytes"]) is not int or reference["bytes"] != len(data) or _sha256(data) != _digest(reference["sha256"], name):
            raise ValueError(f"preparation artifact SHA/size mismatch: {name}")
        artifact_data[name] = data
    inputs = manifest.get("inputs")
    if not isinstance(inputs, dict) or set(inputs) != INPUT_NAMES:
        raise ValueError("preparation input SHA set is incomplete")
    input_data, input_paths = {}, []
    for name, reference in inputs.items():
        if not isinstance(reference, dict) or set(reference) != {"path", "sha256"} or not isinstance(reference["path"], str):
            raise ValueError("invalid preparation input descriptor")
        path, data = _read_file(Path(reference["path"]))
        if _sha256(data) != _digest(reference["sha256"], name):
            raise ValueError(f"preparation input SHA mismatch: {name}")
        input_data[name] = data
        input_paths.append(path)
    rows, columns = _csv(input_data["modelling_table"], "modelling table")
    gold_rows, gold_columns = _csv(input_data["gold_csv"], "gold")
    if not {"paper_id", "target"} <= set(columns) or "paper_id" not in gold_columns:
        raise ValueError("missing modelling target or source identity columns")
    reconstructed = prepare_calibration_protocol(
        rows, _jsonl(input_data["registry"]), [row["paper_id"] for row in gold_rows], config=config,
        feature_columns=[column for column in columns if column.startswith("feature:")],
    )
    memberships = _jsonl(artifact_data["membership.jsonl"])
    groups = _jsonl(artifact_data["groups.jsonl"])
    schema = _object(artifact_data["feature_schema.json"])
    if memberships != reconstructed["memberships"] or groups != reconstructed["groups"]:
        raise ValueError("preparation source membership/groups differ from independently reconstructed inputs")
    if schema != reconstructed["feature_schema"]:
        raise ValueError("preparation fit-only feature schema differs from reconstructed inputs")
    for key in ("config", "config_sha256", "membership_sha256", "counts", "excluded_gold_ids", "excluded_gold_pdf_sha256"):
        if manifest.get(key) != reconstructed[key]:
            raise ValueError(f"preparation reconstructed {key} mismatch")
    if manifest.get("feature_schema_sha256") != canonical_sha256(schema):
        raise ValueError("preparation feature schema SHA mismatch")
    protocol = _object(artifact_data["protocol.json"])
    for key, value in CANDIDATE_STATUS.items():
        if type(protocol.get(key)) is not type(value) or protocol.get(key) != value:
            raise ValueError(f"preparation protocol status mismatch: {key}")
    if protocol.get("config") != config_raw or protocol.get("policy_version") != POLICY_VERSION or protocol.get("mode") != "protocol_only":
        raise ValueError("preparation protocol config/policy mismatch")
    expected_algorithm = {
        "score": "one worst nonnegative residual per group: max_rows(max(low-y, y-high, 0))",
        "rank": "ceil((n_calibration_groups + 1) * coverage), one-based; reject rank > group count",
        "apply": "closed interval [low - offset, high + offset]",
        "minimum_groups": config.min_calibration_groups,
        "crossed_bounds": "reject; do not silently reorder bounds",
    }
    if protocol.get("calibration_algorithm") != expected_algorithm or protocol.get("model_or_calibration_bundle_exported") is not False:
        raise ValueError("unsupported preparation calibration contract")
    return VerifiedProtocol(directory, expected_manifest_sha256, manifest, protocol, schema,
                            memberships, rows, tuple([manifest_path, *input_paths]))


def _check_destination(path: Path, inputs: tuple[Path, ...], protocol_dir: Path) -> Path:
    path = _plain_path(path)
    if path == protocol_dir or protocol_dir in path.parents or path in protocol_dir.parents:
        raise ValueError("output must be independent of preparation directory")
    if any(path == source or path in source.parents for source in inputs):
        raise ValueError("output must be independent of input paths")
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise ValueError("refusing to overwrite nonempty output directory")
    return path


def _publish(path: Path, artifacts: dict[str, bytes], verified: VerifiedProtocol) -> None:
    path = _check_destination(path, verified.input_paths, verified.directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    _check_destination(path, verified.input_paths, verified.directory)
    staging = Path(tempfile.mkdtemp(prefix=f".{path.name}.staging-", dir=path.parent))
    try:
        for name, data in artifacts.items():
            with (staging / name).open("xb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        _check_destination(path, verified.input_paths, verified.directory)
        os.replace(staging, path)
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def run_experiment(verified: VerifiedProtocol) -> dict[str, bytes]:
    """Build each role only when its stage is reached; test cannot affect prior stages."""
    config = verified.manifest["config"]
    code_sha256 = {name: _sha256((PROJECT_ROOT / name).read_bytes()) for name in EXPERIMENT_CODE}
    columns = verified.feature_schema["columns"]
    fit = partition_from_rows(verified.rows, verified.memberships, columns, "fit")
    fitted = fit_quantiles(fit, columns, seed=config["seed"], min_fit_groups=config["min_fit_groups"])
    frozen_fit_bytes = pickle.dumps(fitted, protocol=pickle.HIGHEST_PROTOCOL)
    calibration = partition_from_rows(verified.rows, verified.memberships, columns, "calibration")
    bundle, calibration_evaluation = calibrate_quantiles(
        fitted, calibration, coverage=config["coverage"], min_groups=config["min_calibration_groups"],
    )
    if pickle.dumps(fitted, protocol=pickle.HIGHEST_PROTOCOL) != frozen_fit_bytes:
        raise ValueError("frozen fit model/median state changed during calibration")
    # Serialize the frozen state before constructing/reading test features or targets.
    bundle_bytes = pickle.dumps(bundle, protocol=pickle.HIGHEST_PROTOCOL)
    test = partition_from_rows(verified.rows, verified.memberships, columns, "test")
    test_evaluation = evaluate_test(bundle, test)
    if pickle.dumps(bundle, protocol=pickle.HIGHEST_PROTOCOL) != bundle_bytes:
        raise ValueError("frozen model/calibration state changed during test evaluation")
    status = {**EXPERIMENT_STATUS, "training_performed": True, "calibration_performed": True,
              "recommendation_enabled": False, "device": "CPU", "model_search_performed": False,
              "external_model_calls": 0, "gpu_used": False}
    metadata = {**model_metadata(bundle), **status,
                "libraries": {name: version(name) for name in ("numpy", "pandas", "scikit-learn")},
                "protocol_manifest_sha256": verified.manifest_sha256,
                "preparation_input_sha256": {name: value["sha256"] for name, value in verified.manifest["inputs"].items()},
                "config_sha256": verified.manifest["config_sha256"],
                "membership_sha256": verified.manifest["membership_sha256"],
                "feature_schema_sha256": verified.manifest["feature_schema_sha256"]}
    report = {
        **status, "bundle_version": BUNDLE_VERSION,
        "calibration": {"n_groups": bundle.calibration.n_groups, "rank": bundle.calibration.rank,
                        "coverage": bundle.calibration.coverage, "offset": bundle.calibration.quantile,
                        "metrics": calibration_evaluation.summary},
        "test": test_evaluation.summary,
        "bound_policy": metadata["bound_policy"],
        "test_interpretation": "previously analysed corpus, new retrospective protocol; not a new blind test",
        "interval_interpretation": "coverage against extracted values; not scientific correctness or guaranteed future coverage",
    }
    artifacts = {
        "candidate_bundle.pkl": bundle_bytes,
        "model_metadata.json": _json_bytes(metadata),
        "calibration_report.json": _json_bytes(report),
        "calibration_predictions.jsonl": _jsonl_bytes(calibration_evaluation.predictions.to_dict("records")),
        "test_predictions.jsonl": _jsonl_bytes(test_evaluation.predictions.to_dict("records")),
        "calibration_group_metrics.jsonl": _jsonl_bytes(calibration_evaluation.group_metrics.to_dict("records")),
        "test_group_metrics.jsonl": _jsonl_bytes(test_evaluation.group_metrics.to_dict("records")),
    }
    if code_sha256 != {name: _sha256((PROJECT_ROOT / name).read_bytes()) for name in EXPERIMENT_CODE}:
        raise ValueError("experiment source code changed during fitting/evaluation")
    run_manifest = {
        **status, "bundle_version": BUNDLE_VERSION,
        "created_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
        "protocol_directory": str(verified.directory), "protocol_manifest_sha256": verified.manifest_sha256,
        "inputs": verified.manifest["inputs"], "preparation_code_sha256": verified.manifest["code_sha256"],
        "config": {"split": config, "fixed_models": FIXED_QUANTILE_PARAMETERS},
        "config_sha256": canonical_sha256({"split": config, "fixed_models": FIXED_QUANTILE_PARAMETERS}),
        "membership_sha256": verified.manifest["membership_sha256"],
        "code_sha256": code_sha256,
        "artifacts": {name: {"bytes": len(data), "sha256": _sha256(data)} for name, data in artifacts.items()},
    }
    artifacts["experiment_manifest.json"] = _json_bytes(run_manifest)
    return artifacts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--protocol-dir", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True, help="pinned SHA256 of preparation split_manifest.json")
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        verified = load_verified_protocol(args.protocol_dir, args.manifest_sha256)
        out = _check_destination(args.out_dir, verified.input_paths, verified.directory)
        artifacts = run_experiment(verified)
        # Refuse to publish a candidate if any frozen source changed during CPU fitting.
        load_verified_protocol(args.protocol_dir, args.manifest_sha256)
        exported_code = _object(artifacts["experiment_manifest.json"])["code_sha256"]
        if exported_code != {name: _sha256((PROJECT_ROOT / name).read_bytes()) for name in EXPERIMENT_CODE}:
            raise ValueError("experiment source changed before publication")
        _publish(out, artifacts, verified)
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, OverflowError) as error:
        print(f"calibration experiment failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"output": str(out), "bundle_version": BUNDLE_VERSION,
                      "status": "completed_offline_candidate", **EXPERIMENT_STATUS}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
