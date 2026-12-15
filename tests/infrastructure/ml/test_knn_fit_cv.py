from __future__ import annotations

import hashlib
import json
import math
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from backend.infrastructure.ml.calibrated_experiment import Partition
from backend.infrastructure.ml.calibration import SplitConfig, prepare_calibration_protocol
from backend.infrastructure.ml.knn_fit_cv import (
    CANDIDATE_CONFIG,
    FIXED_FEATURE_COLUMNS,
    PINNED_PROTOCOL_MANIFEST_SHA256,
    PINNED_TABLE_SHA256,
    PROTOCOL_SEED,
    FoldPreprocessor,
    _metrics,
    predeclared_config,
    run_fit_cv,
    validate_fit_partition,
)
from scripts import run_knn_fit_cv as runner


def _synthetic_partition(*, role: str = "fit") -> Partition:
    rows = []
    ids = []
    groups = []
    papers = []
    shas = []
    targets = []
    weights = []
    for group_index in range(10):
        group_id = f"source-group-{group_index:02d}"
        pdf_sha = f"{group_index + 1:064x}"
        for alias_index in range(2):
            source_row_id = f"row-{group_index:02d}-{alias_index}"
            paper_id = f"P{group_index:03d}{alias_index}"
            feature_row = {name: np.nan for name in FIXED_FEATURE_COLUMNS}
            feature_row["feature:el_Na"] = 0.1 + group_index * 0.03
            feature_row["feature:el_Fe"] = 0.2 + alias_index * 0.05
            feature_row["feature:c_rate"] = float(group_index + alias_index)
            feature_row["feature:voltage_high_V"] = 3.8 + group_index * 0.01
            rows.append(feature_row)
            ids.append(source_row_id)
            groups.append(group_id)
            papers.append(paper_id)
            shas.append(pdf_sha)
            targets.append(float(10 * group_index + alias_index))
            weights.append(0.5 + 0.05 * alias_index)
    index = pd.Index(ids, name="source_row_id")
    features = pd.DataFrame(rows, index=index, columns=FIXED_FEATURE_COLUMNS, dtype=float)
    targets_series = pd.Series(targets, index=index, name="target", dtype=float)
    weights_series = pd.Series(weights, index=index, name="sample_weight", dtype=float)
    sources = pd.DataFrame(
        {
            "source_row_id": ids,
            "group_id": groups,
            "paper_id": papers,
            "source_sha256": shas,
        },
        index=index,
    )
    return Partition(role, features, targets_series, sources, weights_series)


def test_candidate_contract_is_fixed_and_documents_weighting_difference():
    assert PINNED_PROTOCOL_MANIFEST_SHA256 == {
        "specific_capacity": "3d27c64bc376c7ef692abf7158bed801c26325beffbec2a1bbdcc744cf4c2bbd",
        "capacity_retention": "b408df2be888bf838acc02817a24594c4de9804bb6f3ce097ec1b6bf9bee8ff5",
    }
    assert PINNED_TABLE_SHA256 == {
        "specific_capacity": "0b498aa07414fd465d53310b85a841f6e337f741288230449e8c10716e577dff",
        "capacity_retention": "05e528a72d268c6f36ffcaa635c7b13bc17a49be775ce13fbca35f4cd9f7af21",
    }
    config = predeclared_config("specific_capacity")
    assert config["protocol_seed"] == PROTOCOL_SEED == 20261213
    assert config["splitter"] == {"type": "GroupKFold", "n_splits": 5, "group": "protocol group_id"}
    assert config["feature_schema"]["columns"] == list(FIXED_FEATURE_COLUMNS)
    by_name = {row["name"]: row for row in CANDIDATE_CONFIG}
    assert set(by_name) == {
        "mean_baseline",
        "ridge",
        "random_forest",
        "hist_gradient_boosting",
        "knn",
    }
    assert by_name["knn"]["parameters"] == {
        "n_neighbors": 5,
        "weights": "uniform",
        "metric": "minkowski",
        "p": 2,
        "n_jobs": 1,
    }
    assert by_name["knn"]["fit_sample_weight"] == "none_supported_by_sklearn_estimator"
    assert by_name["ridge"]["parameters"] == {"alpha": 1.0}
    assert config["model_selection"] == "none; all parameters fixed before run"
    assert config["roles_used"] == ["fit"]
    assert set(config["roles_excluded"]) == {"calibration", "test", "excluded_gold_and_pdf_aliases"}


