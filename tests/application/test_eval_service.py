from __future__ import annotations

import pytest

from backend.application.eval.service import EvalService
from backend.domain.evaluation import EvalReport
from backend.infrastructure.eval.runtime import EvalRuntimeState


class FakeGateway:
    def __init__(self) -> None:
        self.calls: list[tuple[str | None, bool | None]] = []

    def run(self, *, mode: str | None, use_llm: bool | None) -> dict[str, object]:
        self.calls.append((mode, use_llm))
        return {
            "faithfulness": 0.81,
            "answer_relevancy": 0.8,
            "context_precision": 0.79,
            "context_recall": 0.82,
            "total_questions": 3,
            "llm_used": bool(use_llm),
            "mode": mode or "hybrid",
            "elapsed_total_s": 1.2,
            "rows": [],
        }


class ExplodingGateway:
    def run(self, *, mode: str | None, use_llm: bool | None) -> dict[str, object]:
        raise RuntimeError("gateway exploded")


def test_eval_service_starts_background_job_and_updates_runtime() -> None:
    runtime = EvalRuntimeState()
    gateway = FakeGateway()
    service = EvalService(runtime=runtime, gateway=gateway)

    payload = service.start(mode="hybrid", use_llm=False)

    assert payload == {
        "ok": True,
        "message": "RAGAS 评测已在后台启动",
        "status_url": "/eval/ragas/status",
        "report_url": "/eval/ragas/report",
    }

    service.run_blocking_for_test(mode="hybrid", use_llm=False)

    assert service.status() == {"status": "done", "error": ""}
    report = service.report()
    assert isinstance(report, EvalReport)
    assert report.faithfulness == 0.81
    assert gateway.calls == [("hybrid", False)]


def test_eval_service_rejects_second_start_while_running() -> None:
    runtime = EvalRuntimeState()
    service = EvalService(runtime=runtime, gateway=FakeGateway())

    service.start(mode=None, use_llm=None)

    with pytest.raises(RuntimeError, match="评测正在运行中，请稍后查询 /eval/ragas/status"):
        service.start(mode=None, use_llm=None)


def test_eval_service_report_raises_when_missing() -> None:
    service = EvalService(runtime=EvalRuntimeState(), gateway=FakeGateway())

    with pytest.raises(KeyError, match="暂无评测报告，请先 POST /eval/ragas 触发评测"):
        service.report()


def test_eval_service_records_gateway_failures() -> None:
    runtime = EvalRuntimeState()
    service = EvalService(runtime=runtime, gateway=ExplodingGateway())

    service.start(mode="dense", use_llm=True)
    service.run_blocking_for_test(mode="dense", use_llm=True)

    assert service.status() == {"status": "error", "error": "评测任务失败，请查看服务端日志"}


def test_eval_service_hides_previous_report_while_rerun_is_running() -> None:
    runtime = EvalRuntimeState()
    service = EvalService(runtime=runtime, gateway=FakeGateway())

    service.start(mode="hybrid", use_llm=False)
    service.run_blocking_for_test(mode="hybrid", use_llm=False)
    report = service.report()
    assert isinstance(report, EvalReport)
    assert report.faithfulness == 0.81

    payload = service.start(mode="dense", use_llm=True)

    assert payload["ok"] is True
    assert service.status() == {"status": "running", "error": ""}
    with pytest.raises(KeyError, match="暂无评测报告，请先 POST /eval/ragas 触发评测"):
        service.report()


def test_eval_service_clears_previous_report_when_rerun_fails() -> None:
    runtime = EvalRuntimeState()
    service = EvalService(runtime=runtime, gateway=FakeGateway())

    service.start(mode="hybrid", use_llm=False)
    service.run_blocking_for_test(mode="hybrid", use_llm=False)
    report = service.report()
    assert isinstance(report, EvalReport)
    assert report.faithfulness == 0.81

    failing_service = EvalService(runtime=runtime, gateway=ExplodingGateway())
    failing_service.start(mode="dense", use_llm=True)
    failing_service.run_blocking_for_test(mode="dense", use_llm=True)

    assert failing_service.status() == {"status": "error", "error": "评测任务失败，请查看服务端日志"}
    with pytest.raises(KeyError, match="暂无评测报告，请先 POST /eval/ragas 触发评测"):
        failing_service.report()
