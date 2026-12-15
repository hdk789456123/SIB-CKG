from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from pydantic import ValidationError

from backend.config.settings import AppSettings
from backend.infrastructure.eval.workflow_protocol import (
    RECIPES,
    WorkflowProtocol,
    compile_recipe,
    inspect_local_inputs,
    prepare_matrix,
    verify_workflow_topology,
)
from backend.infrastructure.retrieval import sparse
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from scripts import prepare_qa_workflows as cli


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bind(path):
    return {"path": str(path), "sha256": sha(path)}


@pytest.fixture
def protocol_dict(tmp_path):
    root = Path(__file__).resolve().parents[3]
    source = tmp_path / "source.md"
    source.write_text("frozen source")
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    chunks = corpus / "chunk_preview.jsonl"
    chunks.write_text(json.dumps({"page_content": "source", "metadata": {"chunk_id": "x"}}) + "\n")
    manifest = corpus / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema": "registry_retrieval_corpus_v1",
                "chunks": 1,
                "artifacts_sha256": {"chunk_preview.jsonl": sha(chunks)},
                "inputs_sha256": {str(source): sha(source)},
            }
        )
    )
    graph = tmp_path / "graph"
    graph.mkdir()
    for name in ("nodes.jsonl", "edges.jsonl"):
        (graph / name).write_text("{}\n")
    model = tmp_path / "model"
    model.mkdir()
    for name in ("config.json", "tokenizer_config.json"):
        (model / name).write_text("{}")
    (model / "model.safetensors").write_bytes(b"synthetic weights, never loaded")
    return {
        "schema_version": "qa_workflow_protocol_v1",
        "primary": {
            "model": "qwen-test",
            "family": "qwen",
            "api_key_env": "TEST_KEY",
            "base_url_env": "TEST_URL",
        },
        "fast": {
            "model": "qwen-fast",
            "family": "qwen",
            "api_key_env": "TEST_KEY",
            "base_url_env": "TEST_URL",
        },
        "judge": {
            "model": "deepseek-test",
            "family": "deepseek",
            "api_key_env": "JUDGE_KEY",
            "base_url_env": "JUDGE_URL",
        },
        "corpus_manifest": bind(manifest),
        "graph_nodes": bind(graph / "nodes.jsonl"),
        "graph_edges": bind(graph / "edges.jsonl"),
        "aliases": bind(root / "data/kg/aliases.csv"),
        "processed_dir": str(corpus),
        "chroma_dir": str(tmp_path / "chroma"),
        "collection_name": "test",
        "embedding_model_dir": str(model),
        "reranker_model_dir": str(model),
        "graph_entity_model_dir": str(model),
    }


@pytest.fixture
def credentials():
    return {
        "TEST_KEY": "secret-primary-123",
        "TEST_URL": "https://primary.example.invalid/v1",
        "JUDGE_KEY": "secret-judge-456",
        "JUDGE_URL": "https://judge.example.invalid/v1",
        "NEO4J_PASSWORD": "secret-database-789",
        "NEO4J_URI": "bolt://localhost:7687",
        "NEO4J_USER": "review",
    }


def test_s3_only_removes_graph_query_tool(protocol_dict, credentials):
    protocol = WorkflowProtocol.model_validate(protocol_dict)
    s3, s4 = (compile_recipe(protocol, name, credentials) for name in ("s3", "s4"))
    assert s3.settings == s4.settings
    a, b = s3.features.model_dump(), s4.features.model_dump()
    assert {k for k in a if a[k] != b[k]} == {"graph_query_enabled"}
    assert not a["graph_query_enabled"] and b["graph_query_enabled"]
    assert s3.settings.graph_retrieval_enabled
    assert s3.settings.graph_v2_dir == protocol.graph_nodes.path.parent


