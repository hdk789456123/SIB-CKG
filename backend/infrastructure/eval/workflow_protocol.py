"""Explicit, environment-isolated workflow experiment preparation.

This compiles candidate recipes and inspects local inputs. It deliberately does not
claim that a present index is usable, certify a benchmark, or start a model/database.
Runtime verification and the historical S2 baseline are separate outstanding gates.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.config.settings import AppSettings
from backend.config.v2_features import V2FeatureSettings
from backend.infrastructure.ingestion.retrieval_corpus import SCHEMA, file_sha

RecipeName = Literal[
    "s3",
    "s4",
    "no_judge",
    "no_rerank",
    "no_vector_entity_fallback",
    "no_entity_linking",
    "regex_data",
    "no_sparse",
    "no_rewrite",
    "hyde_on",
    "hyde_off",
]
RECIPES = (
    "s3",
    "s4",
    "no_judge",
    "no_rerank",
    "no_vector_entity_fallback",
    "no_entity_linking",
    "regex_data",
    "no_sparse",
    "no_rewrite",
    "hyde_on",
    "hyde_off",
)


class ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ChatBinding(ClosedModel):
    model: str = Field(min_length=1)
    family: str = Field(min_length=1)
    api_key_env: str = Field(pattern=r"^[A-Z][A-Z0-9_]*$")
    base_url_env: str = Field(pattern=r"^[A-Z][A-Z0-9_]*$")

    @field_validator("model", "family")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if value != value.strip() or not value.strip():
            raise ValueError("model and family must be explicit, without surrounding whitespace")
        return value


class BoundFile(ClosedModel):
    path: Path
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("path")
    @classmethod
    def absolute(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("experiment paths must be absolute")
        return value


class WorkflowProtocol(ClosedModel):
    schema_version: Literal["qa_workflow_protocol_v1"]
    primary: ChatBinding
    fast: ChatBinding
    judge: ChatBinding
    corpus_manifest: BoundFile
    graph_nodes: BoundFile
    graph_edges: BoundFile
    aliases: BoundFile
    processed_dir: Path
    chroma_dir: Path
    collection_name: str = Field(min_length=1)
    embedding_model_dir: Path
    reranker_model_dir: Path
    graph_entity_model_dir: Path
    figure_index_dir: Path | None = None
    hyde_enabled: bool = False
    neo4j_uri_env: str = Field(default="NEO4J_URI", pattern=r"^[A-Z][A-Z0-9_]*$")
    neo4j_user_env: str = Field(default="NEO4J_USER", pattern=r"^[A-Z][A-Z0-9_]*$")
    neo4j_password_env: str = Field(default="NEO4J_PASSWORD", pattern=r"^[A-Z][A-Z0-9_]*$")

    @field_validator(
        "processed_dir",
        "chroma_dir",
        "embedding_model_dir",
        "reranker_model_dir",
        "graph_entity_model_dir",
        "figure_index_dir",
    )
    @classmethod
    def absolute_directory(cls, value: Path | None) -> Path | None:
        if value is not None and not value.is_absolute():
            raise ValueError("experiment directories must be absolute")
        return value

    @model_validator(mode="after")
    def graph_pair(self) -> WorkflowProtocol:
        if (
            self.graph_nodes.path.name != "nodes.jsonl"
            or self.graph_edges.path.name != "edges.jsonl"
        ):
            raise ValueError("graph files must be nodes.jsonl and edges.jsonl")
        if self.graph_nodes.path.parent != self.graph_edges.path.parent:
            raise ValueError("graph nodes and edges must come from one snapshot")
        if self.corpus_manifest.path.name != "manifest.json":
            raise ValueError("a registry retrieval manifest is required")
        if self.primary.family.casefold() == self.judge.family.casefold():
            raise ValueError("the independent judge must declare a different model family")
        if self.primary.model.casefold() == self.judge.model.casefold():
            raise ValueError("generator and independent judge cannot use the same model")
        # The v2 graph consumer currently reads aliases at this exact project-relative path.
        if self.aliases.path != Path(__file__).resolve().parents[3] / "data/kg/aliases.csv":
            raise ValueError("aliases must bind the actual project data/kg/aliases.csv consumer")
        return self


class IsolatedAppSettings(AppSettings):
    @classmethod
    def settings_customise_sources(
        cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings
    ):
        return (init_settings,)


class IsolatedV2Features(V2FeatureSettings):
    @classmethod
    def settings_customise_sources(
        cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings
    ):
        return (init_settings,)


def canonical_sha(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def credential_names(protocol: WorkflowProtocol) -> set[str]:
    return {
        name
        for role in (protocol.primary, protocol.fast, protocol.judge)
        for name in (role.api_key_env, role.base_url_env)
    } | {protocol.neo4j_uri_env, protocol.neo4j_user_env, protocol.neo4j_password_env}


def _safe_settings(settings: BaseModel) -> dict:
    result = settings.model_dump(mode="json")
    for key in list(result):
        if re.search(r"api_key|password|(?:^|_)pass$|(?:^|_)token$", key):
            result[key] = {"configured": bool(result[key])}
        elif key.endswith(("_url", "_uri")):
            result[key] = {"sha256": hashlib.sha256(str(result[key]).encode()).hexdigest()}
    return result


@dataclass(frozen=True)
class CompiledRecipe:
    name: str
    settings: AppSettings
    features: V2FeatureSettings
    public: dict

    def container(self):
        """Explicit injection for a later runtime check; does not build any service."""
        from backend.config.containers import Container

        return Container(self.settings, v2_features=self.features)


def verify_workflow_topology(recipe: CompiledRecipe, workflow) -> dict:
    """Reject a compiled workflow whose optional factory silently removed a required node.

    This proves topology only. Model correctness, database contents and runtime fallback
    monitoring still require their own checks before an evaluation may run.
    """
    nodes = set(workflow._graph.get_graph().nodes)
    expected = {
        "graph_query": recipe.features.graph_query_enabled,
        "rewrite_query": recipe.features.corrective_retrieval_enabled,
        "rewrite_answer": recipe.features.answer_retry_enabled,
        "verify_retry": recipe.features.answer_retry_enabled,
    }
    mismatches = {
        name: {"expected": enabled, "present": name in nodes}
        for name, enabled in expected.items()
        if (name in nodes) != enabled
    }
    if mismatches:
        raise ValueError(f"compiled workflow does not match recipe: {mismatches}")
    return {
        "recipe": recipe.name,
        "nodes": sorted(nodes),
        "topology_verified": True,
        "runtime_verified": False,
    }


def compile_recipe(
    protocol: WorkflowProtocol, name: RecipeName, credentials: Mapping[str, str]
) -> CompiledRecipe:
    if name not in RECIPES:
        raise ValueError("unsupported recipe; S2 requires a proven historical implementation")
    roles = {}
    for label, binding in (
        ("primary", protocol.primary),
        ("fast", protocol.fast),
        ("judge", protocol.judge),
    ):
        endpoint = credentials.get(binding.base_url_env, "").strip()
        if endpoint:
            parsed = urlsplit(endpoint)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
            ):
                raise ValueError(f"invalid explicit endpoint for {label}")
        roles[label] = (binding, endpoint, credentials.get(binding.api_key_env, ""))
    # Primary, fast and HyDE currently share one endpoint/key in ChatModelRegistry.
    if roles["primary"][1:] != roles["fast"][1:]:
        raise ValueError(
            "current workflow requires primary and fast to share endpoint and credential"
        )
    settings = IsolatedAppSettings(
        _env_file=None,
        chat_primary_provider="openai",
        chat_primary_model=protocol.primary.model,
        chat_fast_provider="openai",
        chat_fast_model=protocol.fast.model,
        chat_judge_provider="openai",
        chat_judge_model=protocol.judge.model,
        openai_base_url=roles["primary"][1],
        openai_api_key=roles["primary"][2],
        chat_judge_base_url=roles["judge"][1],
        chat_judge_api_key=roles["judge"][2],
        temperature=0.1,
        processed_dir=protocol.processed_dir,
        vector_backend="chroma",
        chroma_dir=protocol.chroma_dir,
        collection_name=protocol.collection_name,
        embedding_text_provider="huggingface",
        embedding_text_model=str(protocol.embedding_model_dir),
        embedding_device="cpu",
        embedding_max_seq_length=1024,
        retrieval_mode="hybrid",
        top_k=8,
        hybrid_alpha=0.7,
        bm25_k1=1.5,
        bm25_b=0.75,
        reranker_enabled=name != "no_rerank",
        reranker_provider="huggingface",
        reranker_model=str(protocol.reranker_model_dir),
        reranker_device="cpu",
        bge_sparse_enabled=name != "no_sparse",
        bge_sparse_model=str(protocol.embedding_model_dir),
        hyde_enabled=(name == "hyde_on" or protocol.hyde_enabled) and name != "hyde_off",
        hyde_provider="openai",
        hyde_model=protocol.fast.model,
        graph_retrieval_enabled=True,
        graph_retrieval_top_k=5,
        graph_v2_dir=protocol.graph_nodes.path.parent,
        graph_entity_linking_enabled=name not in {"no_vector_entity_fallback", "no_entity_linking"},
        graph_entity_resolution_enabled=name != "no_entity_linking",
        graph_entity_model_path=protocol.graph_entity_model_dir,
        figure_index_dir=protocol.figure_index_dir,
        figure_evidence_path=None,
        # Legacy image_index is a positional list rather than query retrieval. Keep its
        # consumer out of this explicit text/graph recipe; captions stay in the corpus.
        multimodal_enabled=False,
        image_top_k=0,
        self_rag_enabled=True,
        self_rag_max_reflections=2,
        crag_enabled=True,
        crag_confidence_high=0.7,
        crag_confidence_low=0.3,
        llm_judge_enabled=name != "no_judge",
        memory_enabled=False,
        mcp_enabled=False,
        mcp_pre_answer_enabled=False,
        langsmith_tracing=False,
        no_evidence_policy="refuse",
        allow_ungrounded_answer=False,
    )
    features = IsolatedV2Features(
        _env_file=None,
        corrective_retrieval_enabled=name != "no_rewrite",
        max_rewrites=0 if name == "no_rewrite" else 2,
        answer_retry_enabled=True,
        graph_query_enabled=name != "s3",
        graph_query_text2cypher=True,
        neo4j_uri=credentials.get(protocol.neo4j_uri_env, ""),
        neo4j_user=credentials.get(protocol.neo4j_user_env, ""),
        neo4j_password=credentials.get(protocol.neo4j_password_env, ""),
    )
    public = {
        "recipe": name,
        "stage": "candidate_configuration",
        "protocol_sha256": canonical_sha(protocol.model_dump(mode="json")),
        "settings": _safe_settings(settings),
        "v2_features": _safe_settings(features),
        "model_families_declared": {key: value[0].family for key, value in roles.items()},
        "quality_certified": False,
        "runtime_verified": False,
        "scope": "text_and_graph; optional figure-description subset; no legacy image consumer",
        "entity_linking_ablation_scope": (
            "source-row material nodes without merges plus literal query matching; requires a separate unlinked graph"
            if name == "no_entity_linking"
            else None
        ),
        "structured_data_ablation_scope": (
            "legacy regex replaces graph measurements and material facts; common raw text and other settings preserved"
            if name == "regex_data"
            else None
        ),
    }
    public["recipe_sha256"] = canonical_sha(public)
    return CompiledRecipe(name, settings, features, public)


def inspect_local_inputs(protocol: WorkflowProtocol) -> dict:
    """Content integrity only, no model imports, database connection or index writes."""
    checks: list[dict] = []

    def bound(name: str, binding: BoundFile) -> bool:
        try:
            actual = file_sha(binding.path)
            ok = actual == binding.sha256
            checks.append(
                {
                    "name": name,
                    "status": "ok" if ok else "failed",
                    "path": str(binding.path),
                    "sha256": actual,
                    "expected_sha256": binding.sha256,
                }
            )
            return ok
        except OSError as error:
            checks.append(
                {
                    "name": name,
                    "status": "missing",
                    "path": str(binding.path),
                    "error_type": type(error).__name__,
                }
            )
            return False

    corpus_ok = bound("corpus_manifest", protocol.corpus_manifest)
    for name in ("graph_nodes", "graph_edges", "aliases"):
        bound(name, getattr(protocol, name))
    if corpus_ok:
        try:
            manifest = json.loads(protocol.corpus_manifest.path.read_text())
            if (
                manifest.get("schema") != SCHEMA
                or type(manifest.get("chunks")) is not int
                or manifest["chunks"] <= 0
            ):
                raise ValueError("invalid corpus manifest")
            expected = manifest["artifacts_sha256"]["chunk_preview.jsonl"]
            chunk = protocol.processed_dir / "chunk_preview.jsonl"
            bound("retrieval_chunks", BoundFile(path=chunk, sha256=expected))
            # Bind every source, not only the presence of a manifest or file count.
            failures = []
            for path, digest in manifest["inputs_sha256"].items():
                try:
                    if file_sha(Path(path)) != digest:
                        failures.append(path)
                except OSError:
                    failures.append(path)
            checks.append(
                {
                    "name": "corpus_sources",
                    "status": "failed" if failures else "ok",
                    "checked": len(manifest["inputs_sha256"]),
                    "failures": failures,
                }
            )
        except (OSError, ValueError, KeyError, TypeError) as error:
            checks.append(
                {"name": "corpus_contract", "status": "failed", "error_type": type(error).__name__}
            )
    for name, directory in (
        ("embedding_model", protocol.embedding_model_dir),
        ("reranker_model", protocol.reranker_model_dir),
        ("graph_entity_model", protocol.graph_entity_model_dir),
    ):
        files = sorted(directory.rglob("*")) if directory.is_dir() else []
        # Hash actual files (including weight targets behind cache symlinks), never infer
        # a complete local model from config.json or a snapshot directory alone.
        regular = [p for p in files if p.is_file()]
        weights = [p for p in regular if p.suffix in {".safetensors", ".bin"}]
        file_hashes = {str(p.relative_to(directory)): file_sha(p) for p in regular}
        required = ("config.json", "tokenizer_config.json")
        complete = bool(weights) and all((directory / n).is_file() for n in required)
        checks.append(
            {
                "name": name,
                "status": "present_unloaded" if complete else "missing_or_incomplete",
                "path": str(directory),
                "files_sha256": file_hashes,
                "content_sha256": canonical_sha(file_hashes),
            }
        )
    for name, path in (
        ("dense_store", protocol.chroma_dir / "chroma.sqlite3"),
        ("sparse_index", protocol.processed_dir / "sparse_index.jsonl"),
    ):
        exists = path.is_file() and path.stat().st_size > 0
        checks.append(
            {
                "name": name,
                "path": str(path),
                "status": "present_unverified" if exists else "missing",
                "sha256": file_sha(path) if exists else None,
            }
        )
    if protocol.figure_index_dir is not None:
        path = protocol.figure_index_dir / "manifest.json"
        checks.append(
            {
                "name": "figure_index",
                "path": str(path),
                "status": "present_unverified" if path.is_file() else "missing",
                "sha256": file_sha(path) if path.is_file() else None,
            }
        )
    integrity_passed = all(
        check["status"] not in {"failed", "missing"}
        for check in checks
        if check["name"]
        in {
            "corpus_manifest",
            "graph_nodes",
            "graph_edges",
            "aliases",
            "retrieval_chunks",
            "corpus_sources",
            "corpus_contract",
        }
    )
    return {
        "checks": checks,
        "bound_input_integrity_passed": integrity_passed,
        "runtime_verified": False,
        "models_loaded": 0,
        "database_connections": 0,
        "model_api_calls": 0,
        "production_configuration_changed": False,
        "pending_runtime_checks": [
            "dense collection content equals bound corpus",
            "sparse index content/model binding",
            "local model load and retrieval",
            "compiled workflow nodes match recipe",
            "live Neo4j matches bound source graph and Text2Cypher is available",
            "actual fallback/usage tracing",
            "optional figure index source/encoder validation",
        ],
        "pending_scientific_gates": [
            "approved benchmark and judge calibration",
            "historical S2 identity",
            "complete entity-linking ablation",
            "regex-data ablation",
            "full multimodal scope",
            "actual S0-S4 and ablation runs",
        ],
    }


def prepare_matrix(protocol: WorkflowProtocol, credentials: Mapping[str, str]) -> dict:
    recipes = [compile_recipe(protocol, name, credentials).public for name in RECIPES]
    return {
        "schema": "qa_workflow_preparation_v1",
        "recipes": recipes,
        "inputs": inspect_local_inputs(protocol),
        "status": "prepared_runtime_unverified",
        "quality_certified": False,
        "runtime_verified": False,
        "training_authorized": False,
        "human_review_authorized": False,
    }
