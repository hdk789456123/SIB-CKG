from __future__ import annotations

import io

from fastapi.testclient import TestClient
from PIL import Image

from backend.api.app import create_app
from backend.api.deps import (
    get_eval_service,
    get_export_service,
    get_graph_service,
    get_image_search_service,
    get_memory_service,
)
from backend.domain.memory import MemorySessionStatus


def _tiny_png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (1, 1), color=(255, 255, 255)).save(buffer, format="PNG")
    return buffer.getvalue()


class DummyMemoryService:
    def list_memories(self, *, user_id: str, limit: int):
        return {"user_id": user_id, "total": 0, "memories": []}

    def save_memory(self, **kwargs):
        return {"ok": True, "message": "记忆已保存"}

    def delete_memory(self, *, memory_id: int, user_id: str):
        return {"ok": True, "deleted_id": memory_id}

    def clear_memories(self, *, user_id: str):
        return {"ok": True, "deleted_count": 0}

    def session_status(self):
        return MemorySessionStatus(enabled=True, checkpointer=True, message="Checkpointer 就绪")


class DummyGraphService:
    def get_graph_data(self, *, refresh: bool = False):
        return {
            "nodes": [
                {"id": "b", "label": "B", "type": "material", "color": "#111", "degree": 1},
                {"id": "a", "label": "A", "type": "material", "color": "#222", "degree": 2},
            ],
            "links": [
                {"source": "b", "target": "a", "relation": "linked"},
                {"source": "a", "target": "b", "relation": "reverse"},
            ],
        }

    def export_graphml(self) -> str:
        return "<graphml />"


class DummyExportService:
    def export_csv(self):
        yield "paper_id\n"
        yield "p1\n"

    def export_jsonl(self):
        yield b'{"paper_id":"p1"}\n'


class DummyEvalService:
    def start(self, *, mode: str | None, use_llm: bool | None):
        return {
            "ok": True,
            "message": "RAGAS 评测已在后台启动",
            "status_url": "/eval/ragas/status",
            "report_url": "/eval/ragas/report",
        }

    def run_blocking_for_test(self, *, mode: str | None, use_llm: bool | None) -> None:
        return None

    def status(self):
        return {"status": "done", "error": ""}

    def report(self):
        return {
            "faithfulness": 0.8,
            "answer_relevancy": 0.7,
            "context_precision": 0.6,
            "context_recall": 0.5,
            "total_questions": 2,
            "llm_used": False,
            "mode": "hybrid",
            "elapsed_total_s": 1.2,
            "rows": [
                {"question": "b", "answer": "2"},
                {"question": "a", "answer": "1"},
            ],
        }


class DummyImageSearchService:
    def search(self, *, file_bytes: bytes, filename: str, top_k: int):
        return [
            {
                "image_path": "figures/a.png",
                "caption": "Figure caption",
                "source_name": "paper-a",
                "section_label": "Results",
                "figure_id": "Fig. 2a",
                "figure_group_id": "fig-2",
                "figure_group_caption": "Electrochemistry",
                "image_label": "panel-a",
                "ocr_text": "1C 100 cycles",
                "vlm_description": "Voltage profile",
                "figure_type": "plot",
                "vlm_key_values": [{"name": "capacity", "value": "145", "unit": "mAh/g"}],
                "retrieval_score": 0.91,
            }
        ]


def test_advanced_capability_routes_remain_coherent_in_one_app() -> None:
    app = create_app()
    app.dependency_overrides[get_memory_service] = lambda: DummyMemoryService()
    app.dependency_overrides[get_graph_service] = lambda: DummyGraphService()
    app.dependency_overrides[get_export_service] = lambda: DummyExportService()
    app.dependency_overrides[get_eval_service] = lambda: DummyEvalService()
    app.dependency_overrides[get_image_search_service] = lambda: DummyImageSearchService()
    client = TestClient(app)

    assert client.get("/memory/session/status").json() == {
        "enabled": True,
        "checkpointer": True,
        "message": "Checkpointer 就绪",
    }
    assert client.get("/graph/data").status_code == 200
    assert client.get("/export/csv").text == "paper_id\np1\n"
    assert client.get("/eval/ragas/report").status_code == 200
    assert client.post(
        "/image/search",
        params={"top_k": 1},
        files={"file": ("query.png", _tiny_png(), "image/png")},
    ).status_code == 200