def test_metrics_use_the_predeclared_mae_rmse_and_r2_formulas():
    result = _metrics(np.array([1.0, 2.0, 3.0]), np.array([2.0, 2.0, 4.0]))
    assert result["mae"] == pytest.approx(2 / 3)
    assert result["rmse"] == pytest.approx(math.sqrt(2 / 3))
    assert result["r2"] == pytest.approx(0.0)
    assert _metrics(np.array([1.0]), np.array([2.0]))["r2"] is None


def test_fold_preprocessing_is_fit_on_train_only_and_handles_missing_columns():
    columns = FIXED_FEATURE_COLUMNS
    train = pd.DataFrame(np.nan, index=["tr1", "tr2", "tr3"], columns=columns)
    train["feature:el_Na"] = [0.0, 1.0, 2.0]
    train["feature:c_rate"] = [1.0, 3.0, np.nan]
    held_out_a = pd.DataFrame(np.nan, index=["va1"], columns=columns)
    held_out_a["feature:el_Na"] = [3.0]
    held_out_a["feature:c_rate"] = [5.0]
    held_out_b = held_out_a.copy()
    held_out_b["feature:el_Na"] = [10000.0]
    held_out_b["feature:c_rate"] = [-9999.0]

    fitted = FoldPreprocessor.fit(train, columns)
    second_fitted = FoldPreprocessor.fit(train.copy(), columns)
    assert fitted.audit_record(1) == second_fitted.audit_record(1)
    assert fitted.medians["feature:c_rate"] == pytest.approx(2.0)
    assert fitted.medians["feature:el_U"] == pytest.approx(0.0)
    assert "feature:el_U" in fitted.all_missing_columns
    assert fitted.audit_record(1)["scaler_fit_scope"] == "outer_fold_train_only_for_ridge_and_knn"
    assert fitted.transform(train, scale=False)["feature:el_U"].tolist() == [0.0, 0.0, 0.0]
    assert (
        fitted.transform(held_out_a, scale=True).iloc[0]["feature:el_Na"]
        != fitted.transform(
            held_out_b,
            scale=True,
        ).iloc[0]["feature:el_Na"]
    )
    assert fitted.audit_record(1) == second_fitted.audit_record(1)


def test_fit_partition_rejects_calibration_or_test_roles_and_pdf_alias_leakage():
    partition = _synthetic_partition()
    for role in ("calibration", "test"):
        with pytest.raises(ValueError, match="fit rows only"):
            validate_fit_partition(replace(partition, role=role))

    bad_sources = partition.sources.copy()
    bad_sources.loc["row-00-1", "group_id"] = "a-different-source-group"
    with pytest.raises(ValueError, match="one PDF SHA cannot span"):
        validate_fit_partition(replace(partition, sources=bad_sources))


def test_source_group_cv_is_complete_disjoint_and_deterministic():
    partition = _synthetic_partition()
    first = run_fit_cv(partition, property_name="specific_capacity")
    second = run_fit_cv(partition, property_name="specific_capacity")
    assert first["summary"] == second["summary"]
    assert first["fit_fold_metrics"] == second["fit_fold_metrics"]
    assert first["fit_group_metrics"] == second["fit_group_metrics"]
    assert first["fit_oof_predictions"] == second["fit_oof_predictions"]
    assert len(first["preprocessing"]) == 5
    assert {row["imputation_fit_scope"] for row in first["preprocessing"]} == {
        "outer_fold_train_only"
    }
    assert {row["scaler_fit_scope"] for row in first["preprocessing"]} == {
        "outer_fold_train_only_for_ridge_and_knn",
    }
    for _model, rows in first["fit_oof_predictions"].items():
        assert len(rows) == len(partition.features)
        assert {row["source_row_id"] for row in rows} == set(partition.sources["source_row_id"])
        fold_by_group = {}
        for row in rows:
            fold_by_group.setdefault(row["group_id"], row["fold"])
            assert fold_by_group[row["group_id"]] == row["fold"]
        assert len(fold_by_group) == 10
    assert len(first["fit_fold_metrics"]) == 5 * len(CANDIDATE_CONFIG)
    assert len(first["fit_group_metrics"]) == 10 * len(CANDIDATE_CONFIG)


