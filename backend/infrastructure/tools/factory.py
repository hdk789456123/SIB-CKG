"""Assemble the optional plan-v2 workflow tools from configuration.

Every builder returns ``None`` instead of raising when its feature is off or its
dependency is unavailable (no Neo4j password, driver missing, database down), so a
misconfigured optional feature degrades to the original workflow instead of breaking the
API at startup.
"""

from __future__ import annotations

import logging
from typing import Any

from backend.config.settings import AppSettings
from backend.config.v2_features import V2FeatureSettings
from backend.infrastructure.ai.chat_models import ChatModelRegistry, ChatRole
from backend.infrastructure.graph.kg_store import Neo4jGraphStore
from backend.infrastructure.ingestion.llm_extraction.client import OpenAICompatibleBackend
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
from backend.infrastructure.tools.graph_tool import GraphQueryTool
from backend.infrastructure.tools.text2cypher import Text2Cypher
from backend.workflows.research.nodes.rewrite import LLMQueryRewriter

logger = logging.getLogger(__name__)


def build_query_rewriter(
    features: V2FeatureSettings, registry: ChatModelRegistry
) -> LLMQueryRewriter | None:
    if not features.corrective_retrieval_enabled or features.max_rewrites < 1:
        return None
    if not registry.is_configured(ChatRole.FAST):
        logger.warning("CORRECTIVE_RETRIEVAL_ENABLED but no FAST chat model configured; disabled")
        return None
    return LLMQueryRewriter(registry.get(ChatRole.FAST, max_tokens=256, disable_thinking=True))


def build_graph_query_tool(
    features: V2FeatureSettings,
    settings: AppSettings,
    *,
    reader: Any | None = None,
    row_validator=None,
) -> GraphQueryTool | None:
    """``reader`` is injectable for tests; production connects to Neo4j and pings it."""
    if not features.graph_query_enabled:
        return None
    try:
        if reader is None:
            if not features.neo4j_password:
                logger.warning("GRAPH_QUERY_ENABLED but NEO4J_PASSWORD is empty; disabled")
                return None
            store = Neo4jGraphStore(
                features.neo4j_uri, features.neo4j_user, features.neo4j_password
            )
            try:
                store.read(
                    "RETURN 1 AS ok", timeout_s=5.0
                )  # fail fast at startup, not on first question
            except Exception:
                store.close()
                raise
            reader = store
        text2cypher = None
        if (
            features.graph_query_text2cypher
            and settings.openai_api_key
            and settings.chat_primary_model
        ):
            llm = ExtractionSettings(
                _env_file=None,  # type: ignore[call-arg]
                base_url=settings.openai_base_url,
                api_key=settings.openai_api_key,
                model=settings.chat_primary_model,
            )
            text2cypher = Text2Cypher(
                OpenAICompatibleBackend(
                    llm, usage_component="text2cypher", request_scoped_client=True
                ),
                reader,
                row_validator=row_validator,
            )
        return GraphQueryTool(text2cypher, reader)
    except Exception:  # noqa: BLE001 - optional feature must never break startup
        logger.exception("Graph query tool unavailable; continuing without it")
        return None
