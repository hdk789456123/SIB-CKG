from __future__ import annotations

import hashlib
import importlib
import json
import os
from dataclasses import replace

import pytest

from backend.config.settings import AppSettings
from backend.infrastructure.graph.v2_retrieval import graph_v2_retrieve
from backend.infrastructure.retrieval.graph_retrieval import retrieve_graph_context
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings


@pytest.fixture
def graph(tmp_path):
    directory = tmp_path / "data/kg/v2.0"
    directory.mkdir(parents=True)
    nodes, edges = [], []
    for number, formula in enumerate(("Na3V2(PO4)3", "NaFePO4"), start=1):
        material, measurement, evidence, publication = (
            f"{kind}{number}" for kind in ("m", "x", "e", "p")
        )
        nodes.extend(
            [
                {
                    "id": material,
                    "_label": "Material",
                    "label": formula,
                    "formula": formula,
                    "mentions": [f"sample-{number}"],
                    "family": "polyanion",
                },
                {
                    "id": measurement,
                    "_label": "Measurement",
                    "value": 118 + number,
                    "property": "specific_capacity",
                    "unit": "mAh/g",
                    "c_rate": number,
                    "paper_id": f"P{number}",
                    "grounding_status": "pass",
                },
                {
                    "id": evidence,
                    "_label": "Evidence",
                    "chunk_id": f"chunk-{number}",
                    "paper_id": f"P{number}",
                    "modality": "text",
                },
                {
                    "id": publication,
                    "_label": "Publication",
                    "_key": f"P{number}",
                    "title": f"Cathode study P{number}",
                    "doi": f"10.1234/example{number}",
                },
            ]
        )
        edges.extend(
            [
                {"source": material, "target": measurement, "relation": "HAS_MEASUREMENT"},
                {
                    "source": measurement,
                    "target": evidence,
                    "relation": "SUPPORTED_BY",
                    "quote": f"Quote {number}.",
                },
                {"source": evidence, "target": publication, "relation": "FROM"},
                {"source": material, "target": publication, "relation": "REPORTED_IN"},
            ]
        )
    for name, rows in (("nodes", nodes), ("edges", edges)):
        (directory / f"{name}.jsonl").write_text("\n".join(map(json.dumps, rows)) + "\n")
    aliases = directory.parent / "aliases.csv"
    aliases.write_text("alias,formula\nNVP,Na3V2(PO4)3\n")
    model = tmp_path / "model"
    model.mkdir()
    return directory, aliases, model


def _runtime(graph, **kwargs):
    directory, aliases, model = graph
    return RetrievalRuntimeSettings.from_app_settings(
        AppSettings(
            _env_file=None,
            project_root=directory.parents[2],
            graph_v2_dir=directory,
            graph_entity_linking_enabled=True,
            graph_entity_model_path=model,
            **kwargs,
        )
    )


def _factory_module():
    try:
        return importlib.import_module("backend.infrastructure.retrieval.graph_entity_linking")
    except ModuleNotFoundError:
        pytest.fail("local graph entity embedder factory is missing")


def _embedder(calls):
    def embed(texts):
        calls.append(list(texts))
        return [[0.0, 1.0] if text == "NaFePO4" else [1.0, 0.0] for text in texts]

    return embed


def test_runtime_flag_and_local_path_flow_without_loading(graph, monkeypatch):
    module = _factory_module()
    factory_calls, encode_calls = [], []

    def factory(path):
        factory_calls.append(path)
        return _embedder(encode_calls)

    monkeypatch.setattr(module, "build_local_graph_embedder", factory)
    runtime = _runtime(graph)
    assert runtime.graph_entity_linking_enabled is True
    assert runtime.graph_entity_model_path == graph[2]
    payload = retrieve_graph_context("vanadium framework capacity", runtime)
    assert payload is not None and len(payload.evidence_documents) == 1
    document = payload.evidence_documents[0]
    assert document.metadata["material_id"] == "m1"
    assert document.metadata["paper_id"] == "P1"
    assert document.metadata["evidence_id"] == "e1"
    assert document.metadata["measurement_id"] == "x1"
    assert document.metadata["conditions"] == {"c_rate": 1}
    assert document.metadata["evidence_quote"] == "Quote 1."
    assert document.metadata["entity_link_method"] == "vector"
    assert factory_calls == [graph[2]] and len(encode_calls) == 2


