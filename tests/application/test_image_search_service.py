from __future__ import annotations

from pathlib import Path

import pytest

from backend.application.image_search.service import ImageSearchService


class FakeGateway:
    def __init__(self) -> None:
        self.calls: list[tuple[Path, int]] = []
        self.file_bytes: list[bytes] = []

    def search_image(self, *, file_path: Path, runtime, top_k: int):
        self.calls.append((file_path, top_k))
        self.file_bytes.append(file_path.read_bytes())
        return [
            {
                "image_path": "figures/a.png",
                "caption": "Figure caption",
                "source_name": "paper-a",
                "section_label": None,
                "figure_id": None,
                "figure_group_id": None,
                "figure_group_caption": None,
                "image_label": None,
                "ocr_text": "",
                "vlm_description": "",
                "figure_type": "",
                "vlm_key_values": [],
                "retrieval_score": 0.9,
            }
        ]


def test_image_search_service_writes_upload_to_temp_file(tmp_path: Path) -> None:
    gateway = FakeGateway()
    runtime = object()
    service = ImageSearchService(runtime=runtime, gateway=gateway, temp_dir=tmp_path)

    payload = service.search(file_bytes=b"binary", filename="query.png", top_k=5)

    assert payload[0]["image_path"] == "figures/a.png"
    assert len(gateway.calls) == 1
    temp_path, top_k = gateway.calls[0]
    assert temp_path.parent == tmp_path
    assert temp_path.suffix == ".png"
    assert top_k == 5
    assert gateway.file_bytes == [b"binary"]
    assert temp_path.exists() is False


def test_image_search_service_falls_back_to_jpg_suffix(tmp_path: Path) -> None:
    gateway = FakeGateway()
    service = ImageSearchService(runtime=object(), gateway=gateway, temp_dir=tmp_path)

    service.search(file_bytes=b"binary", filename="upload", top_k=3)

    temp_path, _ = gateway.calls[0]
    assert temp_path.suffix == ".jpg"


def test_image_search_service_cleans_up_temp_file_when_gateway_raises(tmp_path: Path) -> None:
    class ExplodingGateway:
        def __init__(self) -> None:
            self.calls: list[tuple[Path, int]] = []

        def search_image(self, *, file_path: Path, runtime, top_k: int):
            self.calls.append((file_path, top_k))
            raise RuntimeError("boom")

    gateway = ExplodingGateway()
    service = ImageSearchService(runtime=object(), gateway=gateway, temp_dir=tmp_path)

    with pytest.raises(RuntimeError, match="boom"):
        service.search(file_bytes=b"binary", filename="query.png", top_k=2)

    temp_path, top_k = gateway.calls[0]
    assert temp_path.parent == tmp_path
    assert temp_path.suffix == ".png"
    assert top_k == 2
    assert temp_path.exists() is False
