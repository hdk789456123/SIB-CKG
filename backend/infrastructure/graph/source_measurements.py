"""Separate source-row measurement graph; never changes the legacy graph identity.

Materials may still share a composition node. Measurements are source observations:
distinct input rows retain their own sample label, conditions, quote and provenance.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from decimal import Decimal
from typing import Any

from backend.infrastructure.graph.entity_resolution import EntityResolver, LiteralEntityResolver
from backend.infrastructure.graph.kg_builder import KnowledgeGraphBuilder
from backend.infrastructure.ingestion.llm_extraction.provenance import sample_key
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    CANONICAL_UNITS,
    CONDITION_FIELDS,
    MeasurementRecord,
)

SOURCE_MEASUREMENT_IDENTITY = "source_row_measurement_v1"
SOURCE_MEASUREMENT_ONTOLOGY = "kg-source-measurements-v2.2"
_SHA = re.compile(r"[0-9a-f]{64}\Z")


def canonical_record(row: dict[str, Any]) -> str:
    return json.dumps(
        row, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


class SourceMeasurementGraphBuilder(KnowledgeGraphBuilder):
    def __init__(
        self,
        resolver: EntityResolver | None = None,
        *,
        graph_version: str,
        entity_resolution_enabled: bool = True,
    ) -> None:
        if not entity_resolution_enabled and resolver is not None:
            raise ValueError("literal source graph cannot accept a resolving resolver")
        resolver = resolver if entity_resolution_enabled else LiteralEntityResolver()
        super().__init__(
            resolver,
            graph_version=graph_version,
            ontology_version=SOURCE_MEASUREMENT_ONTOLOGY,
            include_legacy_dopant_edges=False,
            sample_scoped_measurements=True,
        )
        self.entity_resolution_enabled = entity_resolution_enabled
        self._source_locations: dict[tuple[str, int], tuple[str, str | None]] = {}

    def add_measurement(self, record: MeasurementRecord) -> bool:
        raise ValueError(
            "source measurement graph requires add_source_measurement with explicit source binding"
        )

    def add_material_record(self, record) -> None:
        if not self.entity_resolution_enabled:
            raise ValueError("unlinked graph accepts source measurement rows only")
        super().add_material_record(record)

    def add_source_measurement(
        self,
        row: dict[str, Any],
        *,
        source_input_sha256: str,
        source_line_number: int,
    ) -> str | None:
        if not isinstance(source_input_sha256, str) or not _SHA.fullmatch(source_input_sha256):
            raise ValueError("source input SHA256 must be lowercase hexadecimal")
        if type(source_line_number) is not int or source_line_number < 1:
            raise ValueError("source line number must be a positive integer")
        if not isinstance(row, dict):
            raise ValueError("source record must be an object")
        payload = canonical_record(row)
        row_sha = hashlib.sha256(payload.encode()).hexdigest()
        location = (source_input_sha256, source_line_number)
        if location in self._source_locations:
            prior_sha, identifier = self._source_locations[location]
            if prior_sha != row_sha:
                raise ValueError("source location has conflicting record content")
            return identifier
        for field in ("value", *CONDITION_FIELDS):
            value = row.get(field)
            if value is None and field != "value":
                continue
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"source record {field} must be a finite number")
            if field == "cycle_number" and (value < 0 or int(value) != value):
                raise ValueError("source cycle number must be a nonnegative integer")
        record = MeasurementRecord.model_validate(row)
        for field in ("value", *CONDITION_FIELDS):
            if row.get(field) is not None and Decimal(str(row[field])) != Decimal(
                str(getattr(record, field))
            ):
                raise ValueError(
                    f"source record {field} would lose precision during schema conversion"
                )
        if record.grounding_status != "pass" or record.plausibility:
            self._source_locations[location] = (row_sha, None)
            self.graph.stats["measurements_seen"] += 1
            self.graph.stats["measurements_skipped_ungrounded"] += 1
            return None
        if record.unit != CANONICAL_UNITS[record.property]:
            raise ValueError("accepted source measurement must have its canonical unit")
        if (
            not record.paper_id.strip()
            or not record.material_mention.strip()
            or not record.evidence_quote.strip()
            or not record.chunk_id
        ):
            raise ValueError(
                "accepted source measurement requires paper, sample, quote and source chunk"
            )
        identifier = (
            "source:"
            + hashlib.sha256(
                canonical_record(
                    {
                        "identity_version": SOURCE_MEASUREMENT_IDENTITY,
                        "input_sha256": source_input_sha256,
                        "line_number": source_line_number,
                        "record_sha256": row_sha,
                    }
                ).encode()
            ).hexdigest()
        )
        if self.entity_resolution_enabled:
            _, material = self._material(
                record.paper_id,
                record.material_mention,
                record.formula,
                None,
                record.extraction_run_id,
            )
        else:
            # No aliases, chemistry parser, family inference, paper/material key cache,
            # or repeated-label merge is used. Every accepted row gets a distinct
            # literal node; equal strings/formulae never act as a hidden fallback linker.
            literal_key = "source_measurement:" + hashlib.sha256(identifier.encode()).hexdigest()
            material = self.graph.add_node(
                "Material",
                literal_key,
                label=record.material_mention,
                formula=record.formula,
                canonical=None,
                family="unknown",
                resolution="entity_linking_disabled_source_row",
                source_measurement_id=identifier,
                paper_id=record.paper_id,
                sample_key=sample_key(record.paper_id, record.material_mention),
                material_mention=record.material_mention,
                **self._common(record.extraction_run_id),
            )
            self.graph.add_edge(material, "REPORTED_IN", self.add_publication(record.paper_id))
        conditions = {field: getattr(record, field) for field in CONDITION_FIELDS}
        sample = sample_key(record.paper_id, record.material_mention)
        measurement = self.graph.add_node(
            "Measurement",
            identifier,
            property=record.property,
            value=record.value,
            unit=record.unit,
            value_raw=record.value_raw,
            grounding_status=record.grounding_status,
            confidence=record.grounding_similarity,
            paper_id=record.paper_id,
            sample_key=sample,
            material_mention=record.material_mention,
            **conditions,
            source_input_sha256=source_input_sha256,
            source_line_number=source_line_number,
            source_record_sha256=row_sha,
            source_record_json=payload,
            measurement_identity=SOURCE_MEASUREMENT_IDENTITY,
            claim_support="not_assessed",
            **self._common(record.extraction_run_id),
        )
        evidence = self.graph.add_node(
            "Evidence",
            f"{record.paper_id}:{record.chunk_id}",
            paper_id=record.paper_id,
            chunk_id=record.chunk_id,
            modality=record.modality,
        )
        quotes = self.graph.nodes[evidence].setdefault("quotes", [])
        if record.evidence_quote not in quotes:
            quotes.append(record.evidence_quote)
        self.graph.add_edge(material, "HAS_MEASUREMENT", measurement)
        self.graph.add_edge(
            measurement,
            "SUPPORTED_BY",
            evidence,
            quote=record.evidence_quote,
            source_record_sha256=row_sha,
            quote_sha256=hashlib.sha256(record.evidence_quote.encode()).hexdigest(),
        )
        self.graph.add_edge(evidence, "FROM", self.add_publication(record.paper_id))
        self._measurements_by_sample.setdefault(sample, set()).add(measurement)
        self._measurement_material[measurement] = material
        self._source_locations[location] = (row_sha, measurement)
        self.graph.stats["measurements_seen"] += 1
        self.graph.stats["measurements_added"] += 1
        return measurement
