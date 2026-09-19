from __future__ import annotations

from pathlib import Path

from langchain_core.documents import Document

from backend.infrastructure.image_search.gateway import NativeImageSearchGateway


def test_gateway_raises_runtime_error_when_multimodal_disabled() -> None:
    gateway = NativeImageSearchGateway()

    class Runtime:
        multimodal_enabled = False
        image_index_path = Path("/tmp/image_index.jsonl")
        image_embedding_model = "clip"

    try:
        gateway.search_image(file_path=Path("/tmp/query.png"), runtime=Runtime(), top_k=5)
    except RuntimeError as exc:
        assert str(exc) == "多模态检索未启用，请设置 MULTIMODAL_ENABLED=true"
    else:
        raise AssertionError("Expected RuntimeError")


def test_gateway_raises_file_not_found_when_index_missing(tmp_path: Path) -> None:
    gateway = NativeImageSearchGateway()

    class Runtime:
        multimodal_enabled = True
        image_index_path = tmp_path / "missing.jsonl"
        image_embedding_model = "clip"

    try:
        gateway.search_image(file_path=tmp_path / "query.png", runtime=Runtime(), top_k=3)
    except FileNotFoundError as exc:
        assert str(exc) == "图片索引不存在，请先运行 build_index.py 建立索引"
    else:
        raise AssertionError("Expected FileNotFoundError")


def test_gateway_maps_native_documents_to_old_api_shape(monkeypatch, tmp_path: Path) -> None:
    gateway = NativeImageSearchGateway()
    query_image = tmp_path / "query.png"
    query_image.write_bytes(b"fake")
    image_index = tmp_path / "image_index.jsonl"
    image_index.write_text("{}\n", encoding="utf-8")

    class Runtime:
        multimodal_enabled = True
        image_index_path = image_index
        image_embedding_model = "clip"

    monkeypatch.setattr(
        gateway,
        "_search_native_index",
        lambda *, file_path, runtime, top_k: [
            Document(
                page_content="Figure caption",
                metadata={
                    "image_path": "figures/a.png",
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
                },
            )
        ],
    )

    payload = gateway.search_image(file_path=query_image, runtime=Runtime(), top_k=5)

    assert payload == [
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


def test_gateway_uses_native_embedding_search_helper(monkeypatch, tmp_path: Path) -> None:
    gateway = NativeImageSearchGateway()
    query_image = tmp_path / "query.png"
    query_image.write_bytes(b"fake")
    image_index = tmp_path / "image_index.jsonl"
    image_index.write_text("{}\n", encoding="utf-8")
    calls: dict[str, object] = {}

    class Runtime:
        multimodal_enabled = True
        image_index_path = image_index
        image_embedding_model = "native-clip"

    def fake_embed_query_image(*, file_path: Path, model_name: str) -> list[float]:
        calls["file_path"] = file_path
        calls["model_name"] = model_name
        return [0.1, 0.2, 0.3]

    def fake_search_image_records_by_embedding(*, query_embedding: list[float], image_index_path: Path, top_k: int):
        calls["query_embedding"] = query_embedding
        calls["image_index_path"] = image_index_path
        calls["top_k"] = top_k
        return [Document(page_content="caption", metadata={"image_path": "figures/a.png"})]

    monkeypatch.setattr(
        "backend.infrastructure.image_search.gateway.embed_query_image",
        fake_embed_query_image,
    )
    monkeypatch.setattr(
        "backend.infrastructure.image_search.gateway.search_image_records_by_embedding",
        fake_search_image_records_by_embedding,
    )

    docs = gateway._search_native_index(file_path=query_image, runtime=Runtime(), top_k=4)

    assert [doc.page_content for doc in docs] == ["caption"]
    assert calls == {
        "file_path": query_image,
        "model_name": "native-clip",
        "query_embedding": [0.1, 0.2, 0.3],
        "image_index_path": image_index,
        "top_k": 4,
    }


def test_gateway_preserves_enriched_ocr_and_vlm_fields(monkeypatch, tmp_path: Path) -> None:
    gateway = NativeImageSearchGateway()
    query_image = tmp_path / "query.png"
    query_image.write_bytes(b"fake")
    image_index = tmp_path / "image_index.jsonl"
    image_index.write_text("{}\n", encoding="utf-8")

    class Runtime:
        multimodal_enabled = True
        image_index_path = image_index
        image_embedding_model = "clip"

    monkeypatch.setattr(
        gateway,
        "_search_native_index",
        lambda *, file_path, runtime, top_k: [
            Document(
                page_content="Figure caption OCR VLM",
                metadata={
                    "image_path": "figures/a.png",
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
                },
            )
        ],
    )

    payload = gateway.search_image(file_path=query_image, runtime=Runtime(), top_k=5)

    assert payload[0]["ocr_text"] == "1C 100 cycles"
    assert payload[0]["vlm_description"] == "Voltage profile"
    assert payload[0]["figure_type"] == "plot"
