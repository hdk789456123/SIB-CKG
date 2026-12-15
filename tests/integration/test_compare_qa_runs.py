from __future__ import annotations

import json
from dataclasses import asdict

import pytest

from backend.infrastructure.eval.qa_eval import BenchmarkItem
from backend.infrastructure.eval.qa_runner import SystemAnswer, run_benchmark, save_results


def fixture(tmp_path):
    from scripts import compare_qa_runs as cli
    items = [BenchmarkItem(id="one", category="numeric", question="Capacity?", expected_value=130, expected_unit="mAh/g"),
             BenchmarkItem(id="two", category="unanswerable", question="Unknown?", answerable=False)]
    benchmark = tmp_path / "benchmark.jsonl"
    benchmark.write_text("".join(row.model_dump_json() + "\n" for row in items))
    class Answerer:
        def __init__(self, name, answer):
            self.name, self.response = name, answer
        def answer(self, question):
            return SystemAnswer(self.response)
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    save_results(run_benchmark(items, Answerer("A", "130 mAh/g")), a)
    save_results(run_benchmark(items, Answerer("B", "No sufficient evidence.")), b)
    return cli, benchmark, a, b


def test_offline_compare_binds_all_sources_and_writes_per_item_difference(tmp_path):
    cli, benchmark, a, b = fixture(tmp_path)
    out = tmp_path / "comparison"
    report = cli.compare_files(benchmark, a, b, out)
    assert report["paired_n"] == 2 and report["quality_certified"] is False
    assert report["comparison"]["only_a"] == report["comparison"]["only_b"] == 1
    assert report["comparison"]["p_value"] == 1
    assert report["input_sha256"].keys() == {"benchmark", "results_a", "results_b"}
    assert (out / "paired_results.csv").is_file()
    assert (out / "summary_a.json").is_file() and (out / "summary_b.json").is_file()
    assert (out / "REPORT.md").is_file()


def test_missing_item_or_changed_reference_cannot_create_report(tmp_path):
    cli, benchmark, a, b = fixture(tmp_path)
    b.write_text(b.read_text().splitlines()[0] + "\n")
    with pytest.raises(ValueError):
        cli.compare_files(benchmark, a, b, tmp_path / "out")
    assert not (tmp_path / "out").exists()
    rows = benchmark.read_text().splitlines()
    data = json.loads(rows[0])
    data["expected_value"] = 9
    benchmark.write_text(json.dumps(data) + "\n" + rows[1] + "\n")
    with pytest.raises(ValueError):
        cli.compare_files(benchmark, a, a, tmp_path / "out2")
    assert not (tmp_path / "out2").exists()


def test_output_is_exclusive_and_never_overwrites_historical_files(tmp_path):
    cli, benchmark, a, b = fixture(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    marker = out / "marker"
    marker.write_text("keep")
    with pytest.raises(FileExistsError):
        cli.compare_files(benchmark, a, b, out)
    assert marker.read_text() == "keep"
    from backend.infrastructure.eval.qa_runner import load_results
    with pytest.raises(FileExistsError):
        save_results(load_results(a), a)


def test_answer_or_boolean_tampering_is_rejected_on_read(tmp_path):
    from backend.infrastructure.eval.qa_runner import load_results
    cli, benchmark, a, b = fixture(tmp_path)
    for field, value in (("answer", "wrong"), ("correct", "false"), ("latency_s", -1)):
        changed = tmp_path / (field + ".jsonl")
        rows = [json.loads(s) for s in a.read_text().splitlines()]
        rows[0][field] = value
        changed.write_text("".join(json.dumps(r) + "\n" for r in rows))
        with pytest.raises(ValueError):
            load_results(changed)
    with pytest.raises(ValueError):
        cli.compare_files(benchmark, changed, b, tmp_path / "out")


def test_legacy_results_are_kept_but_not_presented_as_new_comparison(tmp_path):
    from backend.infrastructure.eval.qa_runner import load_results
    old = tmp_path / "old.jsonl"
    payload = {"item_id":"one", "category":"numeric", "correct":True, "refused":False,
               "answerable":True,"latency_s":0.1,"answer":"130","scores":{}}
    old.write_text(json.dumps(payload) + "\n")
    before = old.read_bytes()
    with pytest.raises(ValueError, match="legacy"):
        load_results(old)
    assert old.read_bytes() == before


def test_score_replay_rejects_forged_but_rehashed_scores(tmp_path):
    from backend.infrastructure.eval import qa_runner
    cli, benchmark, a, b = fixture(tmp_path)
    values = qa_runner.load_results(a)
    values[0].correct = False
    values[0].result_sha256 = qa_runner._result_hash(values[0])
    a.unlink()
    a.write_text("".join(json.dumps(asdict(row)) + "\n" for row in values))
    with pytest.raises(ValueError, match="score"):
        cli.compare_files(benchmark, a, b, tmp_path / "out")
