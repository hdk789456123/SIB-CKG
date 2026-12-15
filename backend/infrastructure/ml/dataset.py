"""Build a modelling table from grounded measurement records (plan v2, R3b / ADR-13)."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from backend.infrastructure.ingestion.llm_extraction.schemas import (
    MaterialRecord,
    MeasurementRecord,
)
from backend.infrastructure.ml.features import featurize

ELEMENT_UNIVERSE_MIN_COUNT = 5


@dataclass
class ModelTable:
    X: pd.DataFrame
    y: pd.Series
    groups: pd.Series  # paper_id: the unit for GroupKFold
    weights: pd.Series  # per-row confidence from grounding; 1.0 when unknown
    meta: pd.DataFrame
    dropped: dict[str, int]


def confidence_weight(record: MeasurementRecord) -> float:
    """Trust in one extracted value, used as ``sample_weight`` during training.

    Fully grounded values weigh 1.0; a ``partial`` record (the quote exists but does not
    contain the number) is capped at 0.5 so it cannot dominate the fit, and the grounding
    similarity is used directly when present.
    """
    similarity = record.grounding_similarity
    if record.grounding_status == "partial":
        base = similarity if similarity is not None else 0.5
        return max(0.0, min(float(base), 0.5))
    if similarity is not None:
        return max(0.0, min(1.0, float(similarity)))
    return 1.0


def build_table(
    records: list[MeasurementRecord],
    materials: list[MaterialRecord],
    *,
    property_name: str,
    require_grounded: bool = True,
    max_cycle_for_retention: int | None = None,
) -> ModelTable:
    info: dict[tuple[str, str], MaterialRecord] = {(m.paper_id, m.mention.strip().lower()): m for m in materials}
    dropped = {"wrong_property": 0, "ungrounded": 0, "implausible": 0, "no_formula": 0}
    rows: list[dict[str, float]] = []
    meta: list[dict[str, object]] = []
    targets: list[float] = []
    groups: list[str] = []
    weights: list[float] = []
    for source_record_position, record in enumerate(records):
        if record.property != property_name:
            dropped["wrong_property"] += 1
            continue
        if require_grounded and record.grounding_status not in {"pass", ""}:
            dropped["ungrounded"] += 1
            continue
        if record.plausibility:
            dropped["implausible"] += 1
            continue
        material = info.get((record.paper_id, record.material_mention.strip().lower()))
        features = featurize(
            record,
            structure_type=material.structure_type if material else None,
            dopants=[d for d in (material.dopants.split(";") if material else []) if d],
        )
        if features is None:
            dropped["no_formula"] += 1
            continue
        rows.append(features)
        targets.append(record.value)
        groups.append(record.paper_id)
        weights.append(confidence_weight(record))
        meta.append({"paper_id": record.paper_id, "material": record.material_mention, "formula": record.formula,
                     "source_record_position": source_record_position, "chunk_id": record.chunk_id,
                     "extraction_run_id": record.extraction_run_id})
    frame = pd.DataFrame(rows).fillna({c: 0.0 for c in pd.DataFrame(rows).columns if c.startswith(("el_", "family_", "struct_"))})
    return ModelTable(
        frame,
        pd.Series(targets, name=property_name),
        pd.Series(groups, name="paper_id"),
        pd.Series(weights, name="weight"),
        pd.DataFrame(meta),
        dropped,
    )
