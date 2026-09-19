from __future__ import annotations

from pathlib import Path

from langchain_core.documents import Document

from backend.infrastructure.ingestion.indexing import prepare_corpus
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.infrastructure.retrieval.vectorstores import (
    describe_vectorstore_target,
    reset_local_store,
)


class _Settings:
    chunk_size = 120
    chunk_overlap = 20
    contextual_chunking_enabled = False


def test_build_index_script_uses_backend_ingestion_modules() -> None:
    source = Path("scripts/build_index.py").read_text(encoding="utf-8")
    legacy_package = "sib_" "rag_studio"
    legacy_src_package = f"{legacy_package}.src.{legacy_package}"

    assert "backend.infrastructure.ingestion" in source
    assert f"{legacy_src_package}.corpus" not in source
    assert f"{legacy_src_package}.vectorstores" not in source


def test_prepare_corpus_respects_file_filter(tmp_path: Path) -> None:
    keep = tmp_path / "keep.md"
    skip = tmp_path / "skip.md"
    keep.write_text("# Results\n\nNaFePO4 delivers 120 mAh g-1.\n", encoding="utf-8")
    skip.write_text("# Results\n\nNa3V2(PO4)3 delivers 117 mAh g-1.\n", encoding="utf-8")

    chunks, rows = prepare_corpus(_Settings(), source_dir=tmp_path, file_filter={keep})

    assert chunks
    assert rows
    assert {chunk.metadata.get("source_name") for chunk in chunks} == {"keep.md"}


def test_reset_local_store_removes_chroma_files(tmp_path: Path) -> None:
    chroma_dir = tmp_path / "chroma"
    nested = chroma_dir / "nested"
    nested.mkdir(parents=True)
    (nested / "index.bin").write_text("x", encoding="utf-8")

    runtime = RetrievalRuntimeSettings(
        project_root=tmp_path,
        data_dir=tmp_path / "data/raw",
        processed_dir=tmp_path / "data/processed",
        vector_backend="chroma",
        collection_name="papers",
        chroma_dir=chroma_dir,
        milvus_uri="http://milvus.local:19530",
        embedding_provider="huggingface",
        embedding_model="embed",
        embedding_device="cpu",
        top_k=4,
        retrieval_mode="hybrid",
        hybrid_alpha=0.6,
        bm25_k1=1.5,
        bm25_b=0.75,
        multimodal_enabled=False,
        image_index_path=tmp_path / "data/processed/image_index.jsonl",
        image_embedding_provider="huggingface",
        image_embedding_model="clip",
        image_top_k=2,
        image_score_weight=0.35,
        reranker_enabled=False,
        reranker_provider="huggingface",
        reranker_model="rerank",
        hyde_enabled=False,
        openai_api_key="",
        openai_base_url="",
        chat_primary_provider="none",
        chat_primary_model="",
        vision_primary_provider="",
        vision_primary_model="",
    )

    reset_local_store(runtime)

    assert not chroma_dir.exists()
    assert describe_vectorstore_target(runtime)["storage_target"] == str(chroma_dir)



def test_index_documents_uses_chunk_ids_for_replace_semantics(monkeypatch, tmp_path: Path) -> None:
    from backend.infrastructure.retrieval import vectorstores

    calls: dict[str, object] = {}

    class FakeStore:
        def delete(self, *, ids: list[str]) -> None:
            calls['delete_ids'] = ids

        def add_documents(self, documents: list[Document], ids: list[str] | None = None) -> None:
            calls['documents'] = documents
            calls['add_ids'] = ids

    runtime = RetrievalRuntimeSettings(
        project_root=tmp_path,
        data_dir=tmp_path / 'data/raw',
        processed_dir=tmp_path / 'data/processed',
        vector_backend='chroma',
        collection_name='papers',
        chroma_dir=tmp_path / 'chroma',
        milvus_uri='http://milvus.local:19530',
        embedding_provider='huggingface',
        embedding_model='embed',
        embedding_device='cpu',
        top_k=4,
        retrieval_mode='hybrid',
        hybrid_alpha=0.6,
        bm25_k1=1.5,
        bm25_b=0.75,
        multimodal_enabled=False,
        image_index_path=tmp_path / 'data/processed/image_index.jsonl',
        image_embedding_provider='huggingface',
        image_embedding_model='clip',
        image_top_k=2,
        image_score_weight=0.35,
        reranker_enabled=False,
        reranker_provider='huggingface',
        reranker_model='rerank',
        hyde_enabled=False,
        openai_api_key='',
        openai_base_url='',
        chat_primary_provider='none',
        chat_primary_model='',
        vision_primary_provider='',
        vision_primary_model='',
    )
    docs = [
        Document(page_content='a', metadata={'chunk_id': 'chunk-1'}),
        Document(page_content='b', metadata={'chunk_id': 'chunk-2'}),
    ]

    monkeypatch.setattr(vectorstores, '_get_embeddings', lambda runtime: object())
    monkeypatch.setattr(vectorstores, 'make_vector_store', lambda runtime, embeddings: FakeStore())

    vectorstores.index_documents(docs, runtime)

    assert calls['delete_ids'] == ['chunk-1', 'chunk-2']
    assert calls['add_ids'] == ['chunk-1', 'chunk-2']