def test_target_values_do_not_change_protocol_membership():
    config = SplitConfig(
        seed=PROTOCOL_SEED,
        fit_fraction=0.6,
        calibration_fraction=0.2,
        test_fraction=0.2,
        min_fit_groups=1,
        min_calibration_groups=1,
        min_test_groups=1,
    )
    registry = [{"paper_id": f"P{i}", "sha256": f"{i + 1:064x}"} for i in range(20)]
    rows = [
        {
            "paper_id": f"P{i}",
            "source_sha256": f"{i + 1:064x}",
            "training_row_position": str(i),
            "source_run_dir": "synthetic",
            "source_prediction_row": str(i),
            "target": str(i),
            "feature:el_Na": "0.2",
        }
        for i in range(20)
    ]
    gold = ["P0"]
    first = prepare_calibration_protocol(rows, registry, gold, config=config)
    changed = [dict(row, target=f"{9999 - index}") for index, row in enumerate(rows)]
    second = prepare_calibration_protocol(changed, registry, gold, config=config)
    assert first["memberships"] == second["memberships"]
    assert first["groups"] == second["groups"]
    assert first["feature_schema"] == second["feature_schema"]


def _cli_partition():
    return _synthetic_partition()


def _fake_cv_result(partition, property_name):
    rows = []
    for source in partition.sources.itertuples():
        rows.append(
            {
                "source_row_id": source.source_row_id,
                "group_id": source.group_id,
                "paper_id": source.paper_id,
                "fold": 1,
                "target": 1.0,
                "prediction": 1.0,
                "absolute_error": 0.0,
            }
        )
    by_model = {candidate["name"]: [dict(row) for row in rows] for candidate in CANDIDATE_CONFIG}
    fold_rows = [
        {
            "model": candidate["name"],
            "fold": 1,
            "rows": len(rows),
            "groups": 10,
            "mae": 0.0,
            "rmse": 0.0,
            "r2": 1.0,
        }
        for candidate in CANDIDATE_CONFIG
    ]
    group_rows = [
        {
            "model": candidate["name"],
            "group_id": f"fit-group-{i}",
            "fold": 1,
            "rows": 1,
            "mae": 0.0,
            "rmse": 0.0,
            "r2": None,
        }
        for candidate in CANDIDATE_CONFIG
        for i in range(10)
    ]
    return {
        "property": property_name,
        "seed": PROTOCOL_SEED,
        "folds": 5,
        "rows": len(rows),
        "groups": 10,
        "summary": {
            candidate["name"]: {"rows": len(rows), "groups": 10, "mae": 0.0, "rmse": 0.0, "r2": 1.0}
            for candidate in CANDIDATE_CONFIG
        },
        "fit_oof_predictions": by_model,
        "fit_fold_metrics": fold_rows,
        "fit_group_metrics": group_rows,
        "preprocessing": [
            {
                "fold": fold,
                "imputation_fit_scope": "outer_fold_train_only",
                "scaler_fit_scope": "outer_fold_train_only_for_ridge_and_knn",
                "imputation_medians_sha256": f"{fold:064x}",
            }
            for fold in range(1, 6)
        ],
    }


