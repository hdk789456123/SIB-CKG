from __future__ import annotations

import csv
import hashlib
import io
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/fixtures/r2b_offline"


def _run(contract: Path, output: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts/eval_figures.py"), "--contract", str(contract), "--out-dir", str(output)],
        text=True, capture_output=True, check=False, timeout=20,
        cwd=contract.parent,
    )


def test_offline_cli_emits_fixture_report_and_refuses_existing_output(tmp_path: Path) -> None:
    fixture = tmp_path / "fixture"
    shutil.copytree(FIXTURE, fixture)
    before = {path.name: path.read_bytes() for path in fixture.iterdir()}
    output = tmp_path / "result"
    result = _run(fixture / "contract.json", output)
    assert result.returncode == 0, result.stderr
    report = json.loads((output / "report.json").read_text())
    assert report["scope"] == "synthetic_fixture" and report["quality_certified"] is False
    assert report["model_calls"] == 0 and report["training_performed"] is False
    assert report["classification"]["n_gold"] == 3
    assert report["retrieval"]["clip"]["macro_recall_at_5"] == 0.25
    original_report = (output / "report.json").read_bytes()
    again = _run(fixture / "contract.json", output)
    assert again.returncode == 1 and "output already exists" in again.stderr
    assert original_report == (output / "report.json").read_bytes()
    assert before == {path.name: path.read_bytes() for path in fixture.iterdir()}


def test_cli_rejects_last_invalid_input_without_success_report(tmp_path: Path) -> None:
    fixture = tmp_path / "fixture"
    shutil.copytree(FIXTURE, fixture)
    bad = fixture / "vlm_rankings.json"
    bad.write_text('{"schema_version":"r2b-offline-v1","schema_version":"r2b-offline-v1"}')
    contract_path = fixture / "contract.json"
    contract = json.loads(contract_path.read_text())
    contract["inputs"]["vlm_rankings"]["sha256"] = hashlib.sha256(bad.read_bytes()).hexdigest()
    contract_path.write_text(json.dumps(contract))
    output = tmp_path / "result"
    result = _run(contract_path, output)
    assert result.returncode == 1 and "duplicate ID" in result.stderr
    assert not output.exists() and not list(tmp_path.glob(".result.staging-*"))


def test_cli_missing_input_fails_without_output(tmp_path: Path) -> None:
    result = _run(tmp_path / "missing.json", tmp_path / "result")
    assert result.returncode == 1 and "R2b evaluation rejected" in result.stderr
    assert not (tmp_path / "result").exists()


@pytest.mark.parametrize("raw", ["[" * 1100 + "0" + "]" * 1100, '{"oversized":' + "1" * 5000 + "}"], ids=["excessive-nesting", "oversized-integer"])
def test_cli_malformed_contract_is_rejected_without_traceback(tmp_path: Path, raw: str) -> None:
    contract = tmp_path / "malformed.json"
    contract.write_text(raw)
    result = _run(contract, tmp_path / "result")
    assert result.returncode == 1 and "R2b evaluation rejected" in result.stderr
    assert "Traceback" not in result.stderr and not (tmp_path / "result").exists()


@pytest.mark.parametrize("score", [False, True], ids=["help", "score"])
def test_stdlib_only_cli_help_and_scoring(tmp_path: Path, score: bool) -> None:
    command = [sys.executable, "-S", str(ROOT / "scripts/eval_figures.py")]
    output = tmp_path / "stdlib-result"
    command += (["--contract", str(FIXTURE / "contract.json"), "--out-dir", str(output)]
                if score else ["--help"])
    completed = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True, check=False, timeout=20)
    assert completed.returncode == 0, completed.stderr
    if score:
        report = json.loads((output / "report.json").read_text())
        assert report["scope"] == "synthetic_fixture"
        assert report["classification"]["accuracy"] == pytest.approx(1 / 3)
        assert report["retrieval"]["clip"]["macro_recall_at_5"] == 0.25
    else:
        assert "--contract" in completed.stdout


def test_normal_module_import_does_not_load_model_or_workflow_dependencies() -> None:
    code = (
        "import sys; import backend.infrastructure.eval.figures; "
        "forbidden = ('pydantic', 'torch', 'langchain', 'langgraph', 'backend.config', "
        "'backend.workflows', 'backend.infrastructure.retrieval', "
        "'backend.infrastructure.eval.gateway', 'backend.infrastructure.eval.runtime'); "
        "assert not [name for name in sys.modules "
        "if any(name == prefix or name.startswith(prefix + '.') for prefix in forbidden)]"
    )
    result = subprocess.run([sys.executable, "-S", "-c", code], cwd=ROOT,
                            capture_output=True, text=True, check=False, timeout=20)
    assert result.returncode == 0, result.stderr


def test_existing_evaluation_package_exports_keep_their_identity() -> None:
    import backend.infrastructure.eval as evaluation
    from backend.infrastructure.eval.gateway import RagasEvalGateway
    from backend.infrastructure.eval.runtime import EvalRuntimeState

    assert evaluation.RagasEvalGateway is RagasEvalGateway
    assert evaluation.EvalRuntimeState is EvalRuntimeState
    assert set(evaluation.__all__) == {"RagasEvalGateway", "EvalRuntimeState"}
    assert set(evaluation.__all__) <= set(dir(evaluation))


@pytest.mark.parametrize("dimension", ["width", "height"])
@pytest.mark.parametrize("positive", [False, True], ids=["all-zero", "positive"])
def test_long_dimension_strings_do_not_escape_as_value_error(
    tmp_path: Path, dimension: str, positive: bool,
) -> None:
    fixture = tmp_path / "fixture"
    shutil.copytree(FIXTURE, fixture)
    gold = fixture / "gold.csv"
    reader = csv.DictReader(io.StringIO(gold.read_text()))
    records = list(reader)
    fields = list(reader.fieldnames)
    if dimension not in fields:
        fields.append(dimension)
    records[0][dimension] = ("1" if positive else "0") * 5000
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    writer.writerows(records)
    gold.write_text(stream.getvalue())
    gold_sha = hashlib.sha256(gold.read_bytes()).hexdigest()
    predictions = fixture / "predictions.json"
    predicted = json.loads(predictions.read_text())
    predicted["gold_sha256"] = gold_sha
    predictions.write_text(json.dumps(predicted))
    contract = fixture / "contract.json"
    payload = json.loads(contract.read_text())
    payload["inputs"]["gold"]["sha256"] = gold_sha
    payload["inputs"]["predictions"]["sha256"] = hashlib.sha256(predictions.read_bytes()).hexdigest()
    contract.write_text(json.dumps(payload))
    output = tmp_path / "result"
    result = _run(contract, output)
    assert "Traceback" not in result.stderr
    if positive:
        assert result.returncode == 0, result.stderr
        assert json.loads((output / "report.json").read_text())["classification"]["accuracy"] == pytest.approx(1 / 3)
    else:
        assert result.returncode == 1 and "R2b evaluation rejected" in result.stderr
        assert not output.exists()
