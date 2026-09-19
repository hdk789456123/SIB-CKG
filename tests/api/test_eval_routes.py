from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.api.deps import get_eval_service


class DummyEvalService:
    def __init__(self) -> None:
        self.start_calls: list[dict[str, Any]] = []
        self.background_calls: list[dict[str, Any]] = []
        self.status_payload: dict[str, str] = {"status": "done", "error": ""}
        self.report_payload: dict[str, Any] = {
            "faithfulness": 0.81,
            "answer_relevancy": 0.8,
            "context_precision": 0.79,
            "context_recall": 0.82,
            "total_questions": 3,
            "llm_used": False,
            "mode": "hybrid",
            "elapsed_total_s": 1.2,
            "rows": [{"question": "q1", "answer": "a1"}],
        }

    def start(self, *, mode: str | None, use_llm: bool | None) -> dict[str, object]:
        self.start_calls.append({"mode": mode, "use_llm": use_llm})
        return {
            "ok": True,
            "message": "RAGAS 评测已在后台启动",
            "status_url": "/eval/ragas/status",
            "report_url": "/eval/ragas/report",
        }

    def run_blocking_for_test(self, *, mode: str | None, use_llm: bool | None) -> None:
        self.background_calls.append({"mode": mode, "use_llm": use_llm})

    def status(self) -> dict[str, str]:
        return self.status_payload

    def report(self) -> dict[str, Any]:
        return self.report_payload


class BusyEvalService(DummyEvalService):
    def start(self, *, mode: str | None, use_llm: bool | None) -> dict[str, object]:
        raise RuntimeError("评测正在运行中，请稍后查询 /eval/ragas/status")


class MissingReportEvalService(DummyEvalService):
    def report(self) -> dict[str, Any]:
        raise KeyError("暂无评测报告，请先 POST /eval/ragas 触发评测")


def test_start_eval_route_returns_legacy_contract_and_runs_background_job() -> None:
    service = DummyEvalService()
    app = create_app()
    app.dependency_overrides[get_eval_service] = lambda: service
    client = TestClient(app)

    response = client.post("/eval/ragas", json={"mode": "hybrid", "use_llm": False})

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "message": "RAGAS 评测已在后台启动",
        "status_url": "/eval/ragas/status",
        "report_url": "/eval/ragas/report",
    }
    assert service.start_calls == [{"mode": "hybrid", "use_llm": False}]
    assert service.background_calls == [{"mode": "hybrid", "use_llm": False}]


def test_start_eval_route_maps_running_error_to_409() -> None:
    app = create_app()
    app.dependency_overrides[get_eval_service] = lambda: BusyEvalService()
    client = TestClient(app)

    response = client.post("/eval/ragas", json={"mode": "hybrid", "use_llm": False})

    assert response.status_code == 409
    assert response.json() == {"detail": "评测正在运行中，请稍后查询 /eval/ragas/status"}


def test_eval_status_route_returns_runtime_snapshot() -> None:
    service = DummyEvalService()
    service.status_payload = {"status": "running", "error": ""}
    app = create_app()
    app.dependency_overrides[get_eval_service] = lambda: service
    client = TestClient(app)

    response = client.get("/eval/ragas/status")

    assert response.status_code == 200
    assert response.json() == {"status": "running", "error": ""}


def test_eval_report_route_returns_report_payload() -> None:
    service = DummyEvalService()
    app = create_app()
    app.dependency_overrides[get_eval_service] = lambda: service
    client = TestClient(app)

    response = client.get("/eval/ragas/report")

    assert response.status_code == 200
    assert response.json() == {
        "faithfulness": 0.81,
        "answer_relevancy": 0.8,
        "context_precision": 0.79,
        "context_recall": 0.82,
        "total_questions": 3,
        "llm_used": False,
        "mode": "hybrid",
        "elapsed_total_s": 1.2,
        "rows": [{"question": "q1", "answer": "a1"}],
    }


def test_eval_report_route_maps_missing_report_to_404() -> None:
    app = create_app()
    app.dependency_overrides[get_eval_service] = lambda: MissingReportEvalService()
    client = TestClient(app)

    response = client.get("/eval/ragas/report")

    assert response.status_code == 404
    assert response.json() == {"detail": "暂无评测报告，请先 POST /eval/ragas 触发评测"}


def test_eval_report_route_preserves_row_order_from_service_payload() -> None:
    service = DummyEvalService()
    service.report_payload["rows"] = [
        {"question": "a", "answer": "1"},
        {"question": "b", "answer": "2"},
    ]
    app = create_app()
    app.dependency_overrides[get_eval_service] = lambda: service
    client = TestClient(app)

    response = client.get("/eval/ragas/report")

    assert response.status_code == 200
    assert response.json()["rows"] == [{"question": "a", "answer": "1"}, {"question": "b", "answer": "2"}]
