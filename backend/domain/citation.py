from __future__ import annotations

from pydantic import BaseModel


class Citation(BaseModel):
    source_name: str | None = None
    display_name: str | None = None
    source_title: str | None = None
    original_source_name: str | None = None
    page: int | str | None = None
    section: str | None = None
    modality: str | None = None
    table_id: str | None = None
    figure_id: str | None = None
    figure_group_id: str | None = None
    panel_label: str | None = None
    panel_id: str | None = None
    image_path: str | None = None
    paper_id: str | None = None
    doi: str | None = None
    publication_id: str | None = None
    measurement_id: str | None = None
    material_mention: str | None = None
    sample_key: str | None = None
    measurement_identity: str | None = None
    graph_schema: str | None = None
    graph_version: str | None = None
    source_input_sha256: str | None = None
    source_line_number: int | None = None
    source_record_sha256: str | None = None
    claim_support: str | None = None
    data_origin: str | None = None
    training_eligible: bool | None = None
    grounding_status: str | None = None
    aggregate_id: str | None = None
    aggregate_schema: str | None = None
    aggregate_snapshot_sha256: str | None = None
    aggregate_members_sha256: str | None = None
    aggregate_n: int | None = None
    aggregate_paper_count: int | None = None
    aggregate_binding_level: str | None = None
    aggregate_complete_source_snapshot_bound: bool | None = None
    chunk_id: str | None = None
    evidence_id: str | None = None
    evidence_quote: str | None = None
    image_sha256: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    reading_confidence: str | None = None
    model_reading_confidence: str | None = None
    visual_validation_status: str | None = None
    image_integrity_status: str | None = None
    visual_sample_id: str | None = None
    model_predicted_type: str | None = None
    measurement_eligible: bool | None = None
    numeric_use_allowed: bool | None = None