@pytest.fixture
def synthetic_cli(tmp_path, monkeypatch):
    protocol_dir = tmp_path / "specific_capacity_protocol_v2"
    protocol_dir.mkdir()
    input_paths = {
        "modelling_table": tmp_path / "modelling_table.csv",
        "registry": tmp_path / "registry.jsonl",
        "gold_csv": tmp_path / "gold.csv",
    }
    input_contents = {
        "modelling_table": b"synthetic table has fit calibration test target values",
        "registry": b"synthetic registry includes PDF aliases",
        "gold_csv": b"gold papers are excluded",
    }
    input_records = {}
    for name, path in input_paths.items():
        data = input_contents[name]
        path.write_bytes(data)
        input_records[name] = {"path": str(path), "sha256": hashlib.sha256(data).hexdigest()}
    fake_table_sha = input_records["modelling_table"]["sha256"]

    fit_partition = _cli_partition()
    fit_memberships = [
        {"source_row_id": row.source_row_id, "group_id": row.group_id, "split": "fit"}
        for row in fit_partition.sources.itertuples()
    ]
    all_memberships = fit_memberships + [
        {
            "source_row_id": "calibration-sensitive-id",
            "group_id": "calibration-group",
            "split": "calibration",
        },
        {"source_row_id": "test-sensitive-id", "group_id": "test-group", "split": "test"},
        {"source_row_id": "gold-sensitive-id", "group_id": "gold-group", "split": "excluded"},
    ]
    artifact_bytes = {
        "membership.jsonl": runner._jsonl_bytes(all_memberships),
        "groups.jsonl": b'{"synthetic_groups": true}\n',
        "feature_schema.json": b'{"synthetic_schema": true}\n',
        "protocol.json": b'{"synthetic_protocol": true}\n',
    }
    manifest_data = {
        "config": {"seed": PROTOCOL_SEED},
        "inputs": input_records,
        "artifacts": {
            name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in artifact_bytes.items()
        },
    }
    for name, data in artifact_bytes.items():
        (protocol_dir / name).write_bytes(data)
    manifest_bytes = runner._json_bytes(manifest_data)
    (protocol_dir / "split_manifest.json").write_bytes(manifest_bytes)
    fake_pin = hashlib.sha256(manifest_bytes).hexdigest()
    monkeypatch.setattr(runner, "PINNED_PROTOCOL_MANIFEST_SHA256", {"specific_capacity": fake_pin})
    monkeypatch.setattr(runner, "PINNED_TABLE_SHA256", {"specific_capacity": fake_table_sha})
    verified = SimpleNamespace(
        directory=protocol_dir,
        manifest_sha256=fake_pin,
        manifest=manifest_data,
        memberships=all_memberships,
        rows=[],
    )
    monkeypatch.setattr(runner, "_load_verified", lambda *args: verified)
    roles = []

    def only_fit_rows(rows, memberships, columns, role):
        roles.append(role)
        assert role == "fit"
        assert tuple(columns) == FIXED_FEATURE_COLUMNS
        return fit_partition

    monkeypatch.setattr(runner, "partition_from_rows", only_fit_rows)
    monkeypatch.setattr(runner, "run_fit_cv", _fake_cv_result)
    out = tmp_path / "candidate"
    return {
        "out": out,
        "partition": fit_partition,
        "roles": roles,
        "verified": verified,
        "table_sha": fake_table_sha,
        "args": [
            "--property",
            "specific_capacity",
            "--protocol-dir",
            str(protocol_dir),
            "--manifest-sha256",
            fake_pin,
            "--out-dir",
            str(out),
        ],
    }


