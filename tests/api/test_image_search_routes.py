from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.api.app import create_app
from backend.api.deps import get_image_search_service
from backend.config.settings import AppSettings
from backend.infrastructure.image_search import NativeImageSearchGateway


def _tiny_png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (1, 1), color=(255, 255, 255)).save(buffer, format="PNG")
    return buffer.getvalue()


VALID_PNG_BYTES = _tiny_png()


class DummyImageSearchService:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def search(self, *, file_bytes: bytes, filename: str, top_k: int):
        self.calls.append(
            {
                "file_bytes": file_bytes,
                "filename": filename,
                "top_k": top_k,
            }
        )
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


class DisabledImageSearchService(DummyImageSearchService):
    def search(self, *, file_bytes: bytes, filename: str, top_k: int):
        raise RuntimeError("多模态检索未启用，请设置 MULTIMODAL_ENABLED=true")


class MissingIndexImageSearchService(DummyImageSearchService):
    def search(self, *, file_bytes: bytes, filename: str, top_k: int):
        raise FileNotFoundError("图片索引不存在，请先运行 build_index.py 建立索引")


class ExplodingImageSearchService(DummyImageSearchService):
    def search(self, *, file_bytes: bytes, filename: str, top_k: int):
        raise RuntimeError("boom")


def test_image_search_route_matches_frontend_contract_and_forwards_upload() -> None:
    app = create_app()
    service = DummyImageSearchService()
    app.dependency_overrides[get_image_search_service] = lambda: service
    client = TestClient(app)

    response = client.post(
        "/image/search",
        params={"top_k": 5},
        files={"file": ("query.png", VALID_PNG_BYTES, "image/png")},
    )

    assert response.status_code == 200
    assert response.json() == [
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
    assert service.calls == [
        {
            "file_bytes": VALID_PNG_BYTES,
            "filename": "query.png",
            "top_k": 5,
        }
    ]


def test_image_search_route_rejects_top_k_above_legacy_limit() -> None:
    app = create_app()
    service = DummyImageSearchService()
    app.dependency_overrides[get_image_search_service] = lambda: service
    client = TestClient(app)

    response = client.post(
        "/image/search",
        params={"top_k": 21},
        files={"file": ("query.png", VALID_PNG_BYTES, "image/png")},
    )

    assert response.status_code == 422
    assert service.calls == []


def test_image_search_route_maps_disabled_multimodal_error_to_400() -> None:
    app = create_app()
    app.dependency_overrides[get_image_search_service] = lambda: DisabledImageSearchService()
    client = TestClient(app)

    response = client.post(
        "/image/search",
        params={"top_k": 5},
        files={"file": ("query.png", VALID_PNG_BYTES, "image/png")},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "多模态检索未启用，请设置 MULTIMODAL_ENABLED=true"}


def test_image_search_route_does_not_reclassify_other_runtime_errors() -> None:
    app = create_app()
    app.dependency_overrides[get_image_search_service] = lambda: ExplodingImageSearchService()
    client = TestClient(app)

    with pytest.raises(RuntimeError, match="boom"):
        client.post(
            "/image/search",
            params={"top_k": 5},
            files={"file": ("query.png", VALID_PNG_BYTES, "image/png")},
        )


def test_image_search_route_maps_missing_index_to_404() -> None:
    app = create_app()
    app.dependency_overrides[get_image_search_service] = lambda: MissingIndexImageSearchService()
    client = TestClient(app)

    response = client.post(
        "/image/search",
        params={"top_k": 5},
        files={"file": ("query.png", VALID_PNG_BYTES, "image/png")},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "图片索引不存在，请先运行 build_index.py 建立索引"}


def test_image_search_route_uses_real_di_chain_when_gateway_is_stubbed(monkeypatch) -> None:
    observed: dict[str, object] = {}

    def fake_search_image(self, *, file_path: Path, runtime, top_k: int):
        observed["file_bytes"] = file_path.read_bytes()
        observed["filename"] = file_path.name
        observed["runtime"] = runtime
        observed["top_k"] = top_k
        observed["gateway_class"] = type(self).__name__
        return [
            {
                "image_path": "figures/di.png",
                "caption": "DI caption",
                "source_name": "paper-di",
                "section_label": None,
                "figure_id": None,
                "figure_group_id": None,
                "figure_group_caption": None,
                "image_label": None,
                "ocr_text": "",
                "vlm_description": "",
                "figure_type": "",
                "vlm_key_values": [],
                "retrieval_score": 0.5,
            }
        ]

    monkeypatch.setattr(NativeImageSearchGateway, "search_image", fake_search_image)

    app = create_app()
    client = TestClient(app)

    response = client.post(
        "/image/search",
        params={"top_k": 5},
        files={"file": ("query.png", VALID_PNG_BYTES, "image/png")},
    )

    assert response.status_code == 200
    assert response.json() == [
        {
            "image_path": "figures/di.png",
            "caption": "DI caption",
            "source_name": "paper-di",
            "section_label": None,
            "figure_id": None,
            "figure_group_id": None,
            "figure_group_caption": None,
            "image_label": None,
            "ocr_text": "",
            "vlm_description": "",
            "figure_type": "",
            "vlm_key_values": [],
            "retrieval_score": 0.5,
        }
    ]
    assert observed["file_bytes"] == VALID_PNG_BYTES
    assert str(observed["filename"]).endswith(".png")
    assert observed["runtime"] is app.state.container.retrieval_runtime
    assert observed["top_k"] == 5
    assert observed["gateway_class"] == "NativeImageSearchGateway"


def test_image_search_route_rejects_unsupported_content_type() -> None:
    app = create_app()
    service = DummyImageSearchService()
    app.dependency_overrides[get_image_search_service] = lambda: service
    client = TestClient(app)

    response = client.post(
        "/image/search",
        params={"top_k": 5},
        files={"file": ("query.txt", b"not an image", "text/plain")},
    )

    assert response.status_code == 415
    assert service.calls == []


def test_image_search_route_rejects_unsupported_file_extension() -> None:
    app = create_app()
    service = DummyImageSearchService()
    app.dependency_overrides[get_image_search_service] = lambda: service
    client = TestClient(app)

    response = client.post(
        "/image/search",
        params={"top_k": 5},
        files={"file": ("query.svg", VALID_PNG_BYTES, "image/png")},
    )

    assert response.status_code == 415
    assert response.json() == {"detail": "仅支持 PNG/JPEG/WebP/GIF 图片上传"}
    assert service.calls == []


def test_image_search_route_rejects_mismatched_declared_type_and_image_payload() -> None:
    app = create_app()
    service = DummyImageSearchService()
    app.dependency_overrides[get_image_search_service] = lambda: service
    client = TestClient(app)

    response = client.post(
        "/image/search",
        params={"top_k": 5},
        files={"file": ("query.jpg", VALID_PNG_BYTES, "image/jpeg")},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "上传图片类型与文件内容不匹配"}
    assert service.calls == []


def test_image_search_route_rejects_invalid_image_payload() -> None:
    app = create_app()
    service = DummyImageSearchService()
    app.dependency_overrides[get_image_search_service] = lambda: service
    client = TestClient(app)

    response = client.post(
        "/image/search",
        params={"top_k": 5},
        files={"file": ("query.png", b"not an image", "image/png")},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "上传文件不是有效图片"}
    assert service.calls == []


def test_image_search_route_rejects_uploads_over_configured_limit() -> None:
    app = create_app(AppSettings(_env_file=None, image_upload_max_bytes=8))
    service = DummyImageSearchService()
    app.dependency_overrides[get_image_search_service] = lambda: service
    client = TestClient(app)

    response = client.post(
        "/image/search",
        params={"top_k": 5},
        files={"file": ("query.png", VALID_PNG_BYTES, "image/png")},
    )

    assert response.status_code == 413
    assert service.calls == []
