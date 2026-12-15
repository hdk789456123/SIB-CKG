"""Isolated S0/S1 candidates sharing the QA scorer, corpus and generator binding."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from langchain_core.messages import HumanMessage
from pydantic import Field, StrictInt, model_validator

from backend.infrastructure.ai.chat_models import ChatModelRegistry, ChatRole
from backend.infrastructure.ai.model_usage import capture_model_usage, invoke_observed
from backend.infrastructure.eval.bm25_system import BM25RAGSystem, FrozenBM25Corpus
from backend.infrastructure.eval.controlled_resources import (
    ControlledProtocol,
    ResourceNotReady,
    check_binding,
)
from backend.infrastructure.eval.controlled_workflow import (
    SystemOperationalError,
    explicit_citations,
)
from backend.infrastructure.eval.qa_response import response_text, response_total_tokens
from backend.infrastructure.eval.qa_runner import SystemAnswer
from backend.infrastructure.eval.workflow_protocol import (
    BoundFile,
    ChatBinding,
    ClosedModel,
    IsolatedAppSettings,
    canonical_sha,
)
from backend.infrastructure.ingestion.retrieval_corpus import file_sha

ROOT = Path(__file__).resolve().parents[3]
SYSTEMS = ("s0_plan", "s0_common", "s1")


class BaselineProtocol(ClosedModel):
    schema_version: Literal["controlled_simple_baselines_v1"]
    common_protocol: BoundFile
    plan_s0: ChatBinding
    bm25_top_k: StrictInt = Field(default=6, gt=0)
    bm25_k1: float = Field(default=1.5, gt=0, allow_inf_nan=False, strict=True)
    bm25_b: float = Field(default=0.75, ge=0, le=1, allow_inf_nan=False, strict=True)

    @model_validator(mode="after")
    def literal_plan_model(self):
        if self.plan_s0.model != "qwen-plus" or self.plan_s0.family.casefold() != "qwen":
            raise ValueError("the literal-plan S0 must explicitly bind qwen-plus")
        return self


def load_common(protocol: BaselineProtocol) -> ControlledProtocol:
    check_binding(protocol.common_protocol, "common_protocol")
    common = ControlledProtocol.model_validate_json(protocol.common_protocol.path.read_bytes())
    if common.corpus_manifest.path.parent != common.processed_dir:
        raise ValueError("common corpus directory and manifest must agree")
    return common


def implementation_paths() -> set[Path]:
    paths = set()
    # Includes every project-side dependency used by retrieval/scoring/model construction.
    for relative in ("backend/infrastructure/eval", "backend/config", "backend/infrastructure/ai"):
        paths.update((ROOT / relative).rglob("*.py"))
    for relative in (
        "scripts/run_simple_baselines.py",
        "scripts/run_controlled_qa.py",
        "backend/infrastructure/retrieval/text_index.py",
        "backend/infrastructure/retrieval/tokenization.py",
        "backend/infrastructure/retrieval/loader.py",
        "backend/infrastructure/graph/formula.py",
        "backend/infrastructure/ingestion/text_normalization.py",
        "backend/infrastructure/ingestion/retrieval_corpus.py",
    ):
        paths.add(ROOT / relative)
    return paths


def _stats(paths):
    return {str(p): (p.stat().st_size, p.stat().st_mtime_ns, p.stat().st_ino) for p in paths}


@dataclass
class PreparedBaseline:
    protocol: BaselineProtocol
    kind: str
    settings: IsolatedAppSettings
    corpus: FrozenBM25Corpus | None
    metadata: dict
    hashes: dict[Path, str]
    stats: dict
    settings_guard: str

    def check(self):
        if self.stats != _stats(self.hashes):
            raise SystemOperationalError("baseline_inputs_or_implementation_changed")
        if self.settings_guard != canonical_sha(self.settings.model_dump(mode="json")):
            raise SystemOperationalError("baseline_configuration_changed")

    def finish_validation(self):
        self.check()
        for path, digest in self.hashes.items():
            if file_sha(path) != digest:
                raise SystemOperationalError("baseline_content_changed")
        self.check()


def prepare_baseline(
    protocol: BaselineProtocol, kind: str, credentials: dict[str, str]
) -> PreparedBaseline:
    if kind not in SYSTEMS:
        raise ValueError("unsupported simple baseline")
    common = load_common(protocol)
    binding = protocol.plan_s0 if kind == "s0_plan" else common.primary
    endpoint = credentials.get(binding.base_url_env, "").strip()
    if endpoint:
        parsed = urlsplit(endpoint)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
        ):
            raise ValueError("invalid explicit generator endpoint")
    settings = IsolatedAppSettings(
        _env_file=None,
        chat_primary_provider="openai",
        chat_primary_model=binding.model,
        openai_api_key=credentials.get(binding.api_key_env, ""),
        openai_base_url=endpoint,
        temperature=0.1,
        chat_sdk_max_retries=0,
    )
    hashes = {p: file_sha(p) for p in implementation_paths()}
    hashes[protocol.common_protocol.path] = protocol.common_protocol.sha256
    corpus = None
    if kind == "s1":
        check_binding(common.corpus_manifest, "corpus_manifest")
        manifest = json.loads(common.corpus_manifest.path.read_bytes())
        hashes[common.corpus_manifest.path] = common.corpus_manifest.sha256
        for name, digest in manifest["artifacts_sha256"].items():
            path = common.processed_dir / name
            if not path.resolve().is_relative_to(common.processed_dir.resolve()):
                raise ValueError("corpus artifact escapes snapshot directory")
            hashes[path] = digest
        hashes.update({Path(name): digest for name, digest in manifest["inputs_sha256"].items()})
    stats = _stats(hashes)
    # Capturing the manifest-bound inventory first detects changes during index construction.
    if kind == "s1":
        corpus = FrozenBM25Corpus(common.processed_dir, k1=protocol.bm25_k1, b=protocol.bm25_b)
    metadata = {
        "adapter": "controlled_simple_baseline",
        "system_role": kind,
        "protocol": protocol.model_dump(mode="json"),
        "generator": {
            **binding.model_dump(),
            "temperature": 0.1,
            "chat_sdk_max_retries": settings.chat_sdk_max_retries,
            "explicit_endpoint_sha256": hashlib.sha256(endpoint.encode()).hexdigest()
            if endpoint
            else None,
            "credential_configured": bool(settings.openai_api_key),
        },
        "retrieval": corpus.metadata if corpus else {"method": "none", "corpus_not_used": True},
        "implementation_sha256": {
            str(p.relative_to(ROOT)): hashes[p] for p in implementation_paths()
        },
        "dependency_versions": {
            name: importlib.metadata.version(name)
            for name in ("langchain-core", "langchain-openai", "openai", "pydantic", "numpy")
        },
        "input_inventory_sha256": canonical_sha({str(p): v for p, v in hashes.items()}),
        "qa_quality_certified": False,
        "human_judge_calibrated": False,
        "online_model_availability_verified": False,
        "model_protocol_frozen": False,
    }
    # Secret-sensitive guards stay in memory; only the public metadata is serialized.
    guard = canonical_sha(settings.model_dump(mode="json"))
    ready = PreparedBaseline(protocol, kind, settings, corpus, metadata, hashes, stats, guard)
    ready.finish_validation()
    return ready


class ControlledBaselineSystem:
    def __init__(self, ready: PreparedBaseline, *, model_factory=None):
        ready.check()
        if type(ready.settings.chat_sdk_max_retries) is not int or ready.settings.chat_sdk_max_retries != 0:
            raise ResourceNotReady("controlled_sdk_retries_must_be_zero")
        if model_factory is None and (
            not ready.settings.openai_api_key or not ready.settings.openai_base_url
        ):
            raise ResourceNotReady("baseline_generator_credentials_missing")
        self.ready = ready
        self._lock = threading.RLock()
        self._trace_sink = None
        self._usage_sink = None
        self._persistence_failed = False
        self._active_trace = None
        public = ready.metadata
        mode = "fixture" if model_factory else "native"
        identity = canonical_sha({"prepared": public, "construction_mode": mode})
        self.name = f"{ready.kind}_{mode}_{identity[:12]}"
        self.metadata = {
            **public,
            "construction_mode": mode,
            "executions": [],
            "model_invocations": 0,
            "usage_scope": "per-call starts and returned response tokens; SDK retries disabled; upstream retries and monetary cost unknown",
        }
        self._factory = model_factory or (
            lambda: ChatModelRegistry(ready.settings).get(ChatRole.PRIMARY)
        )
        self._model = None
        self._bm25 = (
            BM25RAGSystem(ready.corpus, self._generate, top_k=ready.protocol.bm25_top_k)
            if ready.corpus
            else None
        )

    def set_trace_sink(self, sink):
        self._trace_sink = sink

    def set_usage_sink(self, sink):
        self._usage_sink = sink

    def _check(self):
        if self._persistence_failed:
            raise SystemOperationalError("trace_persistence_unavailable")
        self.ready.check()

    def _generate(self, prompt: str) -> SystemAnswer:
        self._check()
        messages = [HumanMessage(content=prompt)]
        call = {
            "messages_sha256": canonical_sha([{"type": "human", "content": prompt}]),
            "total_tokens": None,
            "status": "started",
        }
        self._active_trace["generations"].append(call)
        if self._model is None:
            self._model = self._factory()
        self._check()
        self.metadata["model_invocations"] += 1
        response = invoke_observed(
            self._model,
            messages,
            component="bm25_answer" if self._bm25 else "direct_answer",
            model_name=self.ready.settings.chat_primary_model,
        )
        call["total_tokens"] = response_total_tokens(response)
        text = response_text(response)
        call["raw_response_not_yet_scored"] = text
        call["status"] = "returned"
        self._check()
        return SystemAnswer(text, cost_tokens=call["total_tokens"])

    def answer(self, question: str) -> SystemAnswer:
        def save_usage(position, call):
            if self._usage_sink is not None:
                self._usage_sink(len(self.metadata["executions"]) + 1, position, call)

        with self._lock, capture_model_usage(save_usage, self._check) as usage:
            started = time.monotonic()
            trace = {
                "question_sha256": hashlib.sha256(question.encode()).hexdigest(),
                "status": "started",
                "generations": [],
                "retrievals": [],
                "total_tokens": None,
                "monetary_cost": None,
            }
            self._active_trace = trace
            retrieval_start = len(self._bm25.metadata["retrievals"]) if self._bm25 else 0
            try:
                self._check()
                result = self._bm25.answer(question) if self._bm25 else self._generate(question)
                if not self._bm25:
                    result.cited_papers = explicit_citations(result.text, set())
                trace["raw_answer_not_yet_scored"] = result.text
                self._check()
                trace.update(
                    status="completed",
                    cited_papers=result.cited_papers,
                    total_tokens=result.cost_tokens,
                )
                return result
            except Exception as error:
                trace.update(
                    status="operational_error",
                    error_type=type(error).__name__,
                    failure_code=error.code
                    if isinstance(error, SystemOperationalError)
                    else "baseline_call_failed",
                )
                raise SystemOperationalError("controlled_baseline_failed") from None
            finally:
                if usage.persistence_failed:
                    self._persistence_failed = True
                if self._bm25:
                    trace["retrievals"] = self._bm25.metadata["retrievals"][retrieval_start:]
                trace["elapsed_seconds"] = time.monotonic() - started
                trace.update(model_calls=usage.calls, usage_summary=usage.summary())
                self.metadata["executions"].append(trace)
                if self._trace_sink is not None and not self._persistence_failed:
                    try:
                        self._trace_sink(len(self.metadata["executions"]), trace)
                    except Exception as error:
                        self._persistence_failed = True
                        trace.update(
                            status="operational_error",
                            failure_code="trace_persistence_unavailable",
                            persistence_error_type=type(error).__name__,
                        )
                        raise SystemOperationalError("trace_persistence_unavailable") from None

    def finish_validation(self):
        self._check()
        self.ready.finish_validation()
