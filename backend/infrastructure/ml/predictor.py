"""Prediction with an interval, used by the recommendation tool (plan v2, R4b)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from backend.infrastructure.ingestion.llm_extraction.schemas import (
    CANONICAL_UNITS,
    MeasurementRecord,
)
from backend.infrastructure.ml.features import featurize


@dataclass(frozen=True)
class Prediction:
    value: float
    low: float
    high: float

    @property
    def width(self) -> float:
        return self.high - self.low


class PropertyPredictor:
    def __init__(self, bundle: dict[str, Any], property_name: str) -> None:
        self._bundle = bundle
        self.property = property_name

    def predict(
        self, record: MeasurementRecord, *, structure_type: str | None = None, dopants: tuple[str, ...] = ()
    ) -> Prediction | None:
        # A feature bundle does not transform the target or its unit. Refuse mismatched
        # records so callers cannot accidentally use, for example, a capacity model on
        # a retention record or feed it a noncanonical target unit.
        expected_unit = CANONICAL_UNITS.get(self.property)
        if record.property != self.property or expected_unit is None or record.unit != expected_unit:
            return None
        columns = self._bundle["columns"]
        elements = [c[3:] for c in columns if c.startswith("el_")]
        features = featurize(record, structure_type=structure_type, dopants=dopants, elements=elements)
        if features is None:
            return None
        row = pd.DataFrame([features]).reindex(columns=columns)
        row = row.fillna(self._bundle["medians"]).fillna(0.0)
        models = self._bundle["models"]
        low, mid, high = (float(models[k].predict(row)[0]) for k in ("p10", "p50", "p90"))
        return Prediction(value=mid, low=min(low, mid), high=max(high, mid))