def test_process_and_dotenv_cannot_override_compiled_settings(
    protocol_dict, credentials, monkeypatch, tmp_path
):
    protocol = WorkflowProtocol.model_validate(protocol_dict)
    before = compile_recipe(protocol, "s3", credentials)
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("TOP_K=901\nMCP_ENABLED=true\nGRAPH_QUERY_ENABLED=true\n")
    for key, value in {
        "TOP_K": "902",
        "GRAPH_QUERY_ENABLED": "true",
        "CHAT_PRIMARY_MODEL": "intruder",
        "BGE_SPARSE_MODEL": "intruder",
        "CORRECTIVE_RETRIEVAL_ENABLED": "false",
        "MEMORY_ENABLED": "true",
        "FIGURE_INDEX_DIR": "/wrong",
    }.items():
        monkeypatch.setenv(key, value)
    after = compile_recipe(protocol, "s3", credentials)
    assert after.public == before.public
    assert after.container().v2_features is after.features
    assert after.container().settings is after.settings
    runtime = RetrievalRuntimeSettings.from_app_settings(after.settings)
    assert runtime.bge_sparse_model == str(protocol.embedding_model_dir)


def test_only_named_variant_changes(protocol_dict, credentials):
    protocol = WorkflowProtocol.model_validate(protocol_dict)
    base = compile_recipe(protocol, "s4", credentials)
    expected = {
        "no_judge": ({"llm_judge_enabled"}, set()),
        "no_rerank": ({"reranker_enabled"}, set()),
        "no_vector_entity_fallback": ({"graph_entity_linking_enabled"}, set()),
        "no_entity_linking": (
            {"graph_entity_linking_enabled", "graph_entity_resolution_enabled"},
            set(),
        ),
        "no_sparse": ({"bge_sparse_enabled"}, set()),
        "no_rewrite": (set(), {"corrective_retrieval_enabled", "max_rewrites"}),
        "hyde_on": ({"hyde_enabled"}, set()),
        "hyde_off": (set(), set()),
    }
    for name, (settings_diff, features_diff) in expected.items():
        variant = compile_recipe(protocol, name, credentials)
        assert {
            k
            for k, v in base.settings.model_dump().items()
            if variant.settings.model_dump()[k] != v
        } == settings_diff
        assert {
            k
            for k, v in base.features.model_dump().items()
            if variant.features.model_dump()[k] != v
        } == features_diff


def test_matrix_has_no_credentials_or_endpoint_values(protocol_dict, credentials):
    matrix = prepare_matrix(WorkflowProtocol.model_validate(protocol_dict), credentials)
    encoded = json.dumps(matrix)
    for value in credentials.values():
        if value != "review":
            assert value not in encoded
    assert len(matrix["recipes"]) == len(RECIPES)
    assert matrix["inputs"]["models_loaded"] == matrix["inputs"]["model_api_calls"] == 0
    assert matrix["runtime_verified"] is False
    assert all(r["quality_certified"] is False for r in matrix["recipes"])


@pytest.mark.parametrize(
    "mutation", ["unknown", "relative", "cross_graph", "same_family", "wrong_alias"]
)
def test_invalid_protocol_cannot_be_compiled(protocol_dict, mutation, tmp_path):
    if mutation == "unknown":
        protocol_dict["inferred_s2_revision"] = "anything"
    elif mutation == "relative":
        protocol_dict["processed_dir"] = "data/processed"
    elif mutation == "cross_graph":
        protocol_dict["graph_edges"]["path"] = str(tmp_path / "other/edges.jsonl")
    elif mutation == "same_family":
        protocol_dict["judge"]["family"] = "QWEN"
    else:
        protocol_dict["aliases"]["path"] = str(tmp_path / "alternate.csv")
    with pytest.raises(ValidationError):
        WorkflowProtocol.model_validate(protocol_dict)


@pytest.mark.parametrize("name", ["s2", "typo"])
def test_unimplemented_systems_cannot_be_relabelled(protocol_dict, credentials, name):
    with pytest.raises(ValueError, match="unsupported"):
        compile_recipe(WorkflowProtocol.model_validate(protocol_dict), name, credentials)


