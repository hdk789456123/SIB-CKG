"""Extraction runtime configuration (plan v2, R2 / ADR-7: per-role model and endpoint).

Kept separate from ``backend/config/settings.py`` so the extractor can be configured and
pointed at a different endpoint (Bailian API now, local vLLM in R7) without touching the
chat-serving configuration. Unset ``EXTRACTION_*`` values fall back to the chat settings.
"""

from __future__ import annotations

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ExtractionSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    base_url: str = Field(
        default="", validation_alias=AliasChoices("EXTRACTION_BASE_URL", "OPENAI_BASE_URL")
    )
    api_key: str = Field(
        default="", validation_alias=AliasChoices("EXTRACTION_API_KEY", "OPENAI_API_KEY")
    )
    model: str = Field(
        default="qwen-plus", validation_alias=AliasChoices("EXTRACTION_MODEL", "CHAT_PRIMARY_MODEL")
    )
    prompt_version: str = Field(default="extract_v1", validation_alias="EXTRACTION_PROMPT_VERSION")
    concurrency: int = Field(default=8, validation_alias="EXTRACTION_CONCURRENCY")
    max_retries: int = Field(default=2, validation_alias="EXTRACTION_MAX_RETRIES")
    request_timeout_s: float = Field(default=120.0, validation_alias="EXTRACTION_TIMEOUT_S")
    temperature: float = Field(default=0.0, validation_alias="EXTRACTION_TEMPERATURE")
    max_output_tokens: int = Field(default=4096, validation_alias="EXTRACTION_MAX_OUTPUT_TOKENS")
    # Qwen3 hybrid-thinking models: thinking off for deterministic JSON extraction.
    disable_thinking: bool = Field(default=True, validation_alias="EXTRACTION_DISABLE_THINKING")
    # Optional prices (CNY per 1M tokens) for the cost ledger; 0 = report tokens only.
    price_input_per_mtok: float = Field(default=0.0, validation_alias="EXTRACTION_PRICE_IN_PER_MTOK")
    price_output_per_mtok: float = Field(default=0.0, validation_alias="EXTRACTION_PRICE_OUT_PER_MTOK")
    batch_char_budget: int = Field(default=6000, validation_alias="EXTRACTION_BATCH_CHARS")
    cache_path: str = Field(
        default="data/processed/llm_extraction/cache.sqlite3", validation_alias="EXTRACTION_CACHE_PATH"
    )
