from __future__ import annotations

from pathlib import Path

from backend.infrastructure.retrieval.hybrid import search_hybrid_candidates
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.infrastructure.retrieval.vectorstores import describe_vectorstore_target


def _runtime() -> RetrievalRuntimeSettings:
    return RetrievalRuntimeSettings(
        project_root=Path('/tmp/sib'),
        data_dir=Path('/tmp/sib/data/raw'),
        processed_dir=Path('/tmp/sib/data/processed'),
        vector_backend='chroma',
        collection_name='papers',
        chroma_dir=Path('/tmp/sib/vector_store/chroma'),
        milvus_uri='http://milvus.local:19530',
        embedding_provider='huggingface',
        embedding_model='embed',
        embedding_device='cpu',
        top_k=4,
        retrieval_mode='hybrid',
        hybrid_alpha=0.6,
        bm25_k1=1.5,
        bm25_b=0.75,
        multimodal_enabled=True,
        image_index_path=Path('/tmp/sib/data/processed/image_index.jsonl'),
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


def test_describe_vectorstore_target_reports_storage_configuration() -> None:
    runtime = _runtime()

    payload = describe_vectorstore_target(runtime)

    assert payload == {
        'backend': 'chroma',
        'collection_name': 'papers',
        'storage_target': str(Path('/tmp/sib/vector_store/chroma')),
    }


def test_hybrid_façade_docstring_marks_sparse_only_fallback() -> None:
    assert search_hybrid_candidates.__doc__ is not None
    assert 'sparse-only fallback' in search_hybrid_candidates.__doc__
