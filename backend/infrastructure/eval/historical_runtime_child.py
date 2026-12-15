"""Standalone old-code worker; import only frozen backend after setting its source path.

This module must not import the current backend. Dense storage, reranker inference and
model transport cross a narrow JSON channel to the controlled parent. The native v0.5
workflow/retrieval/fusion/verification source files are never rewritten.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sys
from pathlib import Path

MAX_FRAME = 16 * 1024 * 1024


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def publication_relation_observer(original, publications):
    """Observe real graph endpoints only for relation lines visible in native top-30 context."""

    def observe(lines, seen, graph, source, target, relation):
        before = len(lines)
        original(lines, seen, graph, source, target, relation)
        if len(lines) <= before or before >= 30:
            return
        for identity in (source, target):
            node = graph.nodes[identity]
            label = node.get("label")
            if (
                node.get("type") == "source"
                and isinstance(label, str)
                and re.fullmatch(r"P\d+", label)
            ):
                publications.add(label)

    return observe


def main():
    source, inputs = [Path(value).resolve() for value in sys.argv[1:]]
    wire = sys.stdout
    sys.stdout = sys.stderr
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(source))
    events, model_events, retrievals, prompts = [], [], [], []
    graph_publications, graph_bindings = set(), {}
    sequence = 0
    allowed = set()

    def send(value):
        text = json.dumps(value, ensure_ascii=False, allow_nan=False)
        if len(text.encode()) > MAX_FRAME:
            raise ValueError("historical frame too large")
        wire.write(text + chr(10))
        wire.flush()

    def receive():
        text = sys.stdin.buffer.readline(MAX_FRAME + 1)
        if not text or len(text) > MAX_FRAME or not text.endswith(bytes([10])):
            raise RuntimeError("historical transport closed or oversized")
        return json.loads(text)

    def audit(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            events.append({"component": "worker", "code": "network_forbidden"})
            raise RuntimeError("historical worker forbids network")

    sys.addaudithook(audit)

    class Warnings(logging.Handler):
        def emit(self, record):
            if record.name.startswith("backend.") and record.levelno >= logging.WARNING:
                events.append({"component": record.name, "code": "native_warning"})

    logging.getLogger().addHandler(Warnings())

    def rpc(operation, payload):
        nonlocal sequence
        sequence += 1
        send(
            {
                "type": "rpc",
                "sequence": sequence,
                "operation": operation,
                "payload": payload,
                "diagnostics": events[-256:],
            }
        )
        response = receive()
        if response.get("sequence") != sequence or response.get("type") != "rpc_result":
            raise RuntimeError("historical RPC sequence mismatch")
        if response.get("ok") is not True:
            events.append({"component": operation, "code": "remote_dependency_failed"})
            raise RuntimeError("historical remote dependency failed")
        return response["value"]

    config = receive()
    if config.get("type") != "configure":
        raise ValueError("historical worker requires explicit configuration")
    import langchain.chat_models

    def forbid_model(*args, **kwargs):
        events.append({"component": "worker", "code": "local_model_constructor_forbidden"})
        raise RuntimeError("historical models must use the explicit parent transport")

    langchain.chat_models.init_chat_model = forbid_model
    from langchain_core.documents import Document
    from langchain_core.messages import AIMessage, HumanMessage, messages_to_dict

    from backend.application.research_chat.dto import ResearchChatRequest
    from backend.config.settings import AppSettings
    from backend.infrastructure.graph import retrieval as native_graph
    from backend.infrastructure.research.answering import AnswerService
    from backend.infrastructure.research.planning import PlannerService
    from backend.infrastructure.research.retrieval import RetrievalService
    from backend.infrastructure.research.verification import (
        RegistryJudgeAdapter,
        RegistrySelfRAGAdapter,
        VerificationService,
    )
    from backend.infrastructure.retrieval import dense, rerank
    from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
    from backend.infrastructure.verification.runtime import VerificationRuntimeSettings
    from backend.workflows.research.graph import ResearchWorkflow
    from backend.workflows.research.policies.evidence import EvidencePolicySettings

    class Settings(AppSettings):
        @classmethod
        def settings_customise_sources(
            cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings
        ):
            return (init_settings,)

    settings = Settings(
        _env_file=None, project_root=source, processed_dir=inputs, **config["settings"]
    )

    def origins():
        result = {}
        for name, module in list(sys.modules.items()):
            filename = getattr(module, "__file__", None)
            if (name == "backend" or name.startswith("backend.")) and filename:
                path = Path(filename).resolve()
                if not path.is_relative_to(source):
                    raise RuntimeError("current backend leaked into historical worker")
                result[name] = {
                    "relative_path": str(path.relative_to(source)),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
        return result

    def bindings(documents, section):
        values = []
        for number, document in enumerate(documents, 1):
            paper = document.metadata.get("paper_id")
            if isinstance(paper, str) and re.fullmatch(r"P\d+", paper):
                allowed.add(paper)
                values.append(
                    {
                        "evidence_section": section,
                        "evidence_number": number,
                        "publication_marker": "[[paper:" + paper + "]]",
                        "content_sha256": hashlib.sha256(
                            document.page_content.encode()
                        ).hexdigest(),
                    }
                )
        return values

    def citation_message(values):
        return HumanMessage(
            content=config["citation_instruction"]
            + chr(10).join("[[paper:" + paper + "]]" for paper in sorted(allowed))
            + "\nPublication marker bindings for evidence in this generation:\n"
            + json.dumps(values, ensure_ascii=False)
        )

    class RemoteModel:
        def __init__(self, role, schema=None):
            self.role, self.schema = role, schema

        def with_structured_output(self, schema):
            return RemoteModel(self.role, schema.model_json_schema())

        def invoke(self, messages):
            purpose = self.role
            if not isinstance(messages, list):
                messages = [HumanMessage(content=str(messages))]
            else:
                messages = list(messages)
            first = str(messages[0].content) if messages else ""
            if first.startswith("You are a reflective answer critic."):
                purpose = "reflection"
                messages.append(citation_message(registry.reflection_bindings))
            elif first.startswith("You are a factual evidence judge."):
                purpose = "judge"
            payload = {
                "role": self.role,
                "purpose": purpose,
                "schema": self.schema,
                "messages": messages_to_dict(messages),
            }
            prompts.append(
                {
                    "purpose": purpose,
                    "actual_messages_sha256": digest(payload["messages"]),
                    "allowed_papers": sorted(allowed)
                    if purpose in {"primary", "reflection"}
                    else [],
                }
            )
            result = rpc("model", payload)
            model_events.append({"role": self.role, "purpose": purpose})
            return result if self.schema else AIMessage(content=result)

    class Registry:
        reflection_bindings = []

        def is_configured(self, role):
            return str(role) in {"primary", "fast", "judge"}

        def get(self, role):
            return RemoteModel(str(role))

    registry = Registry()

    class VectorStore:
        def similarity_search_with_relevance_scores(self, query, k):
            result = rpc("dense", {"query": query, "top_k": k})
            return [
                (Document(page_content=row["page_content"], metadata=row["metadata"]), row["score"])
                for row in result
            ]

    class CrossEncoder:
        def predict(self, pairs):
            return rpc("rerank", {"pairs": pairs})

    # Replace providers only. Original dense wrapper, BM25, RRF and rerank sorting still execute.
    dense.load_vector_store = lambda runtime: VectorStore()
    rerank.get_cross_encoder = lambda model: CrossEncoder()
    native_graph._append_graph_relation = publication_relation_observer(
        native_graph._append_graph_relation, graph_publications
    )

    class Answerer(AnswerService):
        def _build_messages(self, **kwargs):
            messages = super()._build_messages(**kwargs)
            retrieved = kwargs["retrieved"]
            values = bindings(retrieved.documents[:8], "retrieved_evidence")
            graph = retrieved.graph_rag
            if graph:
                # Old graph context has no measurement-level source documents. Credit only
                # explicit publication links actually present, never an entire community.
                context_sha = hashlib.sha256((graph.graph_context or "").encode()).hexdigest()
                for paper in graph_bindings.get(context_sha, []):
                    allowed.add(paper)
                    values.append(
                        {
                            "evidence_section": "legacy_graph_context_reported_in",
                            "publication_marker": "[[paper:" + paper + "]]",
                        }
                    )
            messages.append(citation_message(values))
            return messages

        def _generate_text(self, *args, **kwargs):
            result = super()._generate_text(*args, **kwargs)
            if not result.strip():
                events.append({"component": "answerer", "code": "empty_generation"})
            return result

    class Reflector(RegistrySelfRAGAdapter):
        def reflect(self, **kwargs):
            registry.reflection_bindings = bindings(kwargs["documents"][:6], "reflection_evidence")
            return super().reflect(**kwargs)

    class Retriever:
        def __init__(self):
            self.native = RetrievalService(RetrievalRuntimeSettings.from_app_settings(settings))

        def retrieve(self, **kwargs):
            graph_publications.clear()
            result = self.native.retrieve(**kwargs)
            if result.graph_rag:
                context_sha = hashlib.sha256(
                    (result.graph_rag.graph_context or "").encode()
                ).hexdigest()
                graph_bindings[context_sha] = sorted(graph_publications)
            if result.documents and any(
                not isinstance(d.metadata.get("reranker_score"), (int, float))
                for d in result.documents
            ):
                events.append({"component": "reranker", "code": "scores_missing"})
            retrievals.append(
                {
                    "query_sha256": hashlib.sha256(kwargs["query"].encode()).hexdigest(),
                    "papers": [d.metadata.get("paper_id") for d in result.documents],
                    "chunks": [d.metadata.get("chunk_id") for d in result.documents],
                    "graph_context_sha256": hashlib.sha256(
                        (result.graph_rag.graph_context or "").encode()
                    ).hexdigest()
                    if result.graph_rag
                    else None,
                }
            )
            return result

    retriever = Retriever()
    workflow = ResearchWorkflow(
        planner=PlannerService(registry),
        retriever=retriever,
        answerer=Answerer(registry),
        verifier=VerificationService(
            VerificationRuntimeSettings.from_app_settings(settings),
            retriever,
            RegistryJudgeAdapter(registry),
            Reflector(registry),
        ),
        evidence_policy_settings=EvidencePolicySettings.from_app_settings(settings),
    )
    nodes = sorted(workflow._graph.get_graph().nodes)
    send(
        {
            "type": "ready",
            "nodes": nodes,
            "origins": origins(),
            "settings": {key: settings.model_dump(mode="json")[key] for key in config["settings"]},
            "memory_enabled": False,
            "mcp_enabled": False,
        }
    )
    while True:
        request = receive()
        if request.get("type") in {"finish", "close"}:
            send({"type": "finished", "origins": origins()})
            return
        if request.get("type") != "answer" or not isinstance(request.get("question"), str):
            raise ValueError("invalid historical worker request")
        events.clear()
        model_events.clear()
        retrievals.clear()
        prompts.clear()
        allowed.clear()
        graph_bindings.clear()
        registry.reflection_bindings = []
        text = ""
        try:
            state = workflow.invoke_state(ResearchChatRequest(query=request["question"]))
            answer = workflow.answer_from_state(state)
            result = answer.result
            text = next(
                (
                    result[key]
                    for key in ("answer", "summary", "report", "text")
                    if isinstance(result.get(key), str)
                ),
                json.dumps(result, ensure_ascii=False),
            )
            send(
                {
                    "type": "answer",
                    "ok": not events,
                    "text": text,
                    "allowed_papers": sorted(allowed),
                    "diagnostics": events[-256:],
                    "origins": origins(),
                    "retrievals": retrievals,
                    "prompts": prompts,
                    "native_traces": state.get("traces", []),
                    "native_trust_report": state.get("trust_report"),
                    "native_self_rag": state.get("self_rag"),
                }
            )
        except Exception as error:
            send(
                {
                    "type": "answer",
                    "ok": False,
                    "error_type": type(error).__name__,
                    "text": text,
                    "diagnostics": events[-256:],
                    "origins": origins(),
                    "retrievals": retrievals,
                    "prompts": prompts,
                }
            )


if __name__ == "__main__":
    main()