def test_build_image_index_keeps_shared_image_path_panel_records(monkeypatch, tmp_path: Path) -> None:
    from backend.infrastructure.ingestion import indexing

    written: dict[str, object] = {}

    class FakeEncoder:
        def encode_image(self, image_path: Path) -> list[float]:
            return [1.0, 0.0]

    image_path = tmp_path / 'fig3.png'
    image_path.write_text('stub', encoding='utf-8')

    class _ImageSettings(_Settings):
        multimodal_enabled = True
        image_embedding_model = 'clip-model'
        image_index_path = tmp_path / 'image_index.jsonl'
        project_root = tmp_path

    docs = [
        Document(page_content='panel a caption', metadata={'image_path': str(image_path), 'figure_id': 'fig_3', 'panel_id': 'fig_3a', 'panel_label': 'a'}),
        Document(page_content='panel b caption', metadata={'image_path': str(image_path), 'figure_id': 'fig_3', 'panel_id': 'fig_3b', 'panel_label': 'b'}),
    ]

    monkeypatch.setattr(indexing, 'ImageEncoder', lambda model_name: FakeEncoder())
    monkeypatch.setattr(indexing, 'write_jsonl', lambda records, output_path: written.update({'records': records, 'output_path': output_path}))

    rows = indexing.build_image_index(docs, _ImageSettings())

    assert [row['panel_id'] for row in rows] == ['fig_3a', 'fig_3b']
    assert [row['panel_label'] for row in rows] == ['a', 'b']
    assert len(written['records']) == 2


def test_build_image_index_populates_ocr_and_vlm_fields(monkeypatch, tmp_path: Path) -> None:
    from backend.infrastructure.ingestion import indexing

    image_path = tmp_path / "fig3.png"
    image_path.write_text("stub", encoding="utf-8")

    class _ImageSettings(_Settings):
        multimodal_enabled = True
        image_embedding_model = "clip-model"
        image_index_path = tmp_path / "image_index.jsonl"
        project_root = tmp_path
        vlm_enabled = True
        vision_primary_provider = "openai"
        vision_primary_model = "gpt-4.1-mini"
        vlm_base_url = ""
        vlm_max_tokens = 300

        def resolve_vlm_provider(self) -> str:
            return self.vision_primary_provider

        def resolve_vlm_model(self) -> str:
            return self.vision_primary_model

    class FakeEncoder:
        def encode_image(self, image_path: Path) -> list[float]:
            return [1.0, 0.0]

    monkeypatch.setattr(indexing, "ImageEncoder", lambda model_name: FakeEncoder())
    monkeypatch.setattr(indexing, "ocr_image", lambda image_path: "1 C 100 cycles")
    monkeypatch.setattr(
        indexing,
        "describe_image_vlm",
        lambda image_path, settings, caption="": {
            "figure_type": "cycling_performance",
            "description": "Cycling curve of NaFePO4.",
            "key_values": [{"name": "capacity", "value": "145", "unit": "mAh/g"}],
        },
    )
    monkeypatch.setattr(indexing, "write_jsonl", lambda records, output_path: None)

    docs = [
        Document(
            page_content="panel a caption",
            metadata={"image_path": str(image_path), "figure_id": "fig_3", "panel_id": "fig_3a", "panel_label": "a"},
        )
    ]

    rows = indexing.build_image_index(docs, _ImageSettings())

    assert rows[0]["ocr_text"] == "1C 100 cycles"
    assert rows[0]["vlm_description"] == "Cycling curve of NaFePO4."
    assert rows[0]["figure_type"] == "cycling_performance"
    assert rows[0]["vlm_key_values"] == [{"name": "capacity", "value": "145", "unit": "mAh/g"}]