def test_full_entity_resolution_ablation_disables_alias_formula_and_vector_layer(
    graph, monkeypatch
):
    module = _factory_module()
    monkeypatch.setattr(
        module,
        "build_local_graph_embedder",
        lambda *a: pytest.fail("full ablation loaded vector linker"),
    )

    observed = {}

    def retrieve(query, **kwargs):
        observed.update(kwargs)
        return [], [], []

    monkeypatch.setattr("backend.infrastructure.graph.v2_retrieval.graph_v2_retrieve", retrieve)
    runtime = _runtime(graph)
    runtime = replace(
        runtime,
        graph_entity_resolution_enabled=False,
        graph_entity_linking_enabled=False,
    )
    retrieve_graph_context("NVP capacity", runtime)
    assert observed["entity_resolution_enabled"] is False
    assert observed["vector_embedder_factory"] is None
    assert observed["vector_cache_key"] is None


@pytest.mark.parametrize("mode", ["disabled", "missing_path", "legacy", "graph_disabled"])
def test_disabled_path_never_builds_or_encodes(graph, monkeypatch, mode):
    module = _factory_module()
    monkeypatch.setattr(
        module, "build_local_graph_embedder", lambda *a: pytest.fail("disabled factory called")
    )
    runtime = _runtime(graph)
    field = {
        "disabled": {"graph_entity_linking_enabled": False},
        "missing_path": {"graph_entity_model_path": None},
        "legacy": {"graph_v2_dir": None},
        "graph_disabled": {"graph_retrieval_enabled": False},
    }[mode]
    retrieve_graph_context("vanadium framework capacity", replace(runtime, **field))


@pytest.mark.parametrize(
    "query",
    [
        "NVP capacity",
        "Na3V2(PO4)3 capacity",
        "sample-1 capacity",
        "NaFePO4 average voltage",
        "Na99XeO99 capacity",
        "Na3V2(PO4 capacity",
        "Na3V2(PO4) capacity",
        "Na0.67Ni?MnO2 capacity",
        "Na1/0MnO2 capacity",
        "Na₉₉XeO₉₉ capacity",
        r"\mathrm{Na}_{99}\mathrm{Xe}\mathrm{O}_{99} capacity",
        "layered oxide Na1-xMxO2 capacity",
        "Cathode study P2 Na1-xMxO2 capacity",
        "polyanion capacity",
        "NASICON capacity",
        "Cathode study P2 capacity",
        "P9999 capacity",
        "10.9999/nonexistent capacity",
        "capacity?",
        "比容量是多少",
        "性能如何",
        "NaCl vanadium framework capacity",
        "LiF vanadium framework capacity",
        "NaFeO capacity",
        "P1 P9999 vanadium framework capacity",
        "10.1234/example1 10.9999/missing vanadium capacity",
    ],
)
def test_explicit_constraints_and_generic_questions_do_not_use_vector(graph, monkeypatch, query):
    module = _factory_module()
    monkeypatch.setattr(
        module, "build_local_graph_embedder", lambda *a: pytest.fail("ineligible factory called")
    )
    retrieve_graph_context(query, _runtime(graph))


@pytest.mark.parametrize(
    "query",
    [
        "layered oxide Na1-xMxO2 capacity",
        "Cathode study P2 Na1-xMxO2 capacity",
        "polyanion Na₉₉XeO₉₉ capacity",
        "NVP Na1/0MnO2 capacity",
        "NVP Na3V2(PO4) capacity",
        "NVP NaCl capacity",
        "P1 P9999 vanadium framework capacity",
        "10.1234/example1 10.9999/missing vanadium capacity",
        "Na_xMnO2 manganese capacity",
        "K2MnFe(CN)6 iron framework capacity",
        "FePO4 iron phosphate capacity",
        "FeO iron framework capacity",
        "KCl iron framework capacity",
    ],
)
def test_failed_explicit_chemical_constraint_stays_failed(graph, query):
    directory, aliases, _ = graph
    assert graph_v2_retrieve(query, graph_dir=directory, aliases_path=aliases)[0] == []


