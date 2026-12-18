from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from backend.infrastructure.retrieval.tokenization import tokenize
from backend.infrastructure.tools.cypher_guard import CypherRejected, guard_cypher
from backend.infrastructure.tools.query_templates import TEMPLATES, render_parameters
from backend.infrastructure.tools.text2cypher import Text2Cypher
from backend.workflows.research.nodes.rewrite import make_rewrite_node, needs_rewrite

# ── Cypher guard ──────────────────────────────────────────────────────────────

GOOD = "MATCH (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement) WHERE x.value > 150 RETURN m.label, x.value"


def test_guard_injects_limit_and_accepts_read_query() -> None:
    guarded = guard_cypher(GOOD)
    assert guarded.cypher.endswith("LIMIT 200") and guarded.limit == 200


def test_guard_caps_large_limit_and_keeps_small_one() -> None:
    assert guard_cypher(GOOD + " LIMIT 100000").cypher.endswith("LIMIT 200")
    assert guard_cypher(GOOD + " LIMIT 5;").limit == 5


def test_guard_allows_keywords_inside_string_literals() -> None:
    guard_cypher("MATCH (m:Material) WHERE m.label = 'CREATE; DELETE' RETURN m")


@pytest.mark.parametrize(
    ("query", "reason"),
    [
        ("MATCH (m:Material) DETACH DELETE m", "write"),
        ("CREATE (m:Material {material_id: 'x'}) RETURN m", "write"),
        ("MATCH (m:Material) SET m.family = 'x' RETURN m", "write"),
        ("MATCH (m:Material) MERGE (n:Material {material_id:'y'}) RETURN m", "write"),
        ("LOAD CSV FROM 'file:///etc/passwd' AS row RETURN row", "write"),
        ("CALL dbms.security.listUsers() YIELD username RETURN username", "procedure"),
        ("CALL apoc.cypher.runWrite('CREATE (n)', {}) YIELD value RETURN value", "procedure"),
        ("MATCH (m:Material) RETURN m; MATCH (n) DETACH DELETE n", "write|single statement"),
        ("MATCH (m:Material) RETURN m // ; DROP", "comments"),
        ("MATCH (u:User) RETURN u", "unknown node label"),
        ("MATCH (m:Material)-[:OWNS]->(x) RETURN x", "unknown relationship"),
        ("MATCH (m:Material) WITH m", "RETURN"),
        ("MATCH (m:Material) RETURN m LIMIT $n", "literal"),
        ("", "empty"),
    ],
)
def test_guard_rejects_unsafe_queries(query: str, reason: str) -> None:
    with pytest.raises(CypherRejected, match=reason):
        guard_cypher(query)


def test_guard_allows_schema_procedures() -> None:
    guard_cypher("CALL db.labels() YIELD label RETURN label")


def test_all_templates_pass_the_guard_and_render_parameters() -> None:
    for template in TEMPLATES.values():
        guard_cypher(template.cypher, trusted_parameters=True)
    params = render_parameters("top_materials", property="specific_capacity")
    assert params == {
        "property": "specific_capacity", "family": None, "min_cycles": None, "limit": 20,
        "c_rate": None, "current_density_mA_g": None, "voltage_low_V": None,
        "voltage_high_V": None, "cycle_number": None, "structure_type": None,
    }
    constrained = render_parameters("top_materials", property="specific_capacity", c_rate=1.0,
                                    voltage_high_V=4.3, cycle_number=100, structure_type="O3")
    assert constrained["c_rate"] == 1.0 and constrained["voltage_high_V"] == 4.3
    assert constrained["cycle_number"] == 100 and constrained["structure_type"] == "O3"
    assert render_parameters("top_materials", property="x", limit=10_000)["limit"] == 200
    with pytest.raises(KeyError):
        render_parameters("top_materials", bogus=1)


# ── Text2Cypher ───────────────────────────────────────────────────────────────


class _Backend:
    def __init__(self, drafts: list[object]) -> None:
        self.drafts = list(drafts)
        self.prompts: list[str] = []

    async def complete(self, messages: list[dict[str, str]]) -> tuple[str, dict[str, int]]:
        self.prompts.append(messages[-1]["content"])
        return json.dumps({"cypher": self.drafts.pop(0)}), {}


class _Reader:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def read(self, cypher: str, parameters: dict[str, Any] | None = None, *, timeout_s: float = 10.0) -> list[dict[str, Any]]:
        self.queries.append(cypher)
        return [{"material": "NVP", "value": 117.0}]


