"""Controlled execution of the actual public v0.5 workflow in an isolated process."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import math
import os
import select
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from langchain_core.messages import messages_from_dict
from pydantic import model_validator

from backend.infrastructure.ai.chat_models import ChatModelRegistry, ChatRole
from backend.infrastructure.ai.model_usage import (
    capture_model_usage,
    model_call,
    response_total_tokens,
)
from backend.infrastructure.eval.controlled_resources import (
    ControlledProtocol,
    ResourceNotReady,
    _check_model,
    check_binding,
    compile_controlled,
)
from backend.infrastructure.eval.controlled_workflow import (
    CITATION_INSTRUCTION,
    SystemOperationalError,
    explicit_citations,
)
from backend.infrastructure.eval.historical_baseline import EXPECTED_NODES, verify_baseline
from backend.infrastructure.eval.historical_inputs import validate_historical_inputs
from backend.infrastructure.eval.qa_runner import SystemAnswer
from backend.infrastructure.eval.workflow_protocol import BoundFile, ClosedModel, canonical_sha
from backend.infrastructure.ingestion.retrieval_corpus import file_sha
from backend.infrastructure.retrieval.rerank import get_cross_encoder

ROOT = Path(__file__).resolve().parents[3]
CHILD = Path(__file__).with_name("historical_runtime_child.py")
MAX_FRAME = 16 * 1024 * 1024


class HistoricalRuntimeProtocol(ClosedModel):
    schema_version: Literal["historical_controlled_workflow_v1"]
    source_manifest: BoundFile
    inputs_manifest: BoundFile
    common: ControlledProtocol

    @model_validator(mode="after")
    def paths(self):
        if (
            self.source_manifest.path.name != "manifest.json"
            or self.inputs_manifest.path.name != "manifest.json"
        ):
            raise ValueError("historical runtime requires explicit source/input manifests")
        if self.common.hyde_enabled:
            raise ValueError("this common controlled S2 recipe explicitly fixes HyDE off")
        return self


def validate_protocol(protocol: HistoricalRuntimeProtocol) -> dict:
    check_binding(protocol.source_manifest, "historical_source_manifest")
    check_binding(protocol.inputs_manifest, "historical_inputs_manifest")
    source = verify_baseline(protocol.source_manifest.path.parent)
    inputs = validate_historical_inputs(protocol.inputs_manifest.path.parent)
    if (
        inputs["snapshot_dir"] != str(protocol.source_manifest.path.parent)
        or inputs["snapshot_manifest_sha256"] != protocol.source_manifest.sha256
    ):
        raise ResourceNotReady("historical_input_source_mismatch")
    for name in ("corpus_manifest", "graph_nodes", "graph_edges"):
        if inputs["bound_inputs"][name] != getattr(protocol.common, name).model_dump(mode="json"):
            raise ResourceNotReady("historical_common_input_mismatch")
    return source


def native_settings(protocol):
    common = protocol.common
    return {
        "chat_primary_provider": "openai",
        "chat_primary_model": common.primary.model,
        "chat_fast_provider": "openai",
        "chat_fast_model": common.fast.model,
        "chat_judge_provider": "openai",
        "chat_judge_model": common.judge.model,
        "temperature": 0.1,
        "retrieval_mode": "hybrid",
        "top_k": 8,
        "hybrid_alpha": 0.7,
        "bm25_k1": 1.5,
        "bm25_b": 0.75,
        "vector_backend": "chroma",
        "collection_name": common.collection_name,
        "chroma_dir": str(common.chroma_dir),
        "embedding_text_provider": "huggingface",
        "embedding_text_model": str(common.embedding_model_dir),
        "embedding_device": "cpu",
        "reranker_enabled": True,
        "reranker_provider": "huggingface",
        "reranker_model": str(common.reranker_model_dir),
        "hyde_enabled": False,
        "graph_retrieval_enabled": True,
        "graph_retrieval_top_k": 5,
        "graph_community_algorithm": "louvain",
        "self_rag_enabled": True,
        "self_rag_max_reflections": 2,
        "crag_enabled": True,
        "crag_confidence_high": 0.7,
        "crag_confidence_low": 0.3,
        "llm_judge_enabled": True,
        "multimodal_enabled": False,
        "image_top_k": 0,
        "memory_enabled": False,
        "mcp_enabled": False,
        "mcp_pre_answer_enabled": False,
        "langsmith_tracing": False,
        "no_evidence_policy": "refuse",
        "allow_ungrounded_answer": False,
    }


@dataclass
class HistoricalResources:
    index: object
    settings: object
    metadata: dict


def preflight_historical(
    protocol: HistoricalRuntimeProtocol, credentials: dict
) -> HistoricalResources:
    validate_protocol(protocol)
    common = protocol.common
    check_binding(common.encoding_contract, "encoding_contract")
    manifest = common.bound_index_dir / "manifest.json"
    if not manifest.is_file():
        raise ResourceNotReady("bound_index_manifest_missing")
    # Reuse only the environment-isolated model transport settings, never the v2 workflow.
    settings = compile_controlled(common, "s3", credentials).settings
    from backend.infrastructure.retrieval.bound_index_store import runtime_index
    from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings

    index = runtime_index(RetrievalRuntimeSettings.from_app_settings(settings))
    contract = json.loads(common.encoding_contract.path.read_text())
    if (
        index.manifest["encoding_contract_sha256"] != canonical_sha(contract)
        or index.manifest["collection_name"] != common.collection_name
        or index.contract["corpus_manifest_sha256"] != common.corpus_manifest.sha256
    ):
        raise ResourceNotReady("historical_bound_index_mismatch")
    index.search("sodium ion cathode", top_k=1, channel="dense")
    _check_model(common.reranker_model_dir, common.reranker_files_sha256, "reranker")
    scores = get_cross_encoder(str(common.reranker_model_dir), "cpu").predict(
        [("sodium", "sodium cathode")]
    )
    if len(scores) != 1 or not math.isfinite(float(scores[0])):
        raise ResourceNotReady("historical_reranker_inference_failed")
    return HistoricalResources(
        index,
        settings,
        {
            "operational_resources_verified": True,
            "protocol_sha256": canonical_sha(protocol.model_dump(mode="json")),
            "index_manifest_sha256": file_sha(manifest),
            "index_chunks": index.manifest["rows"],
            "local_cpu_dense_and_reranker_probed": True,
            "native_bge_sparse_used": False,
            "model_api_calls": 0,
            "full_native_workflow_verified": False,
        },
    )


def response_usage(response):
    return response_total_tokens(response)


def execution_name(protocol, implementation, resources, construction_mode):
    identity = {
        "protocol": protocol,
        "implementation": implementation,
        "resources": resources,
        "construction_mode": construction_mode,
        "citation_instruction": CITATION_INSTRUCTION,
    }
    prefix = "s2_fixture_" if construction_mode == "test_fixture" else "s2_public_v05_"
    return prefix + canonical_sha(identity)[:12]


def runtime_environment():
    versions = {}
    for package in (
        "langchain",
        "langchain-core",
        "langgraph",
        "langchain-openai",
        "pydantic",
        "torch",
        "transformers",
        "chromadb",
        "sentence-transformers",
        "numpy",
        "scipy",
    ):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    return {"python": sys.version, "packages": versions}


class HistoricalWorkflowSystem:
    def __init__(
        self,
        protocol: HistoricalRuntimeProtocol,
        ready: HistoricalResources,
        work_dir: Path,
        *,
        registry=None,
        score_pairs=None,
        timeout_seconds: float = 600,
    ):
        if ready.metadata.get("operational_resources_verified") is not True:
            raise ResourceNotReady("historical_resources_not_verified")
        if ready.metadata.get("protocol_sha256") != canonical_sha(protocol.model_dump(mode="json")):
            raise ResourceNotReady("historical_resources_protocol_mismatch")
        self.protocol, self.ready = protocol, ready
        self.source = validate_protocol(protocol)
        if type(ready.settings.chat_sdk_max_retries) is not int or ready.settings.chat_sdk_max_retries != 0:
            raise ResourceNotReady("controlled_sdk_retries_must_be_zero")
        if not ready.settings.openai_api_key or not ready.settings.openai_base_url:
            raise ResourceNotReady("historical_generator_credentials_missing")
        if not ready.settings.chat_judge_api_key or not ready.settings.chat_judge_base_url:
            raise ResourceNotReady("historical_judge_credentials_missing")
        self.registry = registry or ChatModelRegistry(ready.settings)
        self.score_pairs = score_pairs or (
            lambda pairs: get_cross_encoder(str(protocol.common.reranker_model_dir), "cpu").predict(
                pairs
            )
        )
        self.timeout_seconds, self._process = timeout_seconds, None
        self._buffer, self._lock, self._rpc_sequence = b"", threading.RLock(), 0
        self._failed, self._trace_sink = False, None
        self._usage_sink = None
        self._settings_sha = canonical_sha(ready.settings.model_dump(mode="json"))
        self._source_hashes = {row["path"]: row["sha256"] for row in self.source["files"]}
        paths = {
            protocol.source_manifest.path,
            protocol.inputs_manifest.path,
            protocol.inputs_manifest.path.parent / "chunk_preview.jsonl",
            protocol.inputs_manifest.path.parent / "extraction_preview.jsonl",
            protocol.common.encoding_contract.path,
        }
        paths.update(
            protocol.source_manifest.path.parent / "source" / name for name in self._source_hashes
        )
        for directory in (protocol.common.embedding_model_dir, protocol.common.reranker_model_dir):
            paths.update(p for p in directory.rglob("*") if p.is_file())
        if (protocol.common.bound_index_dir / "manifest.json").exists():
            paths.add(protocol.common.bound_index_dir / "manifest.json")
        implementation = {
            Path(__file__),
            CHILD,
            Path(__file__).with_name("qa_runner.py"),
            Path(__file__).with_name("qa_eval.py"),
            Path(__file__).with_name("numeric_contract.py"),
            Path(__file__).with_name("stats.py"),
            Path(__file__).with_name("controlled_workflow.py"),
            Path(__file__).with_name("controlled_resources.py"),
            Path(__file__).with_name("historical_inputs.py"),
            Path(__file__).with_name("historical_baseline.py"),
            Path(__file__).with_name("workflow_protocol.py"),
            Path(__file__).with_name("usage_io.py"),
            ROOT / "backend/config/settings.py",
            ROOT / "backend/config/v2_features.py",
            ROOT / "backend/infrastructure/ai/chat_models.py",
            ROOT / "backend/infrastructure/ai/model_usage.py",
            ROOT / "backend/infrastructure/retrieval/rerank.py",
            ROOT / "backend/infrastructure/retrieval/bound_index_store.py",
        }
        paths.update(implementation)
        self._stats = {str(p): (p.stat().st_size, p.stat().st_mtime_ns) for p in paths}
        self.metadata = {
            "adapter": "isolated_public_v05_native_workflow",
            "construction_mode": "test_fixture"
            if registry is not None
            or score_pairs is not None
            or ready.metadata.get("fixture_only") is True
            else "native",
            "source_revision": self.source["revision"],
            "source_tree": self.source["tree"],
            "environment": runtime_environment(),
            "protocol": protocol.model_dump(mode="json"),
            "resources": ready.metadata,
            "native_settings": native_settings(protocol),
            "executions": [],
            "implementation_sha256": {
                str(p.relative_to(ROOT)): file_sha(p) for p in sorted(implementation)
            },
            "runtime_adaptations": [
                "dense_storage_and_query_encoder_ipc",
                "local_cross_encoder_scores_ipc",
                "model_transport_ipc",
                "answer_and_reflection_citation_format_and_diagnostics",
                "visible_native_publication_relation_observer",
            ],
            "native_graph_sources": "real publication endpoints of visible native relation lines; community/text IDs are not source attribution",
            "native_verification_precedes_self_rag_revision": True,
            "model_transport": {"chat_sdk_max_retries": ready.settings.chat_sdk_max_retries},
            "usage_scope": "per-call starts and returned-message tokens; SDK retries disabled; upstream retries and monetary cost unknown",
            "historical_private_configuration_recovered": False,
            "qa_quality_certified": False,
        }
        index_sha = ready.metadata.get("index_manifest_sha256")
        if self.metadata["construction_mode"] == "native" and (
            not isinstance(index_sha, str)
            or len(index_sha) != 64
            or any(character not in "0123456789abcdef" for character in index_sha)
        ):
            raise ResourceNotReady("historical_native_index_identity_missing")
        self.name = execution_name(
            self.metadata["protocol"],
            self.metadata["implementation_sha256"],
            {**ready.metadata, "environment": self.metadata["environment"]},
            self.metadata["construction_mode"],
        )
        work_dir.mkdir(parents=True, exist_ok=False)
        temporary = work_dir / "tmp"
        temporary.mkdir()
        self._log = (work_dir / "worker.log").open("wb")
        environment = {
            key: os.environ[key] for key in ("PATH", "HOME", "LANG") if key in os.environ
        }
        environment.update(
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            PYTHONHASHSEED="0",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONNOUSERSITE="1",
            PYTHONSAFEPATH="1",
            TOKENIZERS_PARALLELISM="false",
            CUDA_VISIBLE_DEVICES="",
            TMPDIR=str(temporary),
        )
        try:
            self._process = subprocess.Popen(
                [
                    sys.executable,
                    "-P",
                    "-s",
                    "-B",
                    str(CHILD),
                    str(protocol.source_manifest.path.parent / "source"),
                    str(protocol.inputs_manifest.path.parent),
                ],
                cwd=temporary,
                env=environment,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=self._log,
            )
            self._send(
                {
                    "type": "configure",
                    "settings": native_settings(protocol),
                    "citation_instruction": CITATION_INSTRUCTION,
                }
            )
            message = self._receive(time.monotonic() + timeout_seconds)
            self._origins(message)
            expected = EXPECTED_NODES | {"__start__", "__end__"}
            if (
                message.get("type") != "ready"
                or set(message.get("nodes", [])) != expected
                or message.get("settings") != native_settings(protocol)
            ):
                raise ResourceNotReady("historical_worker_topology_or_settings_mismatch")
            self.metadata["topology"] = message["nodes"]
        except BaseException:
            self.close()
            raise

    def _origins(self, message):
        origins = message.get("origins")
        required = {
            "backend.workflows.research.graph",
            "backend.infrastructure.research.planning",
            "backend.infrastructure.research.retrieval",
            "backend.infrastructure.research.answering",
            "backend.infrastructure.research.verification",
            "backend.infrastructure.retrieval.hybrid",
            "backend.infrastructure.retrieval.dense",
            "backend.infrastructure.retrieval.bm25",
            "backend.infrastructure.retrieval.rerank",
            "backend.infrastructure.graph.retrieval",
        }
        if (
            not origins
            or any(
                self._source_hashes.get(row["relative_path"]) != row["sha256"]
                for row in origins.values()
            )
            or not required.issubset(origins)
        ):
            self._failed = True
            raise SystemOperationalError("historical_module_origin_mismatch")
        self.metadata["backend_module_origins"] = origins

    def _check_inputs(self):
        if (
            self._failed
            or canonical_sha(self.ready.settings.model_dump(mode="json")) != self._settings_sha
        ):
            raise SystemOperationalError("historical_runtime_invalidated")
        for name, expected in self._stats.items():
            path = Path(name)
            if (path.stat().st_size, path.stat().st_mtime_ns) != expected:
                self._failed = True
                raise SystemOperationalError("historical_inputs_or_implementation_changed")

    def _send(self, message):
        data = (json.dumps(message, ensure_ascii=False, allow_nan=False) + chr(10)).encode()
        if len(data) > MAX_FRAME:
            raise SystemOperationalError("historical_frame_too_large")
        self._process.stdin.write(data)
        self._process.stdin.flush()

    def _receive(self, deadline):
        while b"\n" not in self._buffer:
            remaining = deadline - time.monotonic()
            if (
                remaining <= 0
                or not select.select([self._process.stdout], [], [], max(remaining, 0))[0]
            ):
                self._failed = True
                raise SystemOperationalError("historical_worker_timeout")
            block = os.read(self._process.stdout.fileno(), 65536)
            if not block:
                self._failed = True
                raise SystemOperationalError("historical_worker_exited")
            self._buffer += block
            if len(self._buffer) > MAX_FRAME:
                self._failed = True
                raise SystemOperationalError("historical_frame_too_large")
        line, self._buffer = self._buffer.split(b"\n", 1)
        try:
            message = json.loads(line)
            if not isinstance(message, dict):
                raise ValueError("frame must be an object")
            return message
        except (ValueError, UnicodeError):
            self._failed = True
            raise SystemOperationalError("historical_invalid_json_frame") from None

    def set_trace_sink(self, sink):
        self._trace_sink = sink

    def set_usage_sink(self, sink):
        self._usage_sink = sink

    def _serve(self, request, trace):
        self._check_inputs()
        if (
            type(request.get("sequence")) is not int
            or request["sequence"] != self._rpc_sequence + 1
        ):
            self._failed = True
            raise SystemOperationalError("historical_rpc_sequence_mismatch")
        self._rpc_sequence += 1
        operation, payload = request["operation"], request["payload"]
        call = {"operation": operation, "status": "running"}
        trace["provider_calls"].append(call)
        trace["diagnostics"].extend(request.get("diagnostics", []))
        try:
            if trace["diagnostics"]:
                raise SystemOperationalError("historical_component_already_failed")
            if operation == "dense":
                docs = self.ready.index.search(
                    payload["query"], top_k=payload["top_k"], channel="dense"
                )
                value = [
                    {
                        "page_content": d.page_content,
                        "metadata": d.metadata,
                        "score": d.metadata["retrieval_score"],
                    }
                    for d in docs
                ]
                call["query_sha256"] = hashlib.sha256(payload["query"].encode()).hexdigest()
                call["chunks"] = [d.metadata.get("chunk_id") for d in docs]
            elif operation == "rerank":
                pairs = payload["pairs"]
                scores = self.score_pairs(pairs)
                value = [float(score) for score in scores]
                if len(value) != len(pairs) or any(not math.isfinite(score) for score in value):
                    raise ValueError("incomplete or nonfinite historical reranker scores")
                call["pairs"] = len(pairs)
            elif operation == "model":
                role = ChatRole(payload["role"])
                messages = messages_from_dict(payload["messages"])
                call.update(
                    role=role.value,
                    purpose=payload["purpose"],
                    actual_messages_sha256=canonical_sha(payload["messages"]),
                    total_tokens=None,
                )
                model = self.registry.get(role)
                call["invoke_attempted"] = False
                runnable = (
                    model.with_structured_output(payload["schema"], include_raw=True)
                    if payload.get("schema") is not None
                    else model
                )
                with model_call(
                    f"historical_{payload['purpose']}",
                    messages,
                    model=getattr(model, "model_name", None),
                ) as usage_call:
                    call["invoke_attempted"] = True
                    if payload.get("schema") is not None:
                        response = runnable.invoke(messages)
                        usage_call.observe(response.get("raw"))
                        call["total_tokens"] = response_usage(response.get("raw"))
                        if response.get("parsing_error") is not None or not isinstance(
                            response.get("parsed"), dict
                        ):
                            raise ValueError("historical structured output parsing failed")
                        value = response["parsed"]
                    else:
                        response = model.invoke(messages)
                        usage_call.observe(response)
                        call["total_tokens"] = response_usage(response)
                        content = response.content
                        if not isinstance(content, (str, list)):
                            raise ValueError("unsupported historical response content")
                        value = content
            else:
                raise ValueError("unsupported historical provider operation")
            call["status"] = "completed"
            self._send(
                {"type": "rpc_result", "sequence": request["sequence"], "ok": True, "value": value}
            )
        except Exception as error:
            call.update(status="failed", error_type=type(error).__name__)
            trace["diagnostics"].append(
                {
                    "component": operation,
                    "code": "provider_failed",
                    "error_type": type(error).__name__,
                }
            )
            self._send({"type": "rpc_result", "sequence": request["sequence"], "ok": False})

    def answer(self, question):
        def save_usage(position, call):
            sink = getattr(self, "_usage_sink", None)
            if sink is not None:
                sink(len(self.metadata["executions"]) + 1, position, call)

        with self._lock, capture_model_usage(save_usage, self._check_inputs) as usage:
            trace = {
                "question_sha256": hashlib.sha256(question.encode()).hexdigest(),
                "status": "running",
                "provider_calls": [],
                "diagnostics": [],
            }
            started = time.monotonic()
            try:
                self._check_inputs()
                self._send({"type": "answer", "question": question})
                deadline = time.monotonic() + self.timeout_seconds
                while True:
                    message = self._receive(deadline)
                    if message.get("type") == "rpc":
                        self._serve(message, trace)
                        continue
                    if message.get("type") != "answer":
                        self._failed = True
                        raise SystemOperationalError("historical_invalid_worker_response")
                    self._origins(message)
                    self._check_inputs()
                    trace["worker"] = message
                    trace["diagnostics"].extend(message.get("diagnostics", []))
                    if message.get("ok") is not True or trace["diagnostics"]:
                        raise SystemOperationalError("historical_component_failed")
                    text = message["text"]
                    citations = explicit_citations(text, set(message["allowed_papers"]))
                    calls = [
                        call for call in trace["provider_calls"] if call["operation"] == "model"
                    ]
                    tokens = (
                        sum(call["total_tokens"] for call in calls)
                        if all(call.get("total_tokens") is not None for call in calls)
                        else None
                    )
                    trace.update(status="completed", cited_papers=citations, total_tokens=tokens)
                    return SystemAnswer(text, citations, tokens)
            except Exception as error:
                trace.update(status="operational_error", error_type=type(error).__name__)
                raise SystemOperationalError("historical_workflow_failed") from None
            finally:
                if usage.persistence_failed:
                    self._failed = True
                trace.update(
                    elapsed_seconds=time.monotonic() - started,
                    monetary_cost=None,
                    model_calls=usage.calls,
                    usage_summary=usage.summary(),
                )
                self.metadata["executions"].append(trace)
                if self._trace_sink:
                    try:
                        self._trace_sink(len(self.metadata["executions"]), trace)
                    except Exception as error:
                        self._failed = True
                        trace.update(
                            status="operational_error", persistence_error_type=type(error).__name__
                        )
                        raise SystemOperationalError(
                            "historical_trace_persistence_failed"
                        ) from None

    def finish_validation(self):
        self._check_inputs()
        self._send({"type": "finish"})
        response = self._receive(time.monotonic() + self.timeout_seconds)
        if response.get("type") != "finished":
            raise SystemOperationalError("historical_finish_failed")
        self._origins(response)
        self._process.wait(timeout=10)
        if self._process.returncode != 0:
            raise SystemOperationalError("historical_worker_failed_on_exit")
        validate_protocol(self.protocol)
        _check_model(
            self.protocol.common.reranker_model_dir,
            self.protocol.common.reranker_files_sha256,
            "reranker",
        )
        from backend.infrastructure.retrieval.bound_index_store import validate_materialized_index

        validate_materialized_index(self.protocol.common.bound_index_dir)
        self._check_inputs()

    def close(self):
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait(timeout=5)
        self._log.close()