def test_source_registry_is_backward_compatible_with_legacy_md5_jsonl(tmp_path: Path) -> None:
    from backend.infrastructure.ingestion.indexing import load_source_registry

    registry_path = tmp_path / "file_registry.jsonl"
    registry_path.write_text('{"path":"/tmp/a.md","md5":"abc"}\n', encoding="utf-8")

    registry = load_source_registry(registry_path)

    assert registry["/tmp/a.md"].file_hash == "abc"
    assert registry["/tmp/a.md"].chunk_ids == []


def test_compute_source_changes_reports_changed_and_deleted_files(tmp_path: Path) -> None:
    from backend.infrastructure.ingestion.indexing import (
        SourceRegistryEntry,
        compute_source_changes,
    )

    keep = tmp_path / "keep.md"
    changed = tmp_path / "changed.md"
    keep.write_text("same", encoding="utf-8")
    changed.write_text("new", encoding="utf-8")

    old_keep_hash = "51037a4a37730f52c8732586d3aaa316"
    registry = {
        str(keep.resolve()): SourceRegistryEntry(file_hash=old_keep_hash, chunk_ids=["keep-1"], source_kind="md"),
        str(changed.resolve()): SourceRegistryEntry(file_hash="old", chunk_ids=["changed-old"], source_kind="md"),
        str((tmp_path / "deleted.md").resolve()): SourceRegistryEntry(file_hash="gone", chunk_ids=["deleted-old"], source_kind="md"),
    }

    changes = compute_source_changes([keep, changed], registry)

    assert changes.changed == [changed]
    assert changes.deleted == [tmp_path / "deleted.md"]
    assert changes.stale_chunk_ids == ["changed-old", "deleted-old"]


def test_collect_chunk_ids_by_source_groups_processed_chunks(tmp_path: Path) -> None:
    from backend.infrastructure.ingestion.indexing import collect_chunk_ids_by_source

    source = tmp_path / "paper.md"
    chunks = [
        Document(page_content="a", metadata={"source": str(source), "chunk_id": "c1"}),
        Document(page_content="b", metadata={"source": str(source), "chunk_id": "c2"}),
    ]

    assert collect_chunk_ids_by_source(chunks) == {str(source.resolve()): ["c1", "c2"]}


def test_delete_document_ids_deletes_known_stale_chunks(monkeypatch, tmp_path: Path) -> None:
    from backend.infrastructure.retrieval import vectorstores

    calls: dict[str, object] = {}

    class FakeStore:
        def delete(self, *, ids: list[str]) -> None:
            calls["delete_ids"] = ids

    runtime = RetrievalRuntimeSettings(
        project_root=tmp_path,
        data_dir=tmp_path / "data/raw",
        processed_dir=tmp_path / "data/processed",
        vector_backend="chroma",
        collection_name="papers",
        chroma_dir=tmp_path / "chroma",
        milvus_uri="http://milvus.local:19530",
        embedding_provider="huggingface",
        embedding_model="embed",
        embedding_device="cpu",
        top_k=4,
        retrieval_mode="hybrid",
        hybrid_alpha=0.6,
        bm25_k1=1.5,
        bm25_b=0.75,
        multimodal_enabled=False,
        image_index_path=tmp_path / "data/processed/image_index.jsonl",
        image_embedding_provider="huggingface",
        image_embedding_model="clip",
        image_top_k=2,
        image_score_weight=0.35,
        reranker_enabled=False,
        reranker_provider="huggingface",
        reranker_model="rerank",
        hyde_enabled=False,
        openai_api_key="",
        openai_base_url="",
        chat_primary_provider="none",
        chat_primary_model="",
        vision_primary_provider="",
        vision_primary_model="",
    )

    monkeypatch.setattr(vectorstores, "load_vector_store", lambda runtime: FakeStore())

    vectorstores.delete_document_ids(["old-1", "old-2"], runtime)

    assert calls["delete_ids"] == ["old-1", "old-2"]