def test_text2cypher_repairs_rejected_draft() -> None:
    backend = _Backend(["MATCH (m:Material) DETACH DELETE m", GOOD])
    reader = _Reader()
    result = asyncio.run(Text2Cypher(backend, reader).run("best capacities?"))
    assert result.status == "ok" and result.attempts == 2
    assert result.rows == [{"material": "NVP", "value": 117.0}]
    assert "safety guard" in backend.prompts[-1]
    assert reader.queries == [guard_cypher(GOOD).cypher]  # the unsafe draft never reached the DB


def test_text2cypher_unanswerable_and_exhausted() -> None:
    assert asyncio.run(Text2Cypher(_Backend([None]), _Reader()).run("weather?")).status == "unanswerable"
    bad = "MATCH (u:User) RETURN u"
    result = asyncio.run(Text2Cypher(_Backend([bad, bad]), _Reader()).run("users?"))
    assert result.status == "rejected" and len(result.errors) == 2


class _RawBackend:
    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.messages: list[list[dict[str, str]]] = []

    async def complete(self, messages):
        self.messages.append(messages)
        return self.replies.pop(0), {}


@pytest.mark.parametrize("reply", [
    '[{"value": 95}]', 'not JSON', '{}', '{"value": 95}', '{"cypher": ""}',
    '{"cypher": "  "}', '{"cypher": false}', '{"cypher": 42}', '{"cypher": []}',
])
def test_text2cypher_invalid_output_is_not_refusal_and_returns_after_one_attempt(reply):
    # C1 restores call_json's internal object retries; valid objects are not retried.
    object_reply = reply.strip().startswith("{")
    expected_calls = 1 if object_reply else 3
    backend, reader = _RawBackend([reply] * expected_calls), _Reader()
    result = asyncio.run(Text2Cypher(backend, reader).run("capacity?"))
    assert result.status == "invalid_output" and result.attempts == 1
    assert len(backend.messages) == expected_calls and reader.queries == []
    assert len(result.errors) == 1 and "invalid_output" in result.errors[0]
    if expected_calls == 3:
        assert backend.messages[-1][-1]["content"] == "Return one valid JSON object only."


def test_text2cypher_repairs_array_on_second_api_within_first_logical_attempt():
    backend, reader = _RawBackend(['[{"value": 95}]', json.dumps({"cypher": GOOD})]), _Reader()
    result = asyncio.run(Text2Cypher(backend, reader).run("capacity?"))
    assert result.status == "ok" and result.attempts == 1
    assert len(backend.messages) == 2 and len(reader.queries) == 1
    assert result.errors == []
    assert backend.messages[-1][-1]["content"] == "Return one valid JSON object only."


def test_text2cypher_explicit_null_is_one_attempt_without_db_read():
    backend, reader = _RawBackend(['{"cypher": null}']), _Reader()
    result = asyncio.run(Text2Cypher(backend, reader).run("unanswerable?"))
    assert result.status == "unanswerable" and result.attempts == 1
    assert result.errors == [] and result.cypher is None and reader.queries == []


def test_text2cypher_c1_prompt_and_schema_restore_original_hash():
    import hashlib

    from backend.infrastructure.graph.ontology import schema_description
    from backend.infrastructure.tools.text2cypher import FEW_SHOT, SYSTEM_PROMPT

    assert "mentions (list of strings)" not in schema_description()
    assert "any(t IN coalesce(m.mentions" not in FEW_SHOT
    assert "Never pass m.mentions" not in SYSTEM_PROMPT
    assert "Do not execute queries or return data rows or arrays" not in SYSTEM_PROMPT
    assert hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest() == (
        "339b69ea300d34fd3d90e2d478b15c43603aecd483e2410283f32c944f312f28"
    )


def test_graph_tool_reports_invalid_output_degradation_without_changing_fallback():
    from backend.infrastructure.diagnostics import capture_degradations
    from backend.infrastructure.tools.graph_tool import GraphQueryTool

    reader = _Reader()
    component = Text2Cypher(_RawBackend(['[]', '[]', '[]']), reader)
    with capture_degradations() as events:
        GraphQueryTool(component, reader).query("Which materials have the highest capacity?")
    assert {"component": "text2cypher", "code": "invalid_output", "error_type": None} in events


def test_call_json_defaults_and_custom_feedback_are_preserved():
    from backend.infrastructure.ingestion.llm_extraction.client import call_json

    for kwargs, feedback in [({}, "Return one valid JSON object only."),
                             ({"retry_feedback": "Return only the allowed object."}, "Return only the allowed object.")]:
        backend = _RawBackend(['[]', '{"ok": true}'])
        result, _, _ = asyncio.run(call_json(backend, "system", "question", **kwargs))
        assert result == {"ok": True}
        assert backend.messages[-1][-1]["content"] == feedback


