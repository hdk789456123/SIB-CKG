from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import random
import sys
from pathlib import Path

import pytest

from backend.infrastructure.ml.calibration import canonical_sha256

ROOT = Path(__file__).resolve().parents[2]


def _script():
    spec = importlib.util.spec_from_file_location("prepare_ml_calibration", ROOT / "scripts/prepare_ml_calibration.py")
    assert spec and spec.loader
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


def _write_csv(path, rows, fields=None):
    if fields is None:
        fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def inputs(tmp_path):
    tmp_path = tmp_path.resolve()
    registry_rows = [{"paper_id": f"P{i}", "sha256": f"{i:064x}"} for i in range(100)]
    registry_rows += [{"paper_id": "GOLD", "sha256": "f" * 64},
                      {"paper_id": "GOLD_ALIAS", "sha256": "f" * 64}]
    rows = [{"paper_id": f"P{i}", "source_sha256": f"{i:064x}",
             "training_row_position": str(i), "source_run_dir": "run-A",
             "source_prediction_row": str(i), "target": str(80 + i),
             "feature:el_Na": "0.2", "feature:el_Ti": "0", "feature:c_rate": "0.1"}
            for i in range(100)]
    rows += [{"paper_id": name, "source_sha256": "f" * 64, "training_row_position": str(100 + i),
              "source_run_dir": "gold-run", "source_prediction_row": str(i), "target": "do not parse"}
             for i, name in enumerate(("GOLD", "GOLD_ALIAS"))]
    table, registry, gold = tmp_path / "table.csv", tmp_path / "registry.jsonl", tmp_path / "gold.csv"
    _write_csv(table, rows)
    registry.write_text("".join(json.dumps(row) + "\n" for row in registry_rows))
    _write_csv(gold, [{"paper_id": "GOLD", "split": "test"}])
    return {"table": table, "registry": registry, "gold": gold,
            "rows": rows, "registry_rows": registry_rows, "root": tmp_path}


def _arguments(inputs, out):
    return ["--modelling-table", str(inputs["table"]), "--registry", str(inputs["registry"]),
            "--gold-csv", str(inputs["gold"]), "--out-dir", str(out), "--seed", "20261213"]


def _load(out):
    manifest = json.loads((out / "split_manifest.json").read_text())
    membership = [json.loads(line) for line in (out / "membership.jsonl").read_text().splitlines()]
    return manifest, membership