def test_prepare_corpus_can_read_explicit_paths_outside_source_dir(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    converted_dir = tmp_path / "processed" / "mineru" / "paper"
    raw_dir.mkdir(parents=True)
    converted_dir.mkdir(parents=True)
    raw_md = raw_dir / "raw.md"
    converted_md = converted_dir / "full.md"
    raw_md.write_text("# Raw\n\nNaFePO4 raw text.\n", encoding="utf-8")
    converted_md.write_text("# Converted\n\nNa3V2(PO4)3 converted text.\n", encoding="utf-8")

    chunks, _ = prepare_corpus(
        _Settings(),
        source_dir=raw_dir,
        source_paths=[raw_md, converted_md],
        file_filter={converted_md},
    )

    assert chunks
    assert {chunk.metadata.get("source_name") for chunk in chunks} == {"full.md"}


def test_prepare_corpus_with_failures_reports_failed_source_paths(monkeypatch, tmp_path: Path) -> None:
    from backend.infrastructure.ingestion import indexing
    from backend.infrastructure.ingestion.indexing import prepare_corpus_with_failures

    ok = tmp_path / "ok.md"
    bad = tmp_path / "bad.md"
    ok.write_text("# OK\n\nNaFePO4 works.\n", encoding="utf-8")
    bad.write_text("# Bad\n", encoding="utf-8")
    original_load_file = indexing.load_file

    def fake_load_file(path: Path):
        if path == bad:
            raise ValueError("broken markdown")
        return original_load_file(path)

    monkeypatch.setattr(indexing, "load_file", fake_load_file)

    result = prepare_corpus_with_failures(_Settings(), source_dir=tmp_path, source_paths=[ok, bad])

    assert result.chunks
    assert result.failed_files == [bad]
    assert {chunk.metadata.get("source_name") for chunk in result.chunks} == {"ok.md"}


def test_stale_chunk_ids_for_paths_returns_only_selected_sources(tmp_path: Path) -> None:
    from backend.infrastructure.ingestion.indexing import (
        SourceRegistryEntry,
        stale_chunk_ids_for_paths,
    )

    changed = tmp_path / "changed.md"
    failed = tmp_path / "failed.md"
    deleted = tmp_path / "deleted.md"
    registry = {
        str(changed.resolve()): SourceRegistryEntry(file_hash="old", chunk_ids=["changed-old"]),
        str(failed.resolve()): SourceRegistryEntry(file_hash="old", chunk_ids=["failed-old"]),
        str(deleted.resolve()): SourceRegistryEntry(file_hash="old", chunk_ids=["deleted-old"]),
    }

    assert stale_chunk_ids_for_paths(registry, [changed, deleted]) == ["changed-old", "deleted-old"]


def test_prepare_corpus_adds_pdf_display_metadata_for_mineru_output(tmp_path: Path) -> None:
    import json

    raw_dir = tmp_path / "data" / "raw"
    processed_dir = tmp_path / "data" / "processed"
    mineru_dir = processed_dir / "mineru" / "doc-abc123"
    raw_dir.mkdir(parents=True)
    mineru_dir.mkdir(parents=True)

    pdf = raw_dir / "1-s2.0-S0008622320306394-main.pdf"
    pdf.write_text("stub", encoding="utf-8")
    full_md = mineru_dir / "full.md"
    full_md.write_text("# Results\n\nNa-ion battery paper text.\n", encoding="utf-8")

    (processed_dir / "mineru" / "manifest.json").write_text(
        json.dumps(
            {
                "version": 1,
                "files": {
                    str(pdf.resolve()): {
                        "sha256": "abc123",
                        "status": "done",
                        "output_md": str(full_md.resolve()),
                    }
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (processed_dir / "pdf_audit_report.jsonl").write_text(
        json.dumps(
            {
                "path": "1-s2.0-S0008622320306394-main.pdf",
                "file_name": "1-s2.0-S0008622320306394-main.pdf",
                "sha256": "abc123",
                "metadata_title": "A 3D porous honeycomb carbon as Na-ion battery anode material",
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    class DisplaySettings(_Settings):
        pass

    DisplaySettings.processed_dir = processed_dir
    DisplaySettings.project_root = tmp_path

    chunks, _rows = prepare_corpus(
        DisplaySettings(),
        source_dir=raw_dir,
        source_paths=[full_md],
    )

    assert chunks
    metadata = chunks[0].metadata
    assert metadata["source_name"] == "A 3D porous honeycomb carbon as Na-ion battery anode material"
    assert metadata["display_name"] == "A 3D porous honeycomb carbon as Na-ion battery anode material"
    assert metadata["source_title"] == "A 3D porous honeycomb carbon as Na-ion battery anode material"
    assert metadata["original_source_name"] == "1-s2.0-S0008622320306394-main.pdf"
    assert metadata["original_source"] == str(pdf.resolve())
    assert metadata["source_sha256"] == "abc123"