def test_call_json_zero_retries_does_not_hide_transport_invocations():
    from backend.infrastructure.ingestion.llm_extraction.client import call_json

    class Broken:
        calls = 0

        async def complete(self, _messages):
            self.calls += 1
            raise OSError("connection unavailable")

    backend = Broken()
    with pytest.raises(OSError):
        asyncio.run(call_json(backend, "system", "question", max_retries=0))
    assert backend.calls == 1


# ── tokenizer ─────────────────────────────────────────────────────────────────


def test_tokenizer_indexes_chinese_and_bridges_formula_spellings() -> None:
    chinese = tokenize("层状氧化物正极的循环稳定性")
    assert "正极" in chinese and "循环" in chinese
    fraction, decimal = tokenize("Na2/3Ni1/3Mn2/3O2"), tokenize("Na0.67Ni0.33Mn0.67O2")
    shared = {t for t in fraction if t.startswith("chem:")} & {t for t in decimal if t.startswith("chem:")}
    assert shared


def test_bm25_finds_document_from_chinese_and_alternate_formula_query() -> None:
    from langchain_core.documents import Document

    from backend.infrastructure.retrieval.text_index import _BM25Index

    docs = [
        Document(page_content="P2型层状氧化物 Na2/3Ni1/3Mn2/3O2 的循环稳定性"),
        Document(page_content="NASICON Na3V2(PO4)3 rate capability"),
    ]
    index = _BM25Index(docs, k1=1.5, b=0.75)
    assert index.search("层状氧化物循环", top_k=1)[0] is docs[0]
    assert index.search("Na0.67Ni0.33Mn0.67O2", top_k=1)[0] is docs[0]


# ── independent judge ─────────────────────────────────────────────────────────


def test_judge_can_use_a_different_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.config.settings import AppSettings
    from backend.infrastructure.ai.chat_models import ChatModelRegistry, ChatRole

    monkeypatch.delenv("CHAT_JUDGE_BASE_URL", raising=False)
    values = {
        "CHAT_PRIMARY_PROVIDER": "openai", "CHAT_PRIMARY_MODEL": "qwen-plus",
        "CHAT_JUDGE_MODEL": "deepseek-v3", "OPENAI_BASE_URL": "https://a.example/v1",
    }
    settings = AppSettings(_env_file=None, **values)
    registry = ChatModelRegistry(settings)
    assert registry._resolve(ChatRole.JUDGE).kwargs["base_url"] == "https://a.example/v1"
    assert registry.judge_is_independent()  # different model
    monkeypatch.setenv("CHAT_JUDGE_BASE_URL", "https://b.example/v1")
    # Settings capture the environment at startup. Reloading applies a new endpoint.
    assert registry._resolve(ChatRole.JUDGE).kwargs["base_url"] == "https://a.example/v1"
    registry = ChatModelRegistry(AppSettings(_env_file=None, **values))
    assert registry._resolve(ChatRole.JUDGE).kwargs["base_url"] == "https://b.example/v1"
    assert registry._resolve(ChatRole.PRIMARY).kwargs["base_url"] == "https://a.example/v1"


# ── corrective retrieval ──────────────────────────────────────────────────────


class _Rewriter:
    def __init__(self, answers: list[str]) -> None:
        self.answers = list(answers)

    def rewrite(self, *, query: str, previous_queries: list[str]) -> str:
        return self.answers.pop(0)


def test_needs_rewrite_respects_status_and_budget() -> None:
    insufficient = {"evidence_policy": {"local_evidence_status": "insufficient"}}
    assert needs_rewrite(insufficient, max_attempts=2)  # type: ignore[arg-type]
    assert not needs_rewrite({**insufficient, "rewritten_queries": ["a", "b"]}, max_attempts=2)  # type: ignore[arg-type]
    assert not needs_rewrite({"evidence_policy": {"local_evidence_status": "sufficient"}}, max_attempts=2)  # type: ignore[arg-type]


def test_rewrite_node_records_history_and_avoids_repeats() -> None:
    node = make_rewrite_node(_Rewriter(["NVP rate capability sodium vanadium phosphate", ""]))
    first = node({"query": "NVP 倍率性能", "traces": []})  # type: ignore[arg-type]
    assert first["retrieval_query"] == "NVP rate capability sodium vanadium phosphate"
    second = node({"query": "NVP 倍率性能", "rewritten_queries": first["rewritten_queries"], "traces": []})  # type: ignore[arg-type]
    assert second["retrieval_query"] == "NVP 倍率性能 sodium-ion cathode"  # empty rewrite -> fallback
    assert len(second["rewritten_queries"]) == 2
