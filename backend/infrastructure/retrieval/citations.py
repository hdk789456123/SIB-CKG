from __future__ import annotations

from langchain_core.documents import Document

from backend.domain.citation import Citation
from backend.infrastructure.tools.graph_statistics import is_statistics_document

_GRAPH_PROVENANCE_FIELDS = (
    "paper_id", "doi", "publication_id", "measurement_id", "chunk_id", "evidence_id",
    "evidence_quote", "image_sha256", "reading_confidence", "measurement_eligible", "numeric_use_allowed",
    "model", "prompt_version", "model_reading_confidence", "visual_validation_status",
    "image_integrity_status", "visual_sample_id", "model_predicted_type",
    "material_mention", "sample_key", "measurement_identity", "graph_schema", "graph_version",
    "source_input_sha256", "source_line_number", "source_record_sha256", "claim_support",
    "data_origin", "training_eligible", "grounding_status",
    "aggregate_id", "aggregate_schema", "aggregate_snapshot_sha256", "aggregate_members_sha256",
    "aggregate_n", "aggregate_paper_count",
    "aggregate_binding_level", "aggregate_complete_source_snapshot_bound",
)
_GENERIC_GRAPH_SOURCES = {"graphrag", "graphrag-community", "knowledge_graph", "knowledge graph", "unknown"}


def _source_value(value: object) -> str:
    return str(value).strip() if value is not None else ""


def traceable_graph_documents(documents: list[Document]) -> list[Document]:
    """Require a publication identity and an evidence anchor before citing a graph row.

    A graph/community label is not a publication. Keeping these documents in the
    supplemental graph context must not manufacture an otherwise absent source.
    """
    traceable: list[Document] = []
    for document in documents:
        metadata = document.metadata
        if metadata.get("modality") == "graph_aggregate":
            if is_statistics_document(document):
                traceable.append(document)
            continue
        if (_source_value(metadata.get("source_name")).casefold() == "graphrag-community"
                or _source_value(metadata.get("modality")).casefold() in {"community_summary", "graph_community"}):
            continue
        identities = [_source_value(metadata.get(key)) for key in ("paper_id", "doi", "publication_id")]
        has_publication = any(identity and identity.casefold() not in _GENERIC_GRAPH_SOURCES for identity in identities)
        has_anchor = any(_source_value(metadata.get(key)) for key in (
            "evidence_id", "chunk_id", "evidence_quote", "page", "table_id", "figure_id",
        ))
        if has_publication and has_anchor and document.page_content.strip():
            traceable.append(document)
    return traceable


def build_graph_citations(documents: list[Document]) -> list[dict[str, object]]:
    """Project traceable graph evidence into the ordinary citation contract."""
    citations: list[dict[str, object]] = []
    for document in traceable_graph_documents(documents):
        metadata = document.metadata
        paper_id = _source_value(metadata.get("paper_id"))
        source = next((value for key in ("source_title", "title", "display_name", "source_name")
                       if (value := _source_value(metadata.get(key)))
                       and value.casefold() not in _GENERIC_GRAPH_SOURCES), "")
        source = source or paper_id or _source_value(metadata.get("doi")) or _source_value(metadata.get("publication_id"))
        modality = metadata.get("evidence_modality") or metadata.get("modality") or "text"
        if modality == "graph_context":
            modality = "text"
        normalized = {
            **metadata, "source_name": source, "source_title": source,
            "display_name": metadata.get("display_name") or source,
            "original_source_name": metadata.get("original_source_name") or paper_id or None,
            "modality": modality,
        }
        citation = build_citations([Document(page_content=document.page_content, metadata=normalized)])[0]
        citation.update({key: metadata[key] for key in _GRAPH_PROVENANCE_FIELDS if metadata.get(key) is not None})
        citations.append(citation)
    return citations


def _citation_payload(citation: Citation | dict[str, object]) -> dict[str, object]:
    return citation.model_dump() if isinstance(citation, Citation) else citation