def test_no_entity_linking_is_a_real_full_linker_ablation(protocol_dict, credentials):
    protocol = WorkflowProtocol.model_validate(protocol_dict)
    recipe = compile_recipe(protocol, "no_entity_linking", credentials)
    assert recipe.settings.graph_entity_resolution_enabled is False
    assert recipe.settings.graph_entity_linking_enabled is False


@pytest.mark.parametrize("url", ["not-url", "file:///tmp/model", "https://username:secret@host/v1"])
def test_invalid_endpoints_rejected_without_echoing_secret(protocol_dict, credentials, url):
    credentials["TEST_URL"] = url
    with pytest.raises(ValueError, match="invalid explicit endpoint") as error:
        compile_recipe(WorkflowProtocol.model_validate(protocol_dict), "s4", credentials)
    assert url not in str(error.value)


def test_fast_cannot_silently_use_primary_endpoint(protocol_dict, credentials):
    protocol_dict["fast"]["base_url_env"] = "OTHER_URL"
    credentials["OTHER_URL"] = "https://other.example.invalid"
    with pytest.raises(ValueError, match="share endpoint"):
        compile_recipe(WorkflowProtocol.model_validate(protocol_dict), "s4", credentials)


def test_input_audit_distinguishes_missing_and_present_unverified(protocol_dict):
    protocol = WorkflowProtocol.model_validate(protocol_dict)
    result = inspect_local_inputs(protocol)
    checks = {c["name"]: c for c in result["checks"]}
    assert checks["corpus_sources"]["status"] == checks["retrieval_chunks"]["status"] == "ok"
    assert checks["dense_store"]["status"] == checks["sparse_index"]["status"] == "missing"
    assert checks["embedding_model"]["status"] == "present_unloaded"
    protocol.chroma_dir.mkdir()
    (protocol.chroma_dir / "chroma.sqlite3").write_text("not a usable database")
    (protocol.processed_dir / "sparse_index.jsonl").write_text("not usable vectors")
    checks = {c["name"]: c for c in inspect_local_inputs(protocol)["checks"]}
    assert (
        checks["dense_store"]["status"] == checks["sparse_index"]["status"] == "present_unverified"
    )
    assert result["runtime_verified"] is False


@pytest.mark.parametrize("target", ["source", "chunks", "manifest", "graph"])
def test_changed_inputs_are_reported(protocol_dict, target, tmp_path):
    protocol = WorkflowProtocol.model_validate(protocol_dict)
    path = {
        "source": tmp_path / "source.md",
        "chunks": protocol.processed_dir / "chunk_preview.jsonl",
        "manifest": protocol.corpus_manifest.path,
        "graph": protocol.graph_nodes.path,
    }[target]
    path.write_text("changed")
    checks = {c["name"]: c for c in inspect_local_inputs(protocol)["checks"]}
    assert (
        checks[
            {
                "source": "corpus_sources",
                "chunks": "retrieval_chunks",
                "manifest": "corpus_manifest",
                "graph": "graph_nodes",
            }[target]
        ]["status"]
        == "failed"
    )


def test_model_folder_with_only_config_is_not_complete(protocol_dict):
    protocol = WorkflowProtocol.model_validate(protocol_dict)
    (protocol.embedding_model_dir / "model.safetensors").unlink()
    checks = {c["name"]: c for c in inspect_local_inputs(protocol)["checks"]}
    assert checks["embedding_model"]["status"] == "missing_or_incomplete"


def test_cli_preparation_is_new_output_and_does_not_construct_container(
    protocol_dict, credentials, tmp_path, monkeypatch
):
    from backend.config.containers import Container

    def forbidden(*args, **kwargs):
        pytest.fail("preparation must never construct a container or model")

    monkeypatch.setattr(Container, "__init__", forbidden)
    before = dict(__import__("os").environ)
    path, env, out = tmp_path / "protocol.json", tmp_path / "secrets.env", tmp_path / "out"
    path.write_text(json.dumps(protocol_dict))
    env.write_text("\n".join(f"{k}={v}" for k, v in credentials.items()))
    assert cli.main(["--protocol", str(path), "--env-file", str(env), "--out-dir", str(out)]) == 0
    assert dict(__import__("os").environ) == before
    original = (out / "matrix.json").read_bytes()
    with pytest.raises(FileExistsError):
        cli.main(["--protocol", str(path), "--env-file", str(env), "--out-dir", str(out)])
    assert (out / "matrix.json").read_bytes() == original