def test_cli_only_constructs_and_exports_fit_rows_and_refuses_existing_output(synthetic_cli):
    out = synthetic_cli["out"]
    assert runner.main(synthetic_cli["args"]) == 0
    assert synthetic_cli["roles"] == ["fit"]
    assert {path.name for path in out.iterdir()} == {
        "PREDECLARED_CONFIG.json",
        "fit_oof_predictions.jsonl",
        "fit_fold_metrics.jsonl",
        "fit_group_metrics.jsonl",
        "fit_preprocessing_audit.json",
        "candidate_report.json",
        "experiment_manifest.json",
    }
    report = json.loads((out / "candidate_report.json").read_text())
    manifest = json.loads((out / "experiment_manifest.json").read_text())
    assert report["training_performed"]
    assert not report["test_data_accessed_for_metrics"]
    assert not report["test_partition_constructed"]
    assert not report["calibration_used"]
    assert not report["gold_data_accessed_for_metrics"]
    assert report["roles_used"] == ["fit"]
    assert set(report["roles_excluded"]) == {
        "calibration",
        "test",
        "excluded_gold_and_pdf_aliases",
    }
    assert not report["new_blind_test"] and not report["quality_certified"]
    assert manifest["input_sha256"]["modelling_table"] == synthetic_cli["table_sha"]
    expected_snapshot = runner._current_protocol_snapshot(synthetic_cli["verified"])
    assert manifest["protocol_files_snapshot"] == expected_snapshot
    assert report["protocol_files_snapshot"] == expected_snapshot
    assert manifest["protocol_files_unchanged"] and report["protocol_files_unchanged"]
    preprocessing_path = out / "fit_preprocessing_audit.json"
    expected_preprocessing = _fake_cv_result(
        synthetic_cli["partition"],
        "specific_capacity",
    )["preprocessing"]
    assert json.loads(preprocessing_path.read_text()) == expected_preprocessing
    assert manifest["artifacts"]["fit_preprocessing_audit.json"] == {
        "bytes": preprocessing_path.stat().st_size,
        "sha256": hashlib.sha256(preprocessing_path.read_bytes()).hexdigest(),
    }
    artifact_text = "\n".join(path.read_text() for path in out.iterdir())
    for forbidden in (
        "calibration-sensitive-id",
        "test-sensitive-id",
        "gold-sensitive-id",
        "calibration-group",
        "test-group",
        "gold-group",
    ):
        assert forbidden not in artifact_text
    predictions = [
        json.loads(line) for line in (out / "fit_oof_predictions.jsonl").read_text().splitlines()
    ]
    assert {row["source_row_id"] for row in predictions} == set(
        synthetic_cli["partition"].sources["source_row_id"]
    )
    assert runner.main(synthetic_cli["args"]) == 1


@pytest.mark.parametrize(
    "protocol_file",
    [
        "split_manifest.json",
        "membership.jsonl",
        "groups.jsonl",
        "feature_schema.json",
        "protocol.json",
    ],
)
@pytest.mark.parametrize("when", ["before_fit", "during_fit"])
def test_cli_aborts_if_any_protocol_file_changes(synthetic_cli, monkeypatch, protocol_file, when):
    target = synthetic_cli["verified"].directory / protocol_file
    original_bytes = target.read_bytes()
    # Keep the byte count unchanged so SHA verification, rather than only size, catches it.
    changed_bytes = bytes([original_bytes[0] ^ 1]) + original_bytes[1:]
    calls = []

    def mutate_during_synthetic_cv(partition, property_name):
        calls.append("synthetic_cv")
        if when == "during_fit":
            target.write_bytes(changed_bytes)
        return _fake_cv_result(partition, property_name)

    monkeypatch.setattr(runner, "run_fit_cv", mutate_during_synthetic_cv)
    if when == "before_fit":
        target.write_bytes(changed_bytes)
    assert runner.main(synthetic_cli["args"]) == 1
    assert calls == ([] if when == "before_fit" else ["synthetic_cv"])
    assert not synthetic_cli["out"].exists()
    assert not list(synthetic_cli["out"].parent.glob(f".{synthetic_cli['out'].name}.staging-*"))


def test_cli_rejects_an_unpinned_protocol_before_loading_or_fitting(tmp_path, monkeypatch):
    from scripts import run_ml_calibration

    called = []
    monkeypatch.setattr(
        run_ml_calibration, "load_verified_protocol", lambda *args: called.append(args)
    )
    out = tmp_path / "candidate"
    assert (
        runner.main(
            [
                "--property",
                "specific_capacity",
                "--protocol-dir",
                str(tmp_path),
                "--manifest-sha256",
                "0" * 64,
                "--out-dir",
                str(out),
            ]
        )
        == 1
    )
    assert not called
    assert not out.exists()
