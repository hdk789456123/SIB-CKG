"""Text and observed usage from text-generation responses, without provider guesses."""

from __future__ import annotations

from backend.infrastructure.ai.model_usage import response_total_tokens as response_total_tokens


def response_text(reply) -> str:
    content = getattr(reply, "content", None)
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        raise ValueError("unsupported generation content")
    text = []
    for block in content:
        if isinstance(block, str):
            text.append(block)
        elif isinstance(block, dict) and block.get("type") in {"text", "output_text"}:
            if not isinstance(block.get("text"), str):
                raise ValueError("invalid text response block")
            text.append(block["text"])
        elif isinstance(block, dict) and block.get("type") in {"reasoning", "thinking"}:
            continue
        else:
            raise ValueError("unsupported generation content block")
    return "".join(text)
