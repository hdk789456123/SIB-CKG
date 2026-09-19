from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from backend.infrastructure.eval.gateway import RagasEvalGateway


def test_gateway_runs_native_eval_runner_and_returns_old_api_payload(monkeypatch, tmp_path: Path) -> None:
    calls: dict[str, object] = {}
    workflow = object()
    runtime = SimpleNamespace(project_root=tmp_path, retrieval_mode="hybrid")
    gateway = RagasEvalGateway(
        settings=SimpleNamespace(project_root=tmp_path),
        runtime=runtime,
        workflow=workflow,
    )

    fake_records = [{"question": "q1", "ground_truth": "a1"}]
    fake_summary = SimpleNamespace(
        faithfulness=0.9,
        answer_relevancy=0.8,
        context_precision=0.7,
        context_recall=0.6,
        total_questions=1,
        llm_used=False,
        mode="hybrid",
        elapsed_total_s=1.2,
        rows=[{"question": "q1", "answer": "a1"}],
    )

    def fake_load_benchmark_records(path: Path):
        calls["benchmark_path"] = path
        return fake_records

    def fake_run_ragas_benchmark(*, records, workflow, runtime, mode, use_llm):
        calls["runner_args"] = {
            "records": records,
            "workflow": workflow,
            "runtime": runtime,
            "mode": mode,
            "use_llm": use_llm,
        }
        return fake_summary

    def fake_serialize_ragas_summary(summary):
        calls["serialized_summary"] = summary
        return {
            "faithfulness": summary.faithfulness,
            "mode": summary.mode,
            "llm_used": summary.llm_used,
        }

    monkeypatch.setattr("backend.infrastructure.eval.gateway.load_benchmark_records", fake_load_benchmark_records)
    monkeypatch.setattr("backend.infrastructure.eval.gateway.run_ragas_benchmark", fake_run_ragas_benchmark)
    monkeypatch.setattr(
        "backend.infrastructure.eval.gateway.serialize_ragas_summary",
        fake_serialize_ragas_summary,
    )

    payload = gateway.run(mode="hybrid", use_llm=False)

    assert payload == {"faithfulness": 0.9, "mode": "hybrid", "llm_used": False}
    assert calls == {
        "benchmark_path": tmp_path / "data/benchmark/qa_benchmark.jsonl",
        "runner_args": {
            "records": fake_records,
            "workflow": workflow,
            "runtime": runtime,
            "mode": "hybrid",
            "use_llm": False,
        },
        "serialized_summary": fake_summary,
    }
