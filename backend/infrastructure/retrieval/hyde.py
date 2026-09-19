from __future__ import annotations

from typing import Any

from langchain.chat_models import init_chat_model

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

    provider = settings.chat_primary_provider.strip().lower()
    model = settings.chat_primary_model.strip()
    if not provider or provider == "none" or not model:
        return query

    kwargs: dict[str, Any] = {"temperature": 0.3, "max_tokens": 120}
    if provider == "openai":
        if not settings.openai_api_key:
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
        expanded = _response_text(llm.invoke(prompt))
    except Exception:
        return query

    return expanded or query