def test_direct_injection_selects_one_material_id_without_formula_broadening(graph):
    directory, aliases, _ = graph
    path = directory / "nodes.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    next(row for row in rows if row["id"] == "m2").update(
        label="Na3V2(PO4)3/C", formula="Na3V2(PO4)3/C"
    )
    path.write_text("\n".join(map(json.dumps, rows)) + "\n")
    before = {
        p: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (path, directory / "edges.jsonl", aliases)
    }
    calls = []

    def embed(texts):
        calls.append(list(texts))
        return [[0.0, 1.0] if text.endswith("/C") else [1.0, 0.0] for text in texts]

    docs, _, _ = graph_v2_retrieve(
        "vanadium framework capacity",
        graph_dir=directory,
        aliases_path=aliases,
        vector_embedder=embed,
    )
    assert [doc.metadata["material_id"] for doc in docs] == ["m1"]
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in before} == before


def test_ambiguous_duplicate_material_label_does_not_select_either_identity(graph):
    directory, aliases, _ = graph
    path = directory / "nodes.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    next(row for row in rows if row["id"] == "m2").update(
        label="Na3V2(PO4)3", formula="Na3V2(PO4)3"
    )
    path.write_text("\n".join(map(json.dumps, rows)) + "\n")
    docs, _, _ = graph_v2_retrieve(
        "vanadium framework capacity",
        graph_dir=directory,
        aliases_path=aliases,
        vector_embedder=_embedder([]),
    )
    assert docs == []


@pytest.mark.parametrize("changed_file", ["nodes.jsonl", "edges.jsonl", "aliases.csv"])
def test_snapshot_changes_rebuild_candidate_vectors(graph, changed_file):
    directory, aliases, _ = graph
    calls = []
    embed = _embedder(calls)
    kwargs = {"graph_dir": directory, "aliases_path": aliases, "vector_embedder": embed}
    graph_v2_retrieve("vanadium framework capacity", **kwargs)
    graph_v2_retrieve("vanadium framework capacity", **kwargs)
    assert sum(len(batch) == 2 for batch in calls) == 1
    path = aliases if changed_file == "aliases.csv" else directory / changed_file
    stamp = path.stat()
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns + 1_000_000))
    graph_v2_retrieve("vanadium framework capacity", **kwargs)
    assert sum(len(batch) == 2 for batch in calls) == 2


def test_vector_factory_failure_keeps_deterministic_results(graph, monkeypatch):
    module = _factory_module()

    def unavailable(*args):
        raise ImportError("optional local model unavailable")

    monkeypatch.setattr(module, "build_local_graph_embedder", unavailable)
    runtime = _runtime(graph)
    assert retrieve_graph_context("vanadium framework capacity", runtime) is None
    assert retrieve_graph_context("NVP capacity", runtime).evidence_documents


def test_local_model_file_change_invalidates_candidate_cache(graph, monkeypatch):
    module = _factory_module()
    config = graph[2] / "config.json"
    config.write_text("v1")
    runtime = _runtime(graph)
    calls = []

    def factory(path):
        version = config.read_text()
        calls.append(version)

        def embed(texts):
            return [
                [1.0, 0.0]
                if text == ("Na3V2(PO4)3" if version == "v1" else "NaFePO4")
                or text == "vanadium framework capacity"
                else [0.0, 1.0]
                for text in texts
            ]

        return embed

    monkeypatch.setattr(module, "build_local_graph_embedder", factory)
    first = retrieve_graph_context("vanadium framework capacity", runtime)
    assert first.evidence_documents[0].metadata["material_id"] == "m1"
    stamp = config.stat()
    config.write_text("v2")
    os.utime(config, ns=(stamp.st_atime_ns, stamp.st_mtime_ns + 1_000_000))
    second = retrieve_graph_context("vanadium framework capacity", runtime)
    assert second.evidence_documents[0].metadata["material_id"] == "m2"
    assert calls == ["v1", "v2"]


def test_direct_embedder_configurations_are_isolated_and_cache_is_bounded(graph):
    import backend.infrastructure.graph.v2_retrieval as module

    directory, aliases, _ = graph
    calls = []
    embed = _embedder(calls)
    for version in range(3):
        graph_v2_retrieve(
            "vanadium framework capacity",
            graph_dir=directory,
            aliases_path=aliases,
            vector_embedder=embed,
            vector_cache_key=f"config-{version}",
        )
    assert sum(len(batch) == 2 for batch in calls) == 3
    snapshot = module._load_snapshot(
        str(directory.resolve()),
        module._stamp(directory / "nodes.jsonl"),
        module._stamp(directory / "edges.jsonl"),
        str(aliases.resolve()),
        module._stamp(aliases),
    )
    assert len(snapshot.vector_cache) == 2
    assert module._load_snapshot.cache_info().maxsize == 2
