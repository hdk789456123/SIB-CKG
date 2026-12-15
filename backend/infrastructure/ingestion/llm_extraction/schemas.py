"""Data contracts shared by the gold standard, the regex baseline and the LLM extractor.

Measurements are modelled as n-ary facts: the meaning of "150 mAh/g" depends on the
current density / C-rate, voltage window, cycle number and temperature it was measured
at, so those conditions live on the measurement itself (plan v2, ADR-4).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PropertyName = Literal[
    "specific_capacity",
    "capacity_retention",
    "average_voltage",
    "initial_coulombic_efficiency",
    "energy_density",
    "diffusion_coefficient",
]

CANONICAL_UNITS: dict[str, str] = {
    "specific_capacity": "mAh/g",
    "capacity_retention": "%",
    "average_voltage": "V",
    "initial_coulombic_efficiency": "%",
    "energy_density": "Wh/kg",
    "diffusion_coefficient": "cm2/s",
}

FamilyName = Literal["layered_oxide", "polyanion", "pba", "other", "unknown"]
Modality = Literal["text", "table", "caption", "figure"]

CONDITION_FIELDS: tuple[str, ...] = (
    "current_density_mA_g",
    "c_rate",
    "voltage_low_V",
    "voltage_high_V",
    "cycle_number",
    "temperature_C",
)


class Conditions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_density_mA_g: float | None = None
    c_rate: float | None = None
    voltage_low_V: float | None = None
    voltage_high_V: float | None = None
    cycle_number: int | None = None
    temperature_C: float | None = None
    raw: str | None = None


class MeasurementItem(BaseModel):
    """One measured value as returned by the extractor for a single chunk."""

    model_config = ConfigDict(extra="forbid")

    material_mention: str = ""
    property: PropertyName
    value: float
    unit: str
    value_raw: str = ""
    conditions: Conditions = Field(default_factory=Conditions)
    evidence_quote: str = ""
    modality: Modality = "text"


class MaterialItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mention: str
    formula: str | None = None
    family_hint: FamilyName = "unknown"
    structure_type: str | None = None
    dopants: list[str] = Field(default_factory=list)
    synthesis_method: str | None = None
    evidence_quote: str = ""


class ControlObservationItem(BaseModel):
    """An explicitly reported undoped control, never inferred from a missing dopant list."""

    model_config = ConfigDict(extra="forbid")

    mention: str
    formula: str | None = None
    control_type: Literal["explicit_undoped"]
    evidence_quote: str = ""


class ChunkExtraction(BaseModel):
    """Structured output contract for one LLM call over one routed chunk."""

    model_config = ConfigDict(extra="forbid")

    materials: list[MaterialItem] = Field(default_factory=list)
    measurements: list[MeasurementItem] = Field(default_factory=list)
    controls: list[ControlObservationItem] = Field(default_factory=list)


class MaterialObservationRecord(BaseModel):
    """Paper-scoped material/dopant candidate with source location kept separate from claim validation."""

    model_config = ConfigDict(extra="forbid")

    observation_id: str
    paper_id: str
    sample_key: str
    mention: str
    formula: str | None = None
    family: FamilyName = "unknown"
    structure_type: str | None = None
    proposed_dopants: list[str] = Field(default_factory=list)
    synthesis_method: str | None = None
    evidence_quote: str = ""
    source_match_status: Literal[
        "unique_exact", "ambiguous_exact", "not_found", "empty_quote", "unavailable_legacy"
    ]
    source_chunk_id: str | None = None
    source_modality: Modality | None = None
    candidate_chunk_ids: list[str] = Field(default_factory=list)
    input_chunk_ids: list[str] = Field(default_factory=list)
    claim_status: Literal["candidate_only", "legacy_unverified"] = "candidate_only"
    dopant_support_status: Literal["not_assessed"] = "not_assessed"
    source: str = ""
    extraction_run_id: str = ""


class ControlObservationRecord(BaseModel):
    """Explicit-control candidate; source location does not certify the control claim."""

    model_config = ConfigDict(extra="forbid")

    observation_id: str
    paper_id: str
    sample_key: str
    mention: str
    formula: str | None = None
    control_type: Literal["explicit_undoped"] = "explicit_undoped"
    evidence_quote: str = ""
    source_match_status: Literal[
        "unique_exact", "ambiguous_exact", "not_found", "empty_quote", "unavailable_legacy"
    ]
    source_chunk_id: str | None = None
    source_modality: Modality | None = None
    candidate_chunk_ids: list[str] = Field(default_factory=list)
    input_chunk_ids: list[str] = Field(default_factory=list)
    claim_status: Literal["candidate_only"] = "candidate_only"
    control_support_status: Literal["not_assessed"] = "not_assessed"
    source: str = ""
    extraction_run_id: str = ""


class MeasurementRecord(BaseModel):
    """Flat, paper-level measurement record used for gold data, predictions and evaluation."""

    model_config = ConfigDict(extra="ignore")

    paper_id: str
    material_mention: str = ""
    formula: str | None = None
    property: PropertyName
    value: float
    unit: str = ""
    value_raw: str = ""
    current_density_mA_g: float | None = None
    c_rate: float | None = None
    voltage_low_V: float | None = None
    voltage_high_V: float | None = None
    cycle_number: int | None = None
    temperature_C: float | None = None
    modality: Modality = "text"
    evidence_quote: str = ""
    source: str = ""  # "gold" | "regex" | "llm:<model>:<prompt_version>"
    # Provenance written by the LLM extractor (empty for gold / regex records).
    grounding_status: str = ""  # "pass" | "partial" | "fail"
    grounding_similarity: float | None = None
    plausibility: str = ""  # "" (ok) | "implausible"
    chunk_id: str = ""
    extraction_run_id: str = ""

    @field_validator(
        "formula",
        "current_density_mA_g",
        "c_rate",
        "voltage_low_V",
        "voltage_high_V",
        "cycle_number",
        "temperature_C",
        mode="before",
    )
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("cycle_number", mode="before")
    @classmethod
    def _cycle_to_int(cls, value: object) -> object:
        # Independent of validator ordering: handles blanks itself.
        if isinstance(value, str):
            return int(float(value)) if value.strip() else None
        if isinstance(value, float):
            return int(value)
        return value


class MaterialRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    paper_id: str
    mention: str
    formula: str | None = None
    family: FamilyName = "unknown"
    structure_type: str | None = None
    dopants: str = ""  # ";"-separated element symbols in CSV form
    synthesis_method: str | None = None
    evidence_quote: str = ""
    source: str = ""

    @field_validator("formula", "structure_type", "synthesis_method", mode="before")
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value
