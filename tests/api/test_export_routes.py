from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.api.deps import get_export_service


class DummyExportService:
    def export_csv(self):
        yield "paper_id\n"
        yield "p1\n"

    def export_jsonl(self):
        yield b'{"paper_id": "p1"}\n'


class MissingJsonlExportService(DummyExportService):
    def export_jsonl(self):
        raise FileNotFoundError("extraction_preview.jsonl 不存在，请先运行 build_index。")


class EmptyRecordsExportService(DummyExportService):
    def export_csv(self):
        raise ValueError("抽取记录为空。")


def test_export_routes_match_frontend_contract() -> None:
    app = create_app()
    app.dependency_overrides[get_export_service] = lambda: DummyExportService()
    client = TestClient(app)

    csv_resp = client.get("/export/csv")
    jsonl_resp = client.get("/export/jsonl")

    assert csv_resp.status_code == 200
    assert csv_resp.text == "paper_id\np1\n"
    assert csv_resp.headers["content-disposition"] == "attachment; filename=extraction_records.csv"
    assert jsonl_resp.status_code == 200
    assert jsonl_resp.content == b'{"paper_id": "p1"}\n'
    assert jsonl_resp.headers["content-disposition"] == "attachment; filename=extraction_records.jsonl"


def test_export_jsonl_route_maps_file_not_found_to_404() -> None:
    app = create_app()
    app.dependency_overrides[get_export_service] = lambda: MissingJsonlExportService()
    client = TestClient(app)

    response = client.get("/export/jsonl")

    assert response.status_code == 404
    assert response.json() == {"detail": "extraction_preview.jsonl 不存在，请先运行 build_index。"}


def test_export_csv_route_maps_value_error_to_404() -> None:
    app = create_app()
    app.dependency_overrides[get_export_service] = lambda: EmptyRecordsExportService()
    client = TestClient(app)

    response = client.get("/export/csv")

    assert response.status_code == 404
    assert response.json() == {"detail": "抽取记录为空。"}
