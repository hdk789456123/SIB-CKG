from __future__ import annotations

from pathlib import Path

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict


class AppSettings(BaseSettings):
    """
    SettingsConfigDict 用来设置与配置源相关的选项
        env_file=".env"：指定 .env 文件的路径，Pydantic 会从该文件加载环境变量。
        env_file_encoding="utf-8"：指定 .env 文件的编码格式。
        extra="ignore"：告诉 Pydantic 在加载配置时忽略任何未在模型中定义的额外字段。即，如果 .env 文件中有多余的字段，Pydantic 会自动忽略。
        populate_by_name=True：启用根据字段名填充配置值，这意味着如果环境变量或 .env 文件中的字段名与模型中的字段名匹配，Pydantic 会自动将其赋值给相应字段。
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )
    """
    这个方法的目的是定制配置源的加载顺序。方法接受多个参数，分别表示不同的配置源：初始化设置、环境设置、.env 设置、文件密钥设置等。最终它返回了一个元组，表示加载这些配置源的顺序。
        init_settings：初始化设置源，通常用于传入的默认配置。
        env_settings：环境变量设置源，通常用于从操作系统环境变量中加载配置。
        dotenv_settings：.env 文件设置源，加载 .env 文件中的配置。
        file_secret_settings：文件密钥设置源，通常用于加载文件中的敏感配置（如 API 密钥、密钥文件等）。
    """

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            file_secret_settings,
        )

    app_name: str = "SIB-CKG Backend"
    app_version: str = "0.5.0"
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    deployment_environment: str = Field(
        default="development",
        validation_alias=AliasChoices("APP_ENV", "ENVIRONMENT", "DEPLOYMENT_ENVIRONMENT"),
    )
    api_auth_enabled: bool = Field(default=False, validation_alias=AliasChoices("API_AUTH_ENABLED"))
    api_auth_token: str = Field(default="", validation_alias=AliasChoices("API_AUTH_TOKEN"))
    expose_error_details: bool = Field(
        default=False,
        validation_alias=AliasChoices("EXPOSE_ERROR_DETAILS", "DEBUG_ERROR_DETAILS"),
    )
    project_root: Path = Field(default_factory=lambda: Path(__file__).resolve().parents[2])

    default_chat_profile: str = Field(
        default="balanced",
        validation_alias=AliasChoices("CHAT_PROFILE", "MODEL_PROFILE"),
    )
    temperature: float = 0.1
    # None retains the provider default; controlled evaluations explicitly require zero.
    chat_sdk_max_retries: int | None = Field(
        default=None, ge=0, validation_alias=AliasChoices("CHAT_SDK_MAX_RETRIES")
    )

    @field_validator("chat_sdk_max_retries", mode="before")
    @classmethod
    def validate_chat_sdk_max_retries(cls, value: object) -> object:
        if isinstance(value, bool) or (value is not None and not isinstance(value, (int, str))):
            raise ValueError("chat SDK retries must be a nonnegative integer or unset")
        return value

    chat_primary_provider: str = Field(
        default="",
        validation_alias=AliasChoices("CHAT_PRIMARY_PROVIDER", "LLM_PROVIDER"),
    )
    chat_primary_model: str = Field(
        default="",
        validation_alias=AliasChoices("CHAT_PRIMARY_MODEL", "OPENAI_MODEL"),
    )
    chat_fast_provider: str = Field(default="", validation_alias=AliasChoices("CHAT_FAST_PROVIDER"))
    chat_fast_model: str = Field(default="", validation_alias=AliasChoices("CHAT_FAST_MODEL"))
    chat_judge_provider: str = Field(
        default="", validation_alias=AliasChoices("CHAT_JUDGE_PROVIDER")
    )
    chat_judge_model: str = Field(default="", validation_alias=AliasChoices("CHAT_JUDGE_MODEL"))
    chat_judge_base_url: str = Field(
        default="", validation_alias=AliasChoices("CHAT_JUDGE_BASE_URL")
    )
    chat_judge_api_key: str = Field(default="", validation_alias=AliasChoices("CHAT_JUDGE_API_KEY"))

    openai_api_key: str = Field(default="", validation_alias=AliasChoices("OPENAI_API_KEY"))
    openai_base_url: str = Field(default="", validation_alias=AliasChoices("OPENAI_BASE_URL"))

    data_dir: Path = Field(default=Path("data/raw"), validation_alias=AliasChoices("DATA_DIR"))
    processed_dir: Path = Field(
        default=Path("data/processed"),
        validation_alias=AliasChoices("PROCESSED_DIR"),
    )
    mineru_enabled: bool = Field(default=False, validation_alias=AliasChoices("MINERU_ENABLED"))
    mineru_api_base_url: str = Field(
        default="https://mineru.net",
        validation_alias=AliasChoices("MINERU_API_BASE_URL"),
    )
    mineru_api_token: str = Field(default="", validation_alias=AliasChoices("MINERU_API_TOKEN"))
    mineru_model_version: str = Field(
        default="vlm", validation_alias=AliasChoices("MINERU_MODEL_VERSION")
    )
    mineru_output_dir: Path = Field(
        default=Path("data/processed/mineru"),
        validation_alias=AliasChoices("MINERU_OUTPUT_DIR"),
    )
    mineru_batch_size: int = Field(
        default=100,
        ge=1,
        le=200,
        validation_alias=AliasChoices("MINERU_BATCH_SIZE"),
    )
    mineru_poll_interval_seconds: int = Field(
        default=10,
        ge=1,
        validation_alias=AliasChoices("MINERU_POLL_INTERVAL_SECONDS"),
    )
    mineru_concurrency: int = Field(
        default=4,
        ge=1,
        le=16,
        validation_alias=AliasChoices("MINERU_CONCURRENCY"),
    )
    mineru_timeout_seconds: int = Field(
        default=1800,
        ge=1,
        validation_alias=AliasChoices("MINERU_TIMEOUT_SECONDS"),
    )
    mineru_max_zip_download_bytes: int = Field(
        default=2 * 1024 * 1024 * 1024,
        ge=1,
        validation_alias=AliasChoices("MINERU_MAX_ZIP_DOWNLOAD_BYTES"),
    )
    mineru_force_reconvert: bool = Field(
        default=False,
        validation_alias=AliasChoices("MINERU_FORCE_RECONVERT"),
    )
    mineru_strict: bool = Field(default=False, validation_alias=AliasChoices("MINERU_STRICT"))
    mineru_enable_formula: bool = Field(
        default=True,
        validation_alias=AliasChoices("MINERU_ENABLE_FORMULA"),
    )
    mineru_enable_table: bool = Field(
        default=True,
        validation_alias=AliasChoices("MINERU_ENABLE_TABLE"),
    )
    mineru_language: str = Field(default="ch", validation_alias=AliasChoices("MINERU_LANGUAGE"))
    mineru_is_ocr: bool = Field(default=False, validation_alias=AliasChoices("MINERU_IS_OCR"))
    vector_backend: str = Field(default="chroma", validation_alias=AliasChoices("VECTOR_BACKEND"))
    collection_name: str = Field(
        default="sib_ckg_cathode_kg",
        validation_alias=AliasChoices("COLLECTION_NAME"),
    )
    chroma_dir: Path = Field(
        default=Path("vector_store/chroma"),
        validation_alias=AliasChoices("CHROMA_DIR"),
    )
    milvus_uri: str = Field(
        default="http://localhost:19530", validation_alias=AliasChoices("MILVUS_URI")
    )
    embedding_text_provider: str = Field(
        default="huggingface",
        validation_alias=AliasChoices("EMBEDDING_TEXT_PROVIDER"),
    )
    embedding_text_model: str = Field(
        default="",
        validation_alias=AliasChoices("EMBEDDING_TEXT_MODEL", "EMBEDDING_MODEL"),
    )
    embedding_image_provider: str = Field(
        default="huggingface",
        validation_alias=AliasChoices("EMBEDDING_IMAGE_PROVIDER", "IMAGE_EMBEDDING_PROVIDER"),
    )
    embedding_image_model: str = Field(
        default="",
        validation_alias=AliasChoices("EMBEDDING_IMAGE_MODEL", "IMAGE_EMBEDDING_MODEL"),
    )
    embedding_model: str = Field(
        default="BAAI/bge-m3", validation_alias=AliasChoices("EMBEDDING_MODEL")
    )
    embedding_device: str = Field(default="cpu", validation_alias=AliasChoices("EMBEDDING_DEVICE"))
    embedding_max_seq_length: int | None = Field(
        default=None, gt=0, validation_alias=AliasChoices("EMBEDDING_MAX_SEQ_LENGTH")
    )
    chunk_size: int = Field(default=900, validation_alias=AliasChoices("CHUNK_SIZE"))
    chunk_overlap: int = Field(default=150, validation_alias=AliasChoices("CHUNK_OVERLAP"))
    top_k: int = Field(default=4, validation_alias=AliasChoices("TOP_K"))
    retrieval_mode: str = Field(default="hybrid", validation_alias=AliasChoices("RETRIEVAL_MODE"))
    hybrid_alpha: float = Field(default=0.6, validation_alias=AliasChoices("HYBRID_ALPHA"))
    bm25_k1: float = Field(default=1.5, validation_alias=AliasChoices("BM25_K1"))
    bm25_b: float = Field(default=0.75, validation_alias=AliasChoices("BM25_B"))
    multimodal_enabled: bool = Field(
        default=True, validation_alias=AliasChoices("MULTIMODAL_ENABLED")
    )
    image_index_path: Path = Field(
        default=Path("data/processed/image_index.jsonl"),
        validation_alias=AliasChoices("IMAGE_INDEX_PATH"),
    )
    image_embedding_model: str = Field(
        default="OFA-Sys/chinese-clip-vit-base-patch16",
        validation_alias=AliasChoices("IMAGE_EMBEDDING_MODEL"),
    )
    image_top_k: int = Field(default=2, validation_alias=AliasChoices("IMAGE_TOP_K"))
    image_score_weight: float = Field(
        default=0.35, validation_alias=AliasChoices("IMAGE_SCORE_WEIGHT")
    )
    image_upload_max_bytes: int = Field(
        default=10 * 1024 * 1024,
        ge=1,
        validation_alias=AliasChoices("IMAGE_UPLOAD_MAX_BYTES"),
    )
    image_upload_allowed_types: str = Field(
        default="image/png,image/jpeg,image/webp,image/gif",
        validation_alias=AliasChoices("IMAGE_UPLOAD_ALLOWED_TYPES"),
    )
    reranker_enabled: bool = Field(default=False, validation_alias=AliasChoices("RERANKER_ENABLED"))
    bge_sparse_enabled: bool = Field(
        default=False, validation_alias=AliasChoices("BGE_SPARSE_ENABLED")
    )
    bge_sparse_model: str = Field(
        default="BAAI/bge-m3", validation_alias=AliasChoices("BGE_SPARSE_MODEL")
    )
    bound_hybrid_index_dir: Path | None = Field(
        default=None, validation_alias=AliasChoices("BOUND_HYBRID_INDEX_DIR")
    )
    reranker_provider: str = Field(
        default="huggingface",
        validation_alias=AliasChoices("RERANKER_PROVIDER"),
    )
    reranker_model: str = Field(
        default="BAAI/bge-reranker-v2-m3",
        validation_alias=AliasChoices("RERANKER_MODEL"),
    )
    # Rerank runs on the retrieval hot path; unset falls back to EMBEDDING_DEVICE so one
    # setting moves the whole local model stack off CPU.
    reranker_device: str = Field(default="", validation_alias=AliasChoices("RERANKER_DEVICE"))
    vision_primary_provider: str = Field(
        default="",
        validation_alias=AliasChoices("VISION_PRIMARY_PROVIDER", "VLM_PROVIDER"),
    )
    vision_primary_model: str = Field(
        default="",
        validation_alias=AliasChoices("VISION_PRIMARY_MODEL", "VLM_MODEL"),
    )
    vlm_enabled: bool = Field(default=False, validation_alias=AliasChoices("VLM_ENABLED"))
    vlm_base_url: str = Field(
        default="",
        validation_alias=AliasChoices("VLM_BASE_URL", "OPENAI_BASE_URL"),
    )
    vlm_max_tokens: int = Field(default=400, validation_alias=AliasChoices("VLM_MAX_TOKENS"))
    hyde_enabled: bool = Field(default=False, validation_alias=AliasChoices("HYDE_ENABLED"))
    # HyDE is high-frequency and only needs vocabulary, so it defaults to the fast role
    # rather than the primary one. Unset falls back to CHAT_FAST_MODEL, then CHAT_PRIMARY_MODEL.
    hyde_provider: str = Field(default="", validation_alias=AliasChoices("HYDE_PROVIDER"))
    hyde_model: str = Field(default="", validation_alias=AliasChoices("HYDE_MODEL"))
    graph_retrieval_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("GRAPH_RETRIEVAL_ENABLED"),
    )
    graph_community_algorithm: str = Field(
        default="louvain",
        validation_alias=AliasChoices("GRAPH_COMMUNITY_ALGORITHM"),
    )
    graph_retrieval_top_k: int = Field(
        default=5,
        ge=1,
        validation_alias=AliasChoices("GRAPH_RETRIEVAL_TOP_K"),
    )
    # Explicit opt-in to the offline v2 Measurement/Evidence graph. None preserves
    # the frozen legacy extraction_preview retrieval path (ADR-14).
    graph_v2_dir: Path | None = Field(default=None, validation_alias=AliasChoices("GRAPH_V2_DIR"))
    graph_entity_linking_enabled: bool = Field(
        default=False, validation_alias=AliasChoices("GRAPH_ENTITY_LINKING_ENABLED")
    )
    graph_entity_resolution_enabled: bool = Field(
        default=True, validation_alias=AliasChoices("GRAPH_ENTITY_RESOLUTION_ENABLED")
    )
    # Existing absolute local directory only; the graph adapter never downloads weights.
    graph_entity_model_path: Path | None = Field(
        default=None, validation_alias=AliasChoices("GRAPH_ENTITY_MODEL_PATH")
    )
    # Optional full FigureRecord JSONL, searched locally by the v2 sidecar. This
    # neither enables VLM calls nor changes the corpus, measurements or training.
    figure_evidence_path: Path | None = Field(
        default=None, validation_alias=AliasChoices("FIGURE_EVIDENCE_PATH")
    )
    # Immutable figure-description index; optional, separate from normal corpus indexes.
    figure_index_dir: Path | None = Field(
        default=None, validation_alias=AliasChoices("FIGURE_INDEX_DIR")
    )

    contextual_chunking_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("CONTEXTUAL_CHUNKING_ENABLED"),
    )

    self_rag_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("SELF_RAG_ENABLED"),
    )
    self_rag_max_reflections: int = Field(
        default=2,
        ge=1,
        validation_alias=AliasChoices("SELF_RAG_MAX_REFLECTIONS"),
    )
    crag_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("CRAG_ENABLED"),
    )
    crag_confidence_high: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        validation_alias=AliasChoices("CRAG_CONFIDENCE_HIGH"),
    )
    crag_confidence_low: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        validation_alias=AliasChoices("CRAG_CONFIDENCE_LOW"),
    )
    llm_judge_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("LLM_JUDGE_ENABLED"),
    )
    langsmith_tracing: bool = Field(
        default=False, validation_alias=AliasChoices("LANGSMITH_TRACING")
    )
    langsmith_api_key: str = Field(default="", validation_alias=AliasChoices("LANGSMITH_API_KEY"))
    langsmith_project: str = Field(
        default="sib-ckg", validation_alias=AliasChoices("LANGSMITH_PROJECT")
    )
    langsmith_endpoint: str = Field(
        default="https://api.smith.langchain.com",
        validation_alias=AliasChoices("LANGSMITH_ENDPOINT"),
    )
    mcp_enabled: bool = Field(default=False, validation_alias=AliasChoices("MCP_ENABLED"))
    mcp_config_path: Path = Field(
        default=Path("mcp_servers.json"),
        validation_alias=AliasChoices("MCP_CONFIG_PATH"),
    )
    mcp_fs_root: Path = Field(default=Path("data"), validation_alias=AliasChoices("MCP_FS_ROOT"))
    zhipu_api_key: str = Field(default="", validation_alias=AliasChoices("ZHIPU_API_KEY"))
    brave_api_key: str = Field(default="", validation_alias=AliasChoices("BRAVE_API_KEY"))
    no_evidence_policy: str = Field(
        default="external_fallback",
        validation_alias=AliasChoices("NO_EVIDENCE_POLICY"),
    )
    allow_ungrounded_answer: bool = Field(
        default=False,
        validation_alias=AliasChoices("ALLOW_UNGROUNDED_ANSWER"),
    )
    mcp_pre_answer_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("MCP_PRE_ANSWER_ENABLED"),
    )
    min_local_evidence_docs: int = Field(
        default=1,
        ge=1,
        validation_alias=AliasChoices("MIN_LOCAL_EVIDENCE_DOCS"),
    )
    min_external_evidence_items: int = Field(
        default=1,
        ge=1,
        validation_alias=AliasChoices("MIN_EXTERNAL_EVIDENCE_ITEMS"),
    )

    mysql_host: str = Field(default="127.0.0.1", validation_alias=AliasChoices("MYSQL_HOST"))
    mysql_port: int = Field(default=3306, validation_alias=AliasChoices("MYSQL_PORT"))
    mysql_user: str = Field(default="root", validation_alias=AliasChoices("MYSQL_USER"))
    mysql_pass: str = Field(default="", validation_alias=AliasChoices("MYSQL_PASS"))
    mysql_db: str = Field(default="sib_ckg_experiments", validation_alias=AliasChoices("MYSQL_DB"))

    memory_enabled: bool = Field(default=False, validation_alias=AliasChoices("MEMORY_ENABLED"))
    memory_max_long_term: int = Field(
        default=50,
        validation_alias=AliasChoices("MEMORY_MAX_LONG_TERM"),
    )

    def resolve_embedding_text_provider(self) -> str:
        return (self.embedding_text_provider or "huggingface").strip().lower()

    def resolve_mineru_output_dir(self) -> Path:
        output_dir = Path(self.mineru_output_dir)
        if output_dir.is_absolute():
            return output_dir
        return self.project_root / output_dir

    def resolve_embedding_text_model(self) -> str:
        return (self.embedding_text_model or self.embedding_model).strip()

    def resolve_embedding_image_provider(self) -> str:
        return (self.embedding_image_provider or "huggingface").strip().lower()

    def resolve_embedding_image_model(self) -> str:
        return (self.embedding_image_model or self.image_embedding_model).strip()

    def resolve_reranker_provider(self) -> str:
        return (self.reranker_provider or "huggingface").strip().lower()

    def resolve_reranker_device(self) -> str:
        """RERANKER_DEVICE wins, otherwise follow the embedding device."""
        return (self.reranker_device or self.embedding_device or "").strip()

    def resolve_vision_primary_provider(self) -> str:
        return (self.vision_primary_provider or "").strip().lower()

    def resolve_vision_primary_model(self) -> str:
        return (self.vision_primary_model or "").strip()

    def resolve_vlm_provider(self) -> str:
        return (self.vision_primary_provider or "").strip().lower()

    def resolve_vlm_model(self) -> str:
        return (self.vision_primary_model or "").strip()

    def resolve_image_upload_allowed_types(self) -> set[str]:
        return {
            item.strip().lower()
            for item in self.image_upload_allowed_types.split(",")
            if item.strip()
        }
