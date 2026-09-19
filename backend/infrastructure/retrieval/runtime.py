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
    graph_retrieval_enabled: bool = True
    graph_community_algorithm: str = "louvain"
    graph_retrieval_top_k: int = 5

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
            reranker_provider=reranker.provider,
            reranker_model=reranker.model,
            hyde_enabled=settings.hyde_enabled,
            graph_retrieval_enabled=settings.graph_retrieval_enabled,
            graph_community_algorithm=settings.graph_community_algorithm,
            graph_retrieval_top_k=settings.graph_retrieval_top_k,
            openai_api_key=settings.openai_api_key,
            openai_base_url=settings.openai_base_url,
            chat_primary_provider=settings.chat_primary_provider,
            chat_primary_model=settings.chat_primary_model,
            vision_primary_provider=vision.provider,
            vision_primary_model=vision.model,
        )
