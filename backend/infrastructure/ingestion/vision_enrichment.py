from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from typing import Any, cast

_CHEMICAL_SPACING_RE = re.compile(r"\b(?:[A-Z][a-z]?|\d)(?:\s+(?:[A-Z][a-z]?|\d))+\b")


def _merge_spaced_chemical_tokens(match: re.Match[str]) -> str:
    tokens = match.group(0).split()
    return "".join(tokens)


def postprocess_ocr_text(text: str) -> str:
    cleaned = text.replace("−", "-").replace("–", "-")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = _CHEMICAL_SPACING_RE.sub(_merge_spaced_chemical_tokens, cleaned)
    cleaned = re.sub(r"\bm\s*A\s*h\b", "mAh", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bg\s*-\s*1\b", "g-1", cleaned, flags=re.IGNORECASE)
    return cleaned[:500]


def ocr_image(image_path: Path) -> str:
    try:
        import easyocr

        if not hasattr(ocr_image, "_reader"):
            ocr_image._reader = easyocr.Reader(["en", "ch_sim"], gpu=False)  # type: ignore[attr-defined]
        values = ocr_image._reader.readtext(str(image_path), detail=0)  # type: ignore[attr-defined]
        return postprocess_ocr_text(" ".join(str(value).strip() for value in values if str(value).strip()))
    except Exception:
        return ""


def _resolve_vlm_provider(settings: Any) -> str:
    resolver = getattr(settings, "resolve_vlm_provider", None)
    if callable(resolver):
        return str(resolver()).strip().lower()
    return str(getattr(settings, "vision_primary_provider", getattr(settings, "vlm_provider", ""))).strip().lower()


def _resolve_vlm_model(settings: Any) -> str:
    resolver = getattr(settings, "resolve_vlm_model", None)
    if callable(resolver):
        return str(resolver()).strip()
    return str(getattr(settings, "vision_primary_model", getattr(settings, "vlm_model", ""))).strip()


def describe_image_vlm(image_path: Path, settings: Any, caption: str = "") -> dict[str, Any] | None:
    if not getattr(settings, "vlm_enabled", False):
        return None
    provider = _resolve_vlm_provider(settings)
    model = _resolve_vlm_model(settings)
    if provider in {"", "none"} or not model:
        return None

    from langchain.chat_models import init_chat_model

    payload: list[dict[str, Any]] = [
        {"type": "text", "text": f"Figure caption: {caption}"},
        {
            "type": "image_url",
            "image_url": {
                "url": "data:image/png;base64," + base64.b64encode(image_path.read_bytes()).decode("utf-8")
            },
        },
    ]
    extra_kwargs: dict[str, Any] = {}
    if provider == "openai":
        extra_kwargs = {
            "api_key": getattr(settings, "openai_api_key", ""),
            "base_url": getattr(settings, "vlm_base_url", ""),
        }

    llm = init_chat_model(
        model=model,
        model_provider=provider,
        temperature=0,
        max_tokens=int(getattr(settings, "vlm_max_tokens", 400)),
        **extra_kwargs,
    )
    messages: list[Any] = [
        ("system", "Return strict JSON with figure_type, description, key_values."),
        ("human", cast(Any, payload)),
    ]
    response = llm.invoke(
        messages
    )
    text = getattr(response, "content", response)
    if isinstance(text, list):
        text = "".join(part.get("text", "") for part in text if isinstance(part, dict))
    try:
        result = json.loads(str(text).strip())
    except Exception:
        return {"figure_type": "other", "description": str(text).strip()[:300], "key_values": []}
    if not isinstance(result, dict):
        return None
    result.setdefault("figure_type", "other")
    result.setdefault("description", "")
    result.setdefault("key_values", [])
    return result
