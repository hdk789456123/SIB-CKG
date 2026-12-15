from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from backend.config.settings import AppSettings
from backend.infrastructure.ai.embeddings import (
    EmbeddingRegistry,
    EmbeddingRole,
    RerankerRegistry,
    VisionModelRegistry,
)


def _resolve_path(project_root: Path, value: Path) -> Path:
    if value.is_absolute():
        return value
    return project_root / value


@dataclass(frozen=True, slots=True)
class RetrievalRuntimeSettings:
    project_root: Path
    data_dir: Path
    processed_dir: Path
    vector_backend: str
    collection_name: str
    chroma_dir: Path
    milvus_uri: str
    embedding_provider: str
    embedding_model: str
    embedding_device: str
    top_k: int
    retrieval_mode: str
    hybrid_alpha: float
    bm25_k1: float
    bm25_b: float
    multimodal_enabled: bool
    image_index_path: Path
    image_embedding_provider: str
    image_embedding_model: str
    image_top_k: int
    image_score_weight: float
    reranker_enabled: bool
    reranker_provider: str
    reranker_model: str
    hyde_enabled: bool
    openai_api_key: str
    openai_base_url: str
    chat_primary_provider: str
    chat_primary_model: str
    vision_primary_provider: str
    vision_primary_model: str
    # Resolved HyDE role (HYDE_MODEL > CHAT_FAST_MODEL > CHAT_PRIMARY_MODEL); empty falls back
    # to the primary values at call time for callers that build this dataclass directly.
    hyde_provider: str = ""
    hyde_model: str = ""
    # RERANKER_DEVICE, else EMBEDDING_DEVICE; empty leaves sentence-transformers on its default.
    reranker_device: str = ""
    graph_retrieval_enabled: bool = True
    graph_community_algorithm: str = "louvain"
    graph_retrieval_top_k: int = 5
    graph_v2_dir: Path | None = None
    figure_evidence_path: Path | None = None
    figure_index_dir: Path | None = None
    embedding_max_seq_length: int | None = None
    bge_sparse_enabled: bool = False
    bge_sparse_model: str = "BAAI/bge-m3"
    bound_hybrid_index_dir: Path | None = None
    graph_entity_linking_enabled: bool = False
    graph_entity_resolution_enabled: bool = True
    graph_entity_model_path: Path | None = None
    chat_sdk_max_retries: int | None = None

    @classmethod
    def from_app_settings(
        cls,
        settings: AppSettings,
        *,
        embedding_registry: EmbeddingRegistry | None = None,
        reranker_registry: RerankerRegistry | None = None,
        vision_model_registry: VisionModelRegistry | None = None,
    ) -> RetrievalRuntimeSettings:
        project_root = settings.project_root
        embedding_registry = embedding_registry or EmbeddingRegistry(settings)
        reranker_registry = reranker_registry or RerankerRegistry(settings)
        vision_model_registry = vision_model_registry or VisionModelRegistry(settings)
        text_embedding = embedding_registry.resolve(EmbeddingRole.TEXT)
        image_embedding = embedding_registry.resolve(EmbeddingRole.IMAGE)
        reranker = reranker_registry.resolve()
        vision = vision_model_registry.resolve()
        return cls(
            project_root=project_root,
            data_dir=_resolve_path(project_root, settings.data_dir),
            processed_dir=_resolve_path(project_root, settings.processed_dir),
            vector_backend=settings.vector_backend,
            collection_name=settings.collection_name,
            chroma_dir=_resolve_path(project_root, settings.chroma_dir),
            milvus_uri=settings.milvus_uri,
            embedding_provider=text_embedding.provider,
            embedding_model=text_embedding.model,
            embedding_device=settings.embedding_device,
            embedding_max_seq_length=settings.embedding_max_seq_length,
            top_k=settings.top_k,
            retrieval_mode=settings.retrieval_mode,
            hybrid_alpha=settings.hybrid_alpha,
            bm25_k1=settings.bm25_k1,
            bm25_b=settings.bm25_b,
            multimodal_enabled=settings.multimodal_enabled,
            image_index_path=_resolve_path(project_root, settings.image_index_path),
            image_embedding_provider=image_embedding.provider,
            image_embedding_model=image_embedding.model,
            image_top_k=settings.image_top_k,
            image_score_weight=settings.image_score_weight,
            reranker_enabled=settings.reranker_enabled,
            bge_sparse_enabled=settings.bge_sparse_enabled,
            bge_sparse_model=settings.bge_sparse_model,
            bound_hybrid_index_dir=_resolve_path(project_root, settings.bound_hybrid_index_dir)
            if settings.bound_hybrid_index_dir is not None
            else None,
            reranker_provider=reranker.provider,
            reranker_model=reranker.model,
            reranker_device=str(reranker.kwargs.get("device", "")),
            hyde_enabled=settings.hyde_enabled,
            graph_retrieval_enabled=settings.graph_retrieval_enabled,
            graph_community_algorithm=settings.graph_community_algorithm,
            graph_retrieval_top_k=settings.graph_retrieval_top_k,
            graph_v2_dir=_resolve_path(project_root, settings.graph_v2_dir)
            if settings.graph_v2_dir is not None
            else None,
            graph_entity_linking_enabled=settings.graph_entity_linking_enabled,
            graph_entity_resolution_enabled=settings.graph_entity_resolution_enabled,
            graph_entity_model_path=settings.graph_entity_model_path,
            figure_evidence_path=_resolve_path(project_root, settings.figure_evidence_path)
            if settings.figure_evidence_path is not None
            else None,
            figure_index_dir=_resolve_path(project_root, settings.figure_index_dir)
            if settings.figure_index_dir is not None
            else None,
            openai_api_key=settings.openai_api_key,
            openai_base_url=settings.openai_base_url,
            chat_sdk_max_retries=settings.chat_sdk_max_retries,
            chat_primary_provider=settings.chat_primary_provider,
            chat_primary_model=settings.chat_primary_model,
            vision_primary_provider=vision.provider,
            vision_primary_model=vision.model,
            hyde_provider=(
                settings.hyde_provider
                or settings.chat_fast_provider
                or settings.chat_primary_provider
            ),
            hyde_model=settings.hyde_model
            or settings.chat_fast_model
            or settings.chat_primary_model,
        )
