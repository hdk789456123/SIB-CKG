from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

from backend.config.settings import AppSettings
from backend.domain.chat import TaskType
from backend.domain.citation import Citation
from backend.infrastructure.graph.entity_resolution import AliasTable, EntityResolver
from backend.infrastructure.graph.kg_builder import KnowledgeGraphBuilder
from backend.infrastructure.graph.kg_store import write_graph_files
from backend.infrastructure.graph.source_measurements import SourceMeasurementGraphBuilder
from backend.infrastructure.graph.v2_retrieval import graph_v2_retrieve
from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord
from backend.infrastructure.research.answering import AnswerService
from backend.infrastructure.research.retrieval import RetrievalService
from backend.infrastructure.retrieval.citations import append_graph_citations, build_graph_citations
from backend.infrastructure.retrieval.graph_retrieval import retrieve_graph_context
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.workflows.research.nodes.finalize import make_finalize_node


def _record(**changes):
    return {
        "paper_id": "P0594", "material_mention": "NMO", "formula": "Na0.67MnO2",
        "property": "diffusion_coefficient", "value": 1e-11, "unit": "cm2/s",
        "evidence_quote": "Unmodified NMO has diffusion from 1e-12 to 1e-11 cm2/s.",
        "chunk_id": "shared-paragraph", "grounding_status": "pass", "grounding_similarity": 1.0,
        "extraction_run_id": "source-query-fixture", "temperature_C": 0, "cycle_number": 100,
        **changes,
    }


@pytest.fixture
def source_graph(tmp_path):
    rows = [
        _record(),
        _record(material_mention="NMO/1CeO2", formula="Na0.67MnO2/CeO2", evidence_quote="Modified NMO/1CeO2 has diffusion from 1e-11 to 1e-10 cm2/s."),
        _record(paper_id="P0600", formula="Na0.44MnO2", chunk_id="other-paper"),
        _record(material_mention="NaNMO", evidence_quote="NaNMO diffusion is 1e-11 cm2/s."),
        _record(material_mention="nmo", formula="Na0.67NiO2", evidence_quote="Lowercase nmo diffusion is 1e-11 cm2/s."),
    ]
    builder = SourceMeasurementGraphBuilder(graph_version="source-query-fixture")
    for number, row in enumerate(rows, 1):
        builder.add_source_measurement(row, source_input_sha256="a" * 64, source_line_number=number)
        builder.add_publication(row["paper_id"], title=f"Study {row['paper_id']}", doi=f"10.1234/{row['paper_id']}")
    directory = tmp_path / "graph"
    write_graph_files(builder.graph, directory)
    aliases = tmp_path / "aliases.csv"
    aliases.write_text("alias,formula\nNMO,Na0.44MnO2\n")
    return directory, aliases


def _query(source_graph, query):
    directory, aliases = source_graph
    return graph_v2_retrieve(query, graph_dir=directory, aliases_path=aliases, top_k=100)


def test_source_rows_display_sample_and_retain_actual_schema_and_provenance(source_graph):
    documents, entities, _ = _query(source_graph, "P0594 Na0.67MnO2 diffusion")
    assert len(documents) == 3
    assert set(entities) == {"NMO", "NMO/1CeO2", "NaNMO"}
    for doc in documents:
        meta = doc.metadata
        assert f"材料: {meta['material_mention']}\n" in doc.page_content
        assert "化学式: Na0.67MnO2" in doc.page_content
        assert meta["material"] == meta["material_mention"]
        assert meta["material_formula"] == ("Na0.67MnO2/CeO2" if meta["material"] == "NMO/1CeO2" else "Na0.67MnO2")
        assert meta["material_composition"] == "Na0.67MnO2"
        assert meta["graph_schema"] == "kg-source-measurements-v2.2"
        assert meta["graph_version"] == "source-query-fixture"
        assert meta["measurement_identity"] == "source_row_measurement_v1"
        assert meta["source_input_sha256"] == "a" * 64
        assert type(meta["source_line_number"]) is int
        assert len(meta["source_record_sha256"]) == 64 and meta["sample_key"]
        assert meta["claim_support"] == "not_assessed"
        assert meta["conditions"] == {"cycle_number": 100, "temperature_C": 0}
        assert meta["grounding_status"] == "pass"
        assert meta["evidence_quote"] in doc.page_content
        assert f"原始记录行: {meta['source_line_number']}" in doc.page_content