def test_sparse_model_and_injected_encoder_have_separate_cache_entries(protocol_dict, monkeypatch):
    protocol = WorkflowProtocol.model_validate(protocol_dict)
    (protocol.processed_dir / "sparse_index.jsonl").write_text('{"one": 1}\n')
    runtime = RetrievalRuntimeSettings.from_app_settings(AppSettings(_env_file=None))
    runtime = replace(
        runtime, processed_dir=protocol.processed_dir, bge_sparse_model="frozen-model"
    )

    class Encoder:
        __hash__ = None  # injected dataclass-like encoders need not be hashable

        def __init__(self, token):
            self.token = token

        def encode(self, texts):
            return [{self.token: 1} for _ in texts]

    calls = []
    monkeypatch.setattr(sparse, "load_chunk_documents", lambda path: [Document(page_content="one")])
    monkeypatch.setattr(sparse, "_get_encoder", lambda model: calls.append(model) or Encoder("one"))
    monkeypatch.setenv("BGE_SPARSE_MODEL", "must-not-be-used")
    sparse._INDEX_CACHE.clear()
    assert sparse.search_sparse_candidates("x", runtime, top_k=1)
    assert calls == ["frozen-model"]
    assert sparse.search_sparse_candidates(
        "x", replace(runtime, bge_sparse_model="second"), top_k=1
    )
    assert calls == ["frozen-model", "second"]
    assert sparse.search_sparse_candidates("x", runtime, top_k=1, encoder=Encoder("one"))
    assert sparse.search_sparse_candidates("x", runtime, top_k=1, encoder=Encoder("absent")) == []
    sparse._INDEX_CACHE.clear()


def test_runtime_resolves_sparse_model_once(monkeypatch):
    monkeypatch.setenv("BGE_SPARSE_MODEL", "chosen")
    runtime = RetrievalRuntimeSettings.from_app_settings(AppSettings(_env_file=None))
    monkeypatch.setenv("BGE_SPARSE_MODEL", "changed")
    assert runtime.bge_sparse_model == "chosen"


def test_actual_workflow_compilation_respects_injected_flags(
    protocol_dict, credentials, monkeypatch
):
    import backend.config.containers as containers

    class Registry:
        def is_configured(self, role):
            return True

        def get(self, role, **options):
            return object()

    monkeypatch.setattr(
        containers,
        "build_graph_query_tool",
        lambda features, settings: object() if features.graph_query_enabled else None,
    )
    compiled = {}
    protocol = WorkflowProtocol.model_validate(protocol_dict)
    for name in ("s3", "s4"):
        recipe = compile_recipe(protocol, name, credentials)
        container = recipe.container()
        container.__dict__["chat_model_registry"] = Registry()
        container.__dict__["checkpointer_factory"] = SimpleNamespace(build=lambda: None)
        compiled[name] = verify_workflow_topology(recipe, container.research_workflow)
    assert set(compiled["s4"]["nodes"]) - set(compiled["s3"]["nodes"]) == {"graph_query"}


@pytest.mark.parametrize(
    "missing", ["graph_query", "rewrite_query", "rewrite_answer", "verify_retry"]
)
def test_optional_factory_degradation_cannot_pass_topology(protocol_dict, credentials, missing):
    recipe = compile_recipe(WorkflowProtocol.model_validate(protocol_dict), "s4", credentials)
    nodes = {"graph_query", "rewrite_query", "rewrite_answer", "verify_retry"} - {missing}
    workflow = SimpleNamespace(
        _graph=SimpleNamespace(get_graph=lambda: SimpleNamespace(nodes=nodes))
    )
    with pytest.raises(ValueError, match="does not match recipe"):
        verify_workflow_topology(recipe, workflow)
