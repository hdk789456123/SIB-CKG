from __future__ import annotations

from typing import Any

from langchain.chat_models import init_chat_model

from backend.domain.query_intent import is_quantitative_query
from backend.infrastructure.ai.model_usage import invoke_observed
from backend.infrastructure.diagnostics import report_degradation
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings


def _response_text(response: object) -> str:
    if isinstance(response, str):
        return response.strip()

    content = getattr(response, "content", "")
    if isinstance(content, str):
        return content.strip()
    return ""


def expand_query_with_hyde(query: str, settings: RetrievalRuntimeSettings) -> str:
    if not settings.hyde_enabled:
        return query
    if is_quantitative_query(query):
        # A hypothetical answer would inject invented numbers into the query vector.
        return query

    provider = (settings.hyde_provider or settings.chat_primary_provider).strip().lower()
    model = (settings.hyde_model or settings.chat_primary_model).strip()
    if not provider or provider == "none" or not model:
        report_degradation("hyde", "model_not_configured")
        return query

    kwargs: dict[str, Any] = {"temperature": 0.3, "max_tokens": 120}
    if provider == "openai":
        max_retries = getattr(settings, "chat_sdk_max_retries", None)
        if max_retries is not None:
            kwargs["max_retries"] = max_retries
        if not settings.openai_api_key:
            report_degradation("hyde", "credential_missing")
            return query
        kwargs["api_key"] = settings.openai_api_key
        if settings.openai_base_url:
            kwargs["base_url"] = settings.openai_base_url

    prompt = (
        "You are a sodium-ion battery materials assistant. "
        "Write a brief technical hypothesis answer (<= 80 words) to help retrieval.\n\n"
        f"Question: {query}"
    )

    try:
        llm = init_chat_model(model=model, model_provider=provider, **kwargs)
        expanded = _response_text(invoke_observed(llm, prompt, component="hyde", model_name=model))
    except Exception as error:
        report_degradation("hyde", "generation_failed", error)
        return query

    if not expanded:
        report_degradation("hyde", "empty_generation")
    return expanded or query