@pytest.mark.parametrize("query,expected", [
    ("P0594 NMO diffusion", {1}),
    ("P0594 NMO/1CeO2 diffusion", {2}),
    ("P0594 NMO/1CeO2的扩散系数", {2}),
    ("P0594 (NMO/1CeO2) diffusion", {2}),
    ("P0594 NMO/1CeO2. diffusion", {2}),
    ("P0594 NMO 与 NMO/1CeO2 的扩散系数", {1, 2}),
    ("NMO diffusion", {1, 3}),
    ("P0600 NMO diffusion", {3}),
    ("P0594 NaNMO diffusion", {4}),
    ("P0594 nmo diffusion", {5}),
    ("P0594 NMO Na0.67MnO2 diffusion", {1}),
    ("P0594 NMO Na0.44MnO2 diffusion", set()),
    ("P0594 NMO Na99XeO99 diffusion", set()),
    ("P9999 NMO diffusion", set()),
    ("P0594 NMO/7CeO2 diffusion", set()),
    ("P0594 NMO-700 diffusion", set()),
])
def test_exact_sample_constraints_never_broaden_to_siblings_or_global_alias(source_graph, query, expected):
    documents, _, _ = _query(source_graph, query)
    assert {doc.metadata.get("source_line_number") for doc in documents} == expected


def test_formula_family_and_paper_queries_still_include_distinct_source_measurements(source_graph):
    for query, count in (("P0594 diffusion", 4), ("Na0.67MnO2 diffusion", 3), ("layered oxide diffusion", 4)):
        documents, _, _ = _query(source_graph, query)
        assert len(documents) == count
        assert len({doc.metadata["measurement_id"] for doc in documents}) == count


def test_legacy_graph_keeps_alias_resolution_without_inventing_source_row_fields(tmp_path):
    builder = KnowledgeGraphBuilder()
    builder.add_measurement(MeasurementRecord.model_validate(_record()))
    builder.add_measurement(MeasurementRecord.model_validate(_record(paper_id="P0600", formula="Na0.44MnO2")))
    directory = tmp_path / "legacy"
    write_graph_files(builder.graph, directory)
    aliases = tmp_path / "aliases.csv"
    aliases.write_text("alias,formula\nNMO,Na0.44MnO2\n")
    documents, _, _ = graph_v2_retrieve("NMO diffusion", graph_dir=directory, aliases_path=aliases)
    assert len(documents) == 1 and documents[0].metadata["paper_id"] == "P0600"
    assert documents[0].metadata["graph_schema"] == "kg-v2.0"
    assert "source_line_number" not in documents[0].metadata


def test_citations_keep_row_fields_but_still_deduplicate_source_locations(source_graph):
    documents, _, _ = _query(source_graph, "P0594 Na0.67MnO2 diffusion")
    citations = build_graph_citations(documents)
    assert len(citations) == 3
    for doc, raw in zip(documents, citations, strict=True):
        citation = Citation.model_validate(raw).model_dump()
        for key in (
            "material_mention", "sample_key", "measurement_identity", "graph_schema", "graph_version",
            "source_input_sha256", "source_line_number", "source_record_sha256", "claim_support",
        ):
            assert citation.get(key) == doc.metadata[key], key
    assert len(append_graph_citations([], documents)) == 1
    assert len({doc.metadata["measurement_id"] for doc in documents}) == 3


def test_source_rows_survive_query_context_prompt_and_final_answer(source_graph, monkeypatch, tmp_path):
    directory, _ = source_graph
    runtime = replace(
        RetrievalRuntimeSettings.from_app_settings(AppSettings(_env_file=None, project_root=tmp_path)),
        graph_v2_dir=directory, graph_retrieval_top_k=10,
    )
    graph_context = retrieve_graph_context("P0594 NMO/1CeO2 diffusion", runtime)
    assert graph_context is not None
    assert len(graph_context.evidence_documents) == 1
    retrieval = RetrievalService(SimpleNamespace(
        retrieval_mode="hybrid", image_top_k=3, image_score_weight=0.35, reranker_enabled=False,
    ))
    monkeypatch.setattr(retrieval, "_search", lambda **kwargs: {
        "text": [], "table": [], "figure": [], "image": [], "equation": [],
    })
    monkeypatch.setattr("backend.infrastructure.research.retrieval.retrieve_graph_context", lambda *args: graph_context)
    plan = SimpleNamespace(task_type=TaskType.FACT_QA, retrieval_focus=["text"], sub_tasks=[], entities=[], expected_output_format="answer")
    context = retrieval.retrieve(query="P0594 NMO/1CeO2 diffusion", plan=plan)
    service = AnswerService(None, enable_llm=False)
    draft = service.answer(query="P0594 NMO/1CeO2 diffusion", plan=plan, retrieved=context, messages=[])
    assert "材料: NMO/1CeO2" in draft.text
    assert "claim_support=not_assessed" in draft.text
    assert "source_line_number=2" in draft.text
    final = make_finalize_node()({
        "plan_draft": plan, "retrieved_context": context, "answer_draft": draft,
    })["final_answer"].model_dump(mode="json")
    meta = final["graph_rag"]["evidence_documents"][0]["metadata"]
    assert final["citations"][0]["source_record_sha256"] == meta["source_record_sha256"]
    assert final["citations"][0]["material_mention"] == "NMO/1CeO2"
    assert meta["claim_support"] == "not_assessed"


