from __future__ import annotations


def should_run_mcp(*, mcp_enabled: bool, retrieval_focus: list[str]) -> bool:
    if not mcp_enabled:
        return False
    return any(item in {"web", "external", "mcp"} for item in retrieval_focus)
