"""Graph-query tool node for quantitative questions (plan v2, R4).

Runs only when the plan is ``quantitative_query``. Rows returned by the knowledge-graph
tool (Text2Cypher with template fallback) are converted to documents and appended to the
retrieved context, so the existing evidence gate, answerer, citations and verifier treat
them like any other evidence. If the tool returns nothing, the context is left untouched
and the normal evidence policy (external fallback / refusal) applies.
"""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from langchain_core.documents import Document

from backend.domain.citation import Citation
from backend.infrastructure.diagnostics import report_degradation
from backend.infrastructure.retrieval.citations import append_graph_citations
from backend.infrastructure.tools.graph_statistics import statistics_document
from backend.workflows.research.contracts import append_trace
from backend.workflows.research.state import ResearchGraphState

QUANTITATIVE = "quantitative_query"
_CONDITION_KEYS = (
    ("current_density_mA_g", "mA/g"),
    ("c_rate", "C"),
    ("voltage_low_V", "V (low)"),
    ("voltage_high_V", "V (high)"),
    ("cycle_number", "cycles"),
    ("temperature_C", "°C"),
)
_RECORD_FIELDS = (
    "material",
    "formula",
    "family",
    "material_id",
    "measurement_id",
    "publication_id",
    "doi",
    "year",
    "property",
    "value",
    "unit",
    "value_raw",
    "grounding_status",
    "confidence",
    "extraction_run_id",
    "graph_version",
    "ontology",
    "image_sha256",
    "reading_confidence",
    "measurement_eligible",
    "numeric_use_allowed",
    "claim_support",
    "data_origin",
    "training_eligible",
    "measurement_identity",
    "source_input_sha256",
    "source_line_number",
    "source_record_sha256",
    "material_mention",
    "sample_key",
    "material_composition",
)


@dataclass
class GraphQueryResult:
    status: str  # ok | empty | unanswerable | unsupported | failed
    rows: list[dict[str, Any]] = field(default_factory=list)
    cypher: str | None = None
    method: str = ""  # text2cypher | template
    aggregate_attestations: list[dict[str, Any]] = field(default_factory=list)


class GraphQueryPort(Protocol):
    def query(self, question: str) -> GraphQueryResult: ...


def _measurement_quote(row: dict[str, Any]) -> str:
    """Do not attribute a chunk's aggregate quote list to a single measurement."""
    explicit = row.get("evidence_quote")
    if isinstance(explicit, str) and explicit.strip():
        return explicit
    evidence = row.get("evidence")
    if isinstance(evidence, list):
        evidence = evidence[0] if len(evidence) == 1 else None
    return evidence if isinstance(evidence, str) else ""


def row_to_document(row: dict[str, Any], index: int, method: str) -> Document:
    row = dict(row)
    if row.get("measurement_identity") == "source_row_measurement_v1" and isinstance(
        row.get("source_record_json"), str
    ):
        original = json.loads(row["source_record_json"])
        if not isinstance(original, dict):
            raise ValueError("source record must be an object")
        row.update(
            material=original.get("material_mention") or "unknown material",
            material_mention=original.get("material_mention"),
            material_composition=row.get("formula"),
            formula=original.get("formula"),
        )
    material = row.get("material") or row.get("formula") or "unknown material"
    parts = [f"{material}"]
    if row.get("property") and row.get("value") is not None:
        parts.append(f"{row['property']} = {row['value']} {row.get('unit') or ''}".strip())
    elif row.get("value") is not None:
        parts.append(f"value = {row['value']}")
    conditions = [f"{row[key]} {unit}" for key, unit in _CONDITION_KEYS if row.get(key) is not None]
    if conditions:
        parts.append("conditions: " + ", ".join(conditions))
    if row.get("grounding_status") not in (None, "", "pass"):
        parts.append(f"candidate grounding status: {row['grounding_status']}")
    if row.get("data_origin"):
        parts.append(f"structured data origin: {row['data_origin']}")
    if row.get("claim_support"):
        parts.append(f"claim support review: {row['claim_support']}")
    quote = _measurement_quote(row)
    text = "; ".join(parts) + (f". Evidence: {quote[:400]}" if quote else "")
    paper_id = str(row.get("paper_id") or "")
    title = str(
        row.get("paper_title")
        or paper_id
        or row.get("doi")
        or row.get("publication_id")
        or "knowledge graph"
    )
    structured_conditions = {
        key: row[key] for key, _ in _CONDITION_KEYS if row.get(key) is not None
    }
    return Document(
        page_content=text,
        metadata={
            "source_name": title,
            "display_name": title,
            "source_title": title,
            "original_source_name": paper_id or None,
            "paper_id": paper_id,
            "retrieval_channel": "graph_query",
            "modality": row.get("evidence_modality") or row.get("modality") or "text",
            "evidence_modality": row.get("evidence_modality") or row.get("modality") or "text",
            "evidence_id": row.get("evidence_id"),
            "chunk_id": row.get("chunk_id"),
            "evidence_quote": quote,
            **{key: row[key] for key in _RECORD_FIELDS if key in row},
            **structured_conditions,
            "conditions": structured_conditions,
            **{
                key: row.get(key)
                for key in (
                    "page",
                    "section",
                    "table_id",
                    "figure_id",
                    "figure_group_id",
                    "panel_label",
                    "panel_id",
                    "image_path",
                )
            },
            "graph_query_method": method,
            "graph_row_index": index,
        },
    )


def _merge_citations(existing: list[Citation], documents: list[Document]) -> list[Citation]:
    """Keep prior citations and the shared publication/evidence identity contract."""
    return [
        citation if isinstance(citation, Citation) else Citation.model_validate(citation)
        for citation in append_graph_citations(existing, documents)
    ]


def make_graph_query_node(tool: GraphQueryPort | None):
    def graph_query(state: ResearchGraphState) -> dict[str, object]:
        plan = state.get("plan_draft")
        task_type = getattr(
            getattr(plan, "task_type", None), "value", getattr(plan, "task_type", None)
        )
        if tool is None or task_type != QUANTITATIVE:
            return {}
        retrieved = state.get("retrieved_context")
        if retrieved is None:
            raise ValueError("Retrieve must run before graph_query.")
        try:
            result = tool.query(str(state.get("query") or ""))
        except Exception as error:  # noqa: BLE001 - a tool failure must not break the answer path
            report_degradation("graph_query", "tool_failed", error)
            result = GraphQueryResult(status=f"failed:{type(error).__name__}")
        update: dict[str, object] = {
            "traces": append_trace(
                state.get("traces"),
                name="graph_query",
                detail=f"status={result.status}, method={result.method or '-'}, rows={len(result.rows)}",
            )
        }
        if result.rows:
            if any("aggregate_schema" in row for row in result.rows):
                if not result.aggregate_attestations:
                    report_degradation("graph_query", "unattested_aggregate")
                    return update
                documents = [statistics_document(item, index, result.method)
                             for index, item in enumerate(result.aggregate_attestations)]
            else:
                documents = [
                    row_to_document(row, index, result.method)
                    for index, row in enumerate(result.rows[:50])
                ]
            update["retrieved_context"] = dataclasses.replace(
                retrieved,
                documents=[*documents, *retrieved.documents],
                retrieved_by_tool={**retrieved.retrieved_by_tool, "graph_query": documents},
                citations=_merge_citations(retrieved.citations, documents),
            )
        return update

    return graph_query