def test_decorated_alias_and_whitespace_sample_keep_exact_source_scope(tmp_path):
    builder = SourceMeasurementGraphBuilder(graph_version="labels")
    for number, mention in enumerate(("NVP", "NVP/C", "NaNMO  treated", "pristine"), 1):
        builder.add_source_measurement(
            _record(material_mention=mention, formula="Na3V2(PO4)3"),
            source_input_sha256="b" * 64, source_line_number=number,
        )
    directory = tmp_path / "labels"
    write_graph_files(builder.graph, directory)
    aliases = tmp_path / "aliases.csv"
    aliases.write_text("alias,formula\nNVP,Na3V2(PO4)3\n")
    for query, expected in (("NVP/C diffusion", {2}), ("NaNMO treated diffusion", {3}),
                            ('"pristine" diffusion', {4}), ("P0594 pristine diffusion", {4}),
                            ("Na3V2(PO4)3 diffusion", {1, 2, 3, 4})):
        documents, _, _ = graph_v2_retrieve(query, graph_dir=directory, aliases_path=aliases, top_k=100)
        assert {doc.metadata["source_line_number"] for doc in documents} == expected
    assert graph_v2_retrieve("P0594 NVP layered oxide diffusion", graph_dir=directory, aliases_path=aliases)[0] == []


def test_each_equal_value_source_row_retains_its_own_quote_and_identity(tmp_path):
    builder = SourceMeasurementGraphBuilder(graph_version="repeated-source-label")
    for number in (1, 2):
        builder.add_source_measurement(
            _record(evidence_quote=f"Observation {number}: NMO has diffusion of 1e-11 cm2/s."),
            source_input_sha256="b" * 64, source_line_number=number,
        )
    directory = tmp_path / "repeated"
    write_graph_files(builder.graph, directory)
    documents, _, _ = graph_v2_retrieve("P0594 NMO diffusion", graph_dir=directory)
    assert len(documents) == len({doc.metadata["measurement_id"] for doc in documents}) == 2
    assert len({doc.metadata["evidence_quote"] for doc in documents}) == 2
    assert {doc.metadata["source_line_number"] for doc in documents} == {1, 2}
    assert len(append_graph_citations([], documents)) == 1


def test_exact_sample_does_not_call_vector_or_add_unbound_figure_context(source_graph, monkeypatch, tmp_path):
    directory, aliases = source_graph

    def unbound(*args, **kwargs):
        pytest.fail("Exact source samples must not use vector recall or sample-unbound figures")

    monkeypatch.setattr("backend.infrastructure.retrieval.figure_evidence.search_figure_evidence", unbound)
    documents, _, _ = graph_v2_retrieve(
        "P0594 NMO/1CeO2 diffusion", graph_dir=directory, aliases_path=aliases,
        vector_embedder_factory=unbound, figure_evidence_path=tmp_path / "unused.jsonl",
    )
    assert len(documents) == 1 and documents[0].metadata["source_line_number"] == 2


def test_missing_source_formula_is_not_filled_from_shared_graph_formula(tmp_path):
    builder = SourceMeasurementGraphBuilder(EntityResolver(AliasTable({"nmo": "Na0.44MnO2"})), graph_version="missing-formula")
    builder.add_source_measurement(_record(formula=None), source_input_sha256="a" * 64, source_line_number=1)
    directory = tmp_path / "missing-formula"
    write_graph_files(builder.graph, directory)
    documents, _, _ = graph_v2_retrieve("P0594 NMO diffusion", graph_dir=directory)
    assert len(documents) == 1
    assert documents[0].metadata["material_formula"] is None
    assert documents[0].metadata["material_composition"] == "Na0.44MnO2"
    assert "化学式:" not in documents[0].page_content
