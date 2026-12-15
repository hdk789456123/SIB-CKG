from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import pickle
import random
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from backend.infrastructure.ml import calibrated_experiment as experiment
from backend.infrastructure.ml.calibration import canonical_sha256

ROOT = Path(__file__).resolve().parents[2]


def _script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


class SyntheticQuantile:
    fits = []

    def __init__(self, shift):
        self.shift = shift

    def fit(self, X, y, sample_weight):
        type(self).fits.append((X.copy(), y.copy(), sample_weight.copy()))
        self.mean = float(np.average(y, weights=sample_weight))
        return self

    def predict(self, X):
        return np.full(len(X), self.mean + self.shift)


@pytest.fixture
def synthetic(monkeypatch):
    SyntheticQuantile.fits = []
    monkeypatch.setattr(experiment, "_fixed_models", lambda seed: {
        "p10": SyntheticQuantile(-3), "p50": SyntheticQuantile(0), "p90": SyntheticQuantile(3),
    })
    return SyntheticQuantile


@pytest.fixture
def source(tmp_path):
    tmp_path = tmp_path.resolve()
    table, registry, gold = tmp_path / "table.csv", tmp_path / "registry.jsonl", tmp_path / "gold.csv"
    registry_rows = [{"paper_id": f"P{i}", "sha256": f"{i:064x}"} for i in range(100)]
    registry_rows += [{"paper_id": "GOLD", "sha256": "f" * 64},
                      {"paper_id": "GOLD_ALIAS", "sha256": "f" * 64}]
    rows = [{"paper_id": f"P{i // 2}", "training_row_position": str(i), "source_run_dir": "run",
             "source_prediction_row": str(i), "target": str(80 + i), "sample_weight": "0.5",
             "feature:el_Na": "0.2", "feature:c_rate": "0.1" if i % 2 else "",
             "feature:temperature_C": "", "feature:el_Ti": "0"} for i in range(200)]
    rows += [{"paper_id": name, "training_row_position": str(200 + index),
              "source_run_dir": "gold-run", "source_prediction_row": str(index),
              "target": "excluded gold target must never be parsed", "sample_weight": "bad"}
             for index, name in enumerate(("GOLD", "GOLD_ALIAS"))]
    _write_csv(table, rows)
    registry.write_text("".join(json.dumps(row) + "\n" for row in registry_rows))
    _write_csv(gold, [{"paper_id": "GOLD"}])
    preparation = _script("prepare_ml_calibration")

    def prepare(name):
        directory = tmp_path / name
        assert preparation.main(["--modelling-table", str(table), "--registry", str(registry),
                                 "--gold-csv", str(gold), "--out-dir", str(directory), "--seed", "20261213"]) == 0
        pin = hashlib.sha256((directory / "split_manifest.json").read_bytes()).hexdigest()
        return directory, pin

    directory, pin = prepare("protocol")
    return {"root": tmp_path, "table": table, "registry": registry, "gold": gold,
            "rows": rows, "registry_rows": registry_rows, "directory": directory, "pin": pin, "prepare": prepare}


def _args(source, out):
    return ["--protocol-dir", str(source["directory"]), "--manifest-sha256", source["pin"], "--out-dir", str(out)]


def _jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _manifest(source):
    return json.loads((source["directory"] / "split_manifest.json").read_text())


def _repin(source, manifest):
    path = source["directory"] / "split_manifest.json"
    path.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    source["pin"] = hashlib.sha256(path.read_bytes()).hexdigest()


