"""Feature switches for the plan-v2 workflow extensions (all default off).

Separate from ``AppSettings`` so enabling or disabling them never touches the core
settings; read from the environment / ``.env``.
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class V2FeatureSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    corrective_retrieval_enabled: bool = Field(default=False, validation_alias="CORRECTIVE_RETRIEVAL_ENABLED")
    answer_retry_enabled: bool = Field(default=False, validation_alias="ANSWER_RETRY_ENABLED")
    max_rewrites: int = Field(default=2, ge=0, le=5, validation_alias="MAX_QUERY_REWRITES")
    graph_query_enabled: bool = Field(default=False, validation_alias="GRAPH_QUERY_ENABLED")
    graph_query_text2cypher: bool = Field(default=True, validation_alias="GRAPH_QUERY_TEXT2CYPHER")
    neo4j_uri: str = Field(default="bolt://localhost:7687", validation_alias="NEO4J_URI")
    neo4j_user: str = Field(default="neo4j", validation_alias="NEO4J_USER")
    neo4j_password: str = Field(default="", validation_alias="NEO4J_PASSWORD")
