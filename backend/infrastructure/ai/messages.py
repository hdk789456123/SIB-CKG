from __future__ import annotations

from collections.abc import Iterable, Mapping

from langchain.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.messages import BaseMessage


def history_to_messages(
    history: Iterable[Mapping[str, str]],
    *,
    system_prompt: str | None = None,
) -> list[BaseMessage]:
    messages: list[BaseMessage] = []
    if system_prompt:
        messages.append(SystemMessage(content=system_prompt))

    for item in history:
        role = item.get("role", "user").strip().lower()
        content = item.get("content", "")
        if role in {"assistant", "ai"}:
            messages.append(AIMessage(content=content))
        elif role == "system":
            messages.append(SystemMessage(content=content))
        else:
            messages.append(HumanMessage(content=content))
    return messages
