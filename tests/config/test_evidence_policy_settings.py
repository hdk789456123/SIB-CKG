from __future__ import annotations

from backend.config.settings import AppSettings


def test_evidence_policy_settings_have_safe_defaults(monkeypatch) -> None:
    for key in (
        "NO_EVIDENCE_POLICY",
        "ALLOW_UNGROUNDED_ANSWER",
        "MCP_PRE_ANSWER_ENABLED",
        "MIN_LOCAL_EVIDENCE_DOCS",
        "MIN_EXTERNAL_EVIDENCE_ITEMS",
    ):
        monkeypatch.delenv(key, raising=False)

    settings = AppSettings(_env_file=None)

    assert settings.no_evidence_policy == "external_fallback"
    assert settings.allow_ungrounded_answer is False
    assert settings.mcp_pre_answer_enabled is True
    assert settings.min_local_evidence_docs == 1
    assert settings.min_external_evidence_items == 1


def test_evidence_policy_settings_can_be_overridden(monkeypatch) -> None:
    monkeypatch.setenv("NO_EVIDENCE_POLICY", "answer_with_warning")
    monkeypatch.setenv("ALLOW_UNGROUNDED_ANSWER", "true")
    monkeypatch.setenv("MCP_PRE_ANSWER_ENABLED", "false")
    monkeypatch.setenv("MIN_LOCAL_EVIDENCE_DOCS", "2")
    monkeypatch.setenv("MIN_EXTERNAL_EVIDENCE_ITEMS", "3")

    settings = AppSettings(_env_file=None)

    assert settings.no_evidence_policy == "answer_with_warning"
    assert settings.allow_ungrounded_answer is True
    assert settings.mcp_pre_answer_enabled is False
    assert settings.min_local_evidence_docs == 2
    assert settings.min_external_evidence_items == 3