def _citation_location_key(citation: dict[str, object]) -> tuple[str, ...]:
    return tuple(_source_value(value).casefold() for value in (
        citation.get("page"), citation.get("section"), citation.get("modality"),
        citation.get("table_id"), citation.get("figure_id"), citation.get("figure_group_id"),
        citation.get("panel_label"), citation.get("panel_id"), citation.get("image_path"),
    ))


def _same_citation(left: dict[str, object], right: dict[str, object]) -> bool:
    if left.get("aggregate_id") or right.get("aggregate_id"):
        return bool(left.get("aggregate_id") and left.get("aggregate_id") == right.get("aggregate_id"))
    if _citation_location_key(left) != _citation_location_key(right):
        return False
    # Two graph chunks are distinct locations even if no page number was parsed.
    # A normal citation without these optional ids keeps its existing location semantics.
    for key in ("chunk_id", "evidence_id"):
        if left.get(key) and right.get(key) and left[key] != right[key]:
            return False
    identities = [
        {(key, _source_value(citation[key]).casefold()) for key in ("paper_id", "doi", "publication_id")
         if _source_value(citation.get(key))}
        for citation in (left, right)
    ]
    if identities[0] and identities[1]:
        return bool(identities[0] & identities[1])
    sources = [
        next((_source_value(citation[key]).casefold() for key in (
            "source_title", "display_name", "source_name", "original_source_name",
        ) if _source_value(citation.get(key))), "")
        for citation in (left, right)
    ]
    return bool(sources[0] and sources[0] == sources[1])


def append_graph_citations(
    existing: list[Citation | dict[str, object]], documents: list[Document],
) -> list[Citation | dict[str, object]]:
    """Preserve normal citations verbatim and append graph sources once per location."""
    combined = list(existing)
    for citation in build_graph_citations(documents):
        if not any(_same_citation(_citation_payload(item), citation) for item in combined):
            combined.append(citation)
    return combined


def build_citations(documents: list[Document]) -> list[dict[str, object]]:
    citations: list[dict[str, object]] = []
    seen: set[str] = set()

    for document in documents:
        metadata = document.metadata
        citation = {
            "source_name": metadata.get("source_name"),
            "display_name": metadata.get("display_name"),
            "source_title": metadata.get("source_title"),
            "original_source_name": metadata.get("original_source_name"),
            "page": metadata.get("page"),
            "section": metadata.get("section_label") or metadata.get("section"),
            "modality": metadata.get("modality"),
            "table_id": metadata.get("table_id"),
            "figure_id": metadata.get("figure_id"),
            "figure_group_id": metadata.get("figure_group_id"),
            "panel_label": metadata.get("panel_label"),
            "panel_id": metadata.get("panel_id"),
            "image_path": metadata.get("image_path"),
        }
        # Visual descriptions also enter through the normal retrieval path.
        # Retain restrictions and source identity there, not just for graph citations.
        if citation.get("modality") == "figure" or metadata.get("image_sha256"):
            citation.update({field: metadata[field] for field in _GRAPH_PROVENANCE_FIELDS
                             if metadata.get(field) is not None})

        key = (
            f"{citation['source_name']}|{citation['display_name']}|{citation['source_title']}|"
            f"{citation['original_source_name']}|{citation['page']}|{citation['modality']}|"
            f"{citation['table_id']}|{citation['figure_id']}|{citation['figure_group_id']}|"
            f"{citation['panel_label']}|{citation['panel_id']}|{citation['image_path']}"
        )
        if citation.get("modality") == "figure" or citation.get("image_sha256"):
            key += f"|{citation.get('paper_id')}|{citation.get('chunk_id')}|{citation.get('image_sha256')}"
        if key in seen:
            continue
        seen.add(key)
        citations.append(citation)

    return citations


def build_citations_tool(documents: list[Document]) -> list[dict[str, object]]:
    return build_citations(documents)