def test_cli_protocol_only_binds_every_input_code_and_output_without_labels_or_models(inputs):
    script = _script()
    before_modules = set(sys.modules)
    out = inputs["root"] / "candidate"
    before = {name: path.read_bytes() for name, path in inputs.items() if isinstance(path, Path) and path.is_file()}
    assert script.main(_arguments(inputs, out)) == 0
    manifest, membership = _load(out)
    assert set(path.name for path in out.iterdir()) == {
        "split_manifest.json", "membership.jsonl", "groups.jsonl", "feature_schema.json", "protocol.json",
    }
    assert manifest["mode"] == "protocol_only"
    assert manifest["protocol_status"] == "retrospective_protocol_candidate"
    assert manifest["artifact_status"] == "candidate_only"
    for flag in ("quality_certified", "gpu_training_authorized", "training_performed", "calibration_performed", "new_blind_test"):
        assert manifest[flag] is False
    assert manifest["counts"]["split_groups"] == {"fit": 60, "calibration": 20, "test": 20}
    assert manifest["counts"]["split_rows"]["excluded"] == 2
    assert manifest["membership_sha256"] == canonical_sha256(membership)
    assert all("target" not in row and not any(key.startswith("feature:") for key in row) for row in membership)
    for label, path_name in (("modelling_table", "table"), ("registry", "registry"), ("gold_csv", "gold")):
        assert manifest["inputs"][label]["sha256"] == hashlib.sha256(inputs[path_name].read_bytes()).hexdigest()
    for name, sha in manifest["code_sha256"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == sha
    assert "backend/infrastructure/graph/formula.py" in manifest["code_sha256"]
    for name, record in manifest["artifacts"].items():
        data = (out / name).read_bytes()
        assert len(data) == record["bytes"]
        assert hashlib.sha256(data).hexdigest() == record["sha256"]
    protocol = json.loads((out / "protocol.json").read_text())
    assert not protocol["model_or_calibration_bundle_exported"]
    assert "not a new untouched blind test" in protocol["test_scope"]
    assert "backend.infrastructure.ml.train" not in set(sys.modules) - before_modules
    assert all(inputs[name].read_bytes() == data for name, data in before.items())


def test_cli_shuffle_keeps_membership_and_test_target_changes_only_change_input_digest(inputs):
    script = _script()
    first = inputs["root"] / "first"
    assert script.main(_arguments(inputs, first)) == 0
    initial, membership = _load(first)
    test_ids = {row["paper_id"] for row in membership if row["split"] == "test"}
    for row in inputs["rows"]:
        if row["paper_id"] in test_ids:
            row["target"] = "an intentionally non-numeric changed label"
    random.Random(15).shuffle(inputs["rows"])
    _write_csv(inputs["table"], inputs["rows"])
    second = inputs["root"] / "second"
    assert script.main(_arguments(inputs, second)) == 0
    changed, changed_membership = _load(second)
    assert changed_membership == membership
    assert changed["membership_sha256"] == initial["membership_sha256"]
    assert changed["config_sha256"] == initial["config_sha256"]
    assert changed["feature_schema_sha256"] == initial["feature_schema_sha256"]
    assert changed["inputs"]["modelling_table"]["sha256"] != initial["inputs"]["modelling_table"]["sha256"]


def test_cli_only_fit_values_select_element_columns(inputs):
    script = _script()
    first = inputs["root"] / "before"
    assert script.main(_arguments(inputs, first)) == 0
    _, membership = _load(first)
    fit_ids = {row["paper_id"] for row in membership if row["split"] == "fit"}
    for row in inputs["rows"]:
        row["feature:el_Fe"] = "0.1" if row["paper_id"] in fit_ids else "not inspected"
        if row["paper_id"] not in fit_ids:
            row["feature:el_Ti"] = "not inspected"
    _write_csv(inputs["table"], inputs["rows"])
    second = inputs["root"] / "after"
    assert script.main(_arguments(inputs, second)) == 0
    schema = json.loads((second / "feature_schema.json").read_text())
    assert schema["fit_nonzero_element_columns"] == ["feature:el_Fe", "feature:el_Na"]
    assert schema["excluded_element_columns"] == ["feature:el_Ti"]


@pytest.mark.parametrize("problem", ["missing_sha", "conflict", "row_sha", "gold_sha", "unknown_feature", "duplicate_columns", "row_width"])
def test_cli_rejects_invalid_contract_without_publishing(inputs, problem):
    script = _script()
    if problem == "missing_sha":
        inputs["registry_rows"][0].pop("sha256")
    elif problem == "conflict":
        inputs["registry_rows"].append({"paper_id": "P0", "sha256": "b" * 64})
    elif problem == "row_sha":
        inputs["rows"][0]["source_sha256"] = "b" * 64
    elif problem == "gold_sha":
        inputs["registry_rows"] = [row for row in inputs["registry_rows"] if row["paper_id"] != "GOLD"]
    elif problem == "unknown_feature":
        inputs["rows"][0]["feature:target"] = "100"
    _write_csv(inputs["table"], inputs["rows"])
    inputs["registry"].write_text("".join(json.dumps(row) + "\n" for row in inputs["registry_rows"]))
    if problem == "duplicate_columns":
        inputs["table"].write_text("paper_id,target,target\nP0,1,2\n")
    elif problem == "row_width":
        inputs["table"].write_text("paper_id,target\nP0,1,2\n")
    out = inputs["root"] / "refused"
    assert script.main(_arguments(inputs, out)) == 1
    assert not out.exists()
    assert not list(out.parent.glob(f".{out.name}.staging-*"))


@pytest.mark.parametrize("kind", ["nonempty", "file", "symlink", "parent_symlink"])
def test_cli_protects_existing_output_and_symlink_paths(inputs, kind):
    script = _script()
    out = inputs["root"] / "out"
    sentinel = inputs["root"] / "sentinel"
    sentinel.mkdir()
    (sentinel / "keep.txt").write_text("keep")
    if kind == "nonempty":
        out.mkdir()
        (out / "keep.txt").write_text("keep")
    elif kind == "file":
        out.write_text("keep")
    elif kind == "symlink":
        out.symlink_to(sentinel, target_is_directory=True)
    else:
        link = inputs["root"] / "link"
        link.symlink_to(sentinel, target_is_directory=True)
        out = link / "new"
    assert script.main(_arguments(inputs, out)) == 1
    assert (sentinel / "keep.txt").read_text() == "keep"
    if kind == "file":
        assert out.read_text() == "keep"
    elif kind == "nonempty":
        assert (out / "keep.txt").read_text() == "keep"
    else:
        assert not (sentinel / "new").exists()


def test_cli_rejects_input_symlink(inputs):
    linked = inputs["root"] / "linked-table.csv"
    linked.symlink_to(inputs["table"])
    inputs["table"] = linked
    assert _script().main(_arguments(inputs, inputs["root"] / "out")) == 1


def test_cli_atomically_replaces_an_empty_directory(inputs):
    out = inputs["root"] / "empty"
    out.mkdir()
    assert _script().main(_arguments(inputs, out)) == 0
    assert (out / "split_manifest.json").is_file()
    assert not list(out.parent.glob(f".{out.name}.staging-*"))


@pytest.mark.parametrize("existing_empty", [True, False])
def test_cli_publish_failure_leaves_no_partial_output_and_preserves_empty_destination(inputs, monkeypatch, existing_empty):
    script = _script()
    out = inputs["root"] / "candidate"
    if existing_empty:
        out.mkdir()

    def fail(source, destination):
        assert Path(source).parent == out.parent
        assert (Path(source) / "split_manifest.json").is_file()
        raise OSError("injected atomic publication failure")

    monkeypatch.setattr(script.os, "replace", fail)
    assert script.main(_arguments(inputs, out)) == 1
    assert out.is_dir() if existing_empty else not out.exists()
    if existing_empty:
        assert not list(out.iterdir())
    assert not list(out.parent.glob(f".{out.name}.staging-*"))


def test_cli_rechecks_directory_before_publication_and_preserves_concurrent_writer(inputs, monkeypatch):
    script = _script()
    out = inputs["root"] / "candidate"
    replace = script.os.replace

    def race(source, destination):
        out.mkdir()
        (out / "concurrent.txt").write_text("preserve concurrent output")
        return replace(source, destination)

    monkeypatch.setattr(script.os, "replace", race)
    assert script.main(_arguments(inputs, out)) == 1
    assert (out / "concurrent.txt").read_text() == "preserve concurrent output"
    assert not (out / "split_manifest.json").exists()
    assert not list(out.parent.glob(f".{out.name}.staging-*"))