def _rewrite_artifact(source, manifest, name, data):
    path = source["directory"] / name
    path.write_bytes(data)
    manifest["artifacts"][name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def test_protocol_verification_finishes_before_fitting_and_export_is_fully_bound(source, synthetic):
    script = _script("run_ml_calibration")
    protected = {path: path.read_bytes() for path in source["directory"].iterdir()}
    protected.update({source[key]: source[key].read_bytes() for key in ("table", "registry", "gold")})
    out = source["root"] / "candidate"
    assert script.main(_args(source, out)) == 0
    assert len(synthetic.fits) == 3
    manifest = json.loads((out / "experiment_manifest.json").read_text())
    report = json.loads((out / "calibration_report.json").read_text())
    metadata = json.loads((out / "model_metadata.json").read_text())
    assert manifest["artifact_status"] == "candidate_only" and not manifest["quality_certified"]
    assert not manifest["new_blind_test"] and not manifest["gpu_training_authorized"]
    assert not manifest["recommendation_enabled"] and manifest["device"] == "CPU"
    assert manifest["training_performed"] and manifest["calibration_performed"]
    assert manifest["protocol_manifest_sha256"] == source["pin"]
    assert report["calibration"]["n_groups"] == 20 and report["calibration"]["rank"] == 17
    assert report["test"]["rows"] == 40 and report["test"]["groups"] == 20
    assert "point_mae" in report["test"]
    for name, record in manifest["artifacts"].items():
        data = (out / name).read_bytes()
        assert len(data) == record["bytes"] and hashlib.sha256(data).hexdigest() == record["sha256"]
    for name, sha in manifest["code_sha256"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == sha
    assert metadata["features"] and metadata["calibration"]["n_groups"] == 20
    predictions = _jsonl(out / "test_predictions.jsonl")
    assert len({row["source_row_id"] for row in predictions}) == 40
    assert all(row["split"] == "test" and row["paper_id"] not in {"GOLD", "GOLD_ALIAS"} for row in predictions)
    assert all(path.read_bytes() == data for path, data in protected.items())
    bundle = pickle.loads((out / "candidate_bundle.pkl").read_bytes())
    verified = script.load_verified_protocol(source["directory"], source["pin"])
    test = experiment.partition_from_rows(verified.rows, verified.memberships, verified.feature_schema["columns"], "test")
    restored = experiment.evaluate_test(bundle, test)
    assert restored.predictions.to_dict("records") == predictions


def test_stage_access_traps_prevent_test_reads_before_models_and_offset_are_frozen(source, synthetic, monkeypatch):
    script = _script("run_ml_calibration")
    verified = script.load_verified_protocol(source["directory"], source["pin"])
    membership = {row["paper_id"]: row["split"] for row in verified.memberships}
    stage = {"calibrated": False, "evaluations": 0}

    class GuardedRow(dict):
        def get(self, key, default=None):
            if key == "target" and membership[self["paper_id"]] == "test":
                assert stage["calibrated"], "test target read before offset frozen"
            return super().get(key, default)

    original_calibrate, original_evaluate = script.calibrate_quantiles, script.evaluate_test

    def calibrate(*args, **kwargs):
        bundle, evaluation = original_calibrate(*args, **kwargs)
        stage["calibrated"] = True
        return bundle, evaluation

    def evaluate(*args, **kwargs):
        assert stage["calibrated"]
        stage["evaluations"] += 1
        return original_evaluate(*args, **kwargs)

    monkeypatch.setattr(script, "calibrate_quantiles", calibrate)
    monkeypatch.setattr(script, "evaluate_test", evaluate)
    guarded = replace(verified, rows=[GuardedRow(row) for row in verified.rows])
    script.run_experiment(guarded)
    assert stage["evaluations"] == 1


def test_changing_only_test_targets_keeps_models_offset_and_membership_but_changes_full_input_sha(source, synthetic):
    script = _script("run_ml_calibration")
    first = source["root"] / "first"
    assert script.main(_args(source, first)) == 0
    initial = pickle.loads((first / "candidate_bundle.pkl").read_bytes())
    original_manifest = json.loads((first / "experiment_manifest.json").read_text())
    membership = _jsonl(source["directory"] / "membership.jsonl")
    test_ids = {row["paper_id"] for row in membership if row["split"] == "test"}
    for row in source["rows"]:
        if row["paper_id"] in test_ids:
            row["target"] = str(float(row["target"]) + 1e6)
    random.Random(1).shuffle(source["rows"])
    _write_csv(source["table"], source["rows"])
    assert script.main(_args(source, source["root"] / "stale-input")) == 1
    directory, pin = source["prepare"]("changed-protocol")
    changed_source = {**source, "directory": directory, "pin": pin}
    second = source["root"] / "second"
    assert script.main(_args(changed_source, second)) == 0
    changed = pickle.loads((second / "candidate_bundle.pkl").read_bytes())
    changed_manifest = json.loads((second / "experiment_manifest.json").read_text())
    assert pickle.dumps(initial.fitted) == pickle.dumps(changed.fitted)
    assert initial.calibration == changed.calibration
    assert original_manifest["membership_sha256"] == changed_manifest["membership_sha256"]
    assert original_manifest["inputs"]["modelling_table"]["sha256"] != changed_manifest["inputs"]["modelling_table"]["sha256"]
    first_rows, second_rows = _jsonl(first / "test_predictions.jsonl"), _jsonl(second / "test_predictions.jsonl")
    assert [row["source_row_id"] for row in first_rows] == [row["source_row_id"] for row in second_rows]
    for key in ("p10", "p50", "p90", "effective_low", "effective_high", "calibrated_low", "calibrated_high"):
        assert [row[key] for row in first_rows] == [row[key] for row in second_rows]


@pytest.mark.parametrize("problem", ["manifest_pin", "input_sha", "artifact_sha", "artifact_size", "code_sha",
                                    "schema", "membership", "registry_conflict", "protocol_algorithm", "config_sha"])
def test_failed_bindings_or_reconstruction_prevent_any_model_fit(source, synthetic, problem):
    script = _script("run_ml_calibration")
    manifest = _manifest(source)
    if problem == "manifest_pin":
        source["pin"] = "0" * 64
    elif problem == "input_sha":
        source["table"].write_bytes(source["table"].read_bytes() + b"\n")
    elif problem == "artifact_sha":
        path = source["directory"] / "membership.jsonl"
        path.write_bytes(path.read_bytes() + b"\n")
    elif problem == "artifact_size":
        manifest["artifacts"]["groups.jsonl"]["bytes"] += 1
    elif problem == "code_sha":
        manifest["code_sha256"]["backend/infrastructure/graph/formula.py"] = "0" * 64
    elif problem == "schema":
        schema = json.loads((source["directory"] / "feature_schema.json").read_text())
        schema["columns"].append("feature:el_Ti")
        _rewrite_artifact(source, manifest, "feature_schema.json", script._json_bytes(schema))
        manifest["feature_schema_sha256"] = canonical_sha256(schema)
    elif problem == "membership":
        rows = _jsonl(source["directory"] / "membership.jsonl")
        rows[0]["split"] = "test" if rows[0]["split"] != "test" else "fit"
        _rewrite_artifact(source, manifest, "membership.jsonl", script._jsonl_bytes(rows))
        manifest["membership_sha256"] = canonical_sha256(rows)
    elif problem == "registry_conflict":
        with source["registry"].open("a") as handle:
            handle.write(json.dumps({"paper_id": "P0", "sha256": "a" * 64}) + "\n")
        manifest["inputs"]["registry"]["sha256"] = hashlib.sha256(source["registry"].read_bytes()).hexdigest()
    elif problem == "protocol_algorithm":
        protocol = json.loads((source["directory"] / "protocol.json").read_text())
        protocol["calibration_algorithm"]["score"] = "use test rows"
        _rewrite_artifact(source, manifest, "protocol.json", script._json_bytes(protocol))
    elif problem == "config_sha":
        manifest["config_sha256"] = "0" * 64
    if problem not in {"manifest_pin", "input_sha", "artifact_sha"}:
        _repin(source, manifest)
    out = source["root"] / "refused"
    assert script.main(_args(source, out)) == 1
    assert not synthetic.fits and not out.exists()


@pytest.mark.parametrize("kind", ["nonempty", "file", "symlink", "parent_symlink", "inside_protocol"])
def test_output_directory_protection_precedes_any_fit(source, synthetic, kind):
    script = _script("run_ml_calibration")
    out = source["root"] / "out"
    sentinel = source["root"] / "sentinel"
    sentinel.mkdir()
    (sentinel / "keep").write_text("preserve")
    if kind == "nonempty":
        out.mkdir()
        (out / "keep").write_text("preserve")
    elif kind == "file":
        out.write_text("preserve")
    elif kind == "symlink":
        out.symlink_to(sentinel, target_is_directory=True)
    elif kind == "parent_symlink":
        out.symlink_to(sentinel, target_is_directory=True)
        out = out / "new"
    else:
        out = source["directory"] / "new-output"
    assert script.main(_args(source, out)) == 1
    assert not synthetic.fits and (sentinel / "keep").read_text() == "preserve"


def test_atomic_publish_failure_preserves_empty_destination_and_cleans_staging(source, synthetic, monkeypatch):
    script = _script("run_ml_calibration")
    out = source["root"] / "empty"
    out.mkdir()

    def fail(staging, destination):
        assert (Path(staging) / "candidate_bundle.pkl").is_file()
        raise OSError("injected publication failure")

    monkeypatch.setattr(script.os, "replace", fail)
    assert script.main(_args(source, out)) == 1
    assert out.is_dir() and not list(out.iterdir())
    assert not list(out.parent.glob(f".{out.name}.staging-*"))


def test_input_changed_during_cpu_fitting_prevents_publication(source, synthetic, monkeypatch):
    script = _script("run_ml_calibration")
    original = script.run_experiment

    def mutate(verified):
        artifacts = original(verified)
        source["table"].write_bytes(source["table"].read_bytes() + b"\n")
        return artifacts

    monkeypatch.setattr(script, "run_experiment", mutate)
    out = source["root"] / "refused"
    assert script.main(_args(source, out)) == 1
    assert not out.exists()


def test_calibration_cannot_mutate_the_frozen_fit_models(source, synthetic, monkeypatch):
    script = _script("run_ml_calibration")
    original = script.calibrate_quantiles

    def mutate(fitted, *args, **kwargs):
        result = original(fitted, *args, **kwargs)
        fitted.models["p50"].mean += 1
        return result

    monkeypatch.setattr(script, "calibrate_quantiles", mutate)
    out = source["root"] / "refused"
    assert script.main(_args(source, out)) == 1
    assert not out.exists()
