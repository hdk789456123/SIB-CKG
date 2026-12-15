"""Build the v2 property graph from extraction outputs (plan v2, R3).

Backend-neutral: the builder produces plain node / edge dictionaries that are written to
Neo4j (:mod:`neo4j_store`) or to networkx / GraphML for offline analysis and CI. Both use
exactly the same ontology, so switching backends never changes the thesis numbers.

Only measurements that passed evidence grounding (and the plausibility check) enter the
graph by default; ``include_ungrounded`` exists for the ablation that shows why.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from backend.infrastructure.graph.entity_resolution import EntityResolver, ResolvedMaterial
from backend.infrastructure.graph.ontology import ONTOLOGY_VERSION
from backend.infrastructure.graph.r4b_ontology import ONTOLOGY_VERSION_R4B
from backend.infrastructure.ingestion.llm_extraction.provenance import sample_key as _sample_key
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    CONDITION_FIELDS,
    ControlObservationRecord,
    MaterialObservationRecord,
    MaterialRecord,
    MeasurementRecord,
)

_ELEMENT_SYMBOL = re.compile(r"^[A-Z][a-z]?$")


@dataclass
class GraphData:
    nodes: dict[str, dict[str, Any]] = field(default_factory=dict)  # node key -> props (incl. "_label")
    edges: dict[tuple[str, str, str], dict[str, Any]] = field(default_factory=dict)
    stats: Counter[str] = field(default_factory=Counter)

    def add_node(self, label: str, key: str, /, **props: Any) -> str:
        # Positional-only: node properties may themselves be called "label" / "key".
        node_key = f"{label}:{key}"
        existing = self.nodes.get(node_key)
        if existing is None:
            self.nodes[node_key] = {"_label": label, "_key": key, **props}
        else:  # fill gaps only; first writer wins on conflicts
            for name, value in props.items():
                if existing.get(name) in (None, "", []) and value not in (None, "", []):
                    existing[name] = value
        return node_key

    def add_edge(self, source: str, relation: str, target: str, **props: Any) -> None:
        self.edges.setdefault((source, relation, target), props)

    def count_by_label(self) -> dict[str, int]:
        return dict(sorted(Counter(node["_label"] for node in self.nodes.values()).items()))

    def count_by_relation(self) -> dict[str, int]:
        return dict(sorted(Counter(relation for _, relation, _ in self.edges).items()))


def _hash(*parts: object) -> str:
    return hashlib.sha1("|".join(str(part) for part in parts).encode()).hexdigest()[:16]


def _method_id(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


class KnowledgeGraphBuilder:
    def __init__(
        self,
        resolver: EntityResolver | None = None,
        *,
        graph_version: str = "v2.0",
        ontology_version: str | None = None,
        include_ungrounded: bool = False,
        include_legacy_dopant_edges: bool | None = None,
        sample_scoped_measurements: bool | None = None,
    ) -> None:
        self.resolver = resolver or EntityResolver()
        self.graph_version = graph_version
        self.ontology_version = ontology_version or (ONTOLOGY_VERSION_R4B if graph_version == "v2.1-r4b-provenance" else ONTOLOGY_VERSION)
        r4b = self.ontology_version == ONTOLOGY_VERSION_R4B
        if r4b and (include_legacy_dopant_edges is True or sample_scoped_measurements is False):
            raise ValueError("R4b requires sample-scoped measurements and forbids shared dopant edges")
        self.include_ungrounded = include_ungrounded
        self.include_legacy_dopant_edges = not r4b if include_legacy_dopant_edges is None else include_legacy_dopant_edges
        self.sample_scoped_measurements = r4b if sample_scoped_measurements is None else sample_scoped_measurements
        self.graph = GraphData()
        self._resolved: dict[tuple[str, ...], ResolvedMaterial] = {}
        self._measurements_by_sample: dict[str, set[str]] = {}
        self._measurement_material: dict[str, str] = {}
        self._observation_payloads: dict[tuple[str, str], dict] = {}

    # ── helpers ───────────────────────────────────────────────────────────────

    def _common(self, run_id: str = "") -> dict[str, Any]:
        return {"graph_version": self.graph_version, "ontology": self.ontology_version, "extraction_run_id": run_id}

    def add_publication(self, paper_id: str, *, title: str = "", doi: str | None = None, year: int | None = None) -> str:
        return self.graph.add_node("Publication", paper_id, title=title, doi=doi, year=year, **self._common())

    def _material(
        self, paper_id: str, mention: str, formula: str | None, family_hint: str | None, run_id: str
    ) -> tuple[ResolvedMaterial, str]:
        cache_key = (paper_id, mention.strip().lower() or (formula or ""))
        if self.sample_scoped_measurements:
            cache_key = (paper_id, " ".join(mention.split()), formula or "")
        resolved = self._resolved.get(cache_key)
        if resolved is None:
            resolved = self.resolver.resolve(paper_id=paper_id, mention=mention, formula=formula, family_hint=family_hint)
            self._resolved[cache_key] = resolved
        node = self.graph.add_node(
            "Material",
            resolved.material_id,
            label=resolved.label,
            formula=resolved.formula,
            canonical=resolved.canonical,
            family=resolved.family,
            resolution=resolved.resolution,
            **self._common(run_id),
        )
        mentions = self.graph.nodes[node].setdefault("mentions", [])
        if mention and mention not in mentions:
            mentions.append(mention)
        publication = self.add_publication(paper_id)
        self.graph.add_edge(node, "REPORTED_IN", publication)
        self.graph.add_edge(node, "BELONGS_TO", self.graph.add_node("Family", resolved.family))
        for symbol, amount in (resolved.composition or {}).items():
            element = self.graph.add_node("Element", symbol)
            self.graph.add_edge(node, "CONTAINS", element, amount=round(amount, 4))
        return resolved, node

    # ── public API ────────────────────────────────────────────────────────────

    def add_material_record(self, record: MaterialRecord) -> None:
        _, node = self._material(record.paper_id, record.mention, record.formula, record.family, "")
        props = self.graph.nodes[node]
        if record.structure_type and not props.get("structure_type"):
            props["structure_type"] = record.structure_type
        if record.structure_type and "tunnel" in record.structure_type.lower() and props.get("family") == "layered_oxide":
            # Stated structure beats the composition rule (NaxMnO2 can be tunnel or layered).
            old_family = self.graph.add_node("Family", "layered_oxide")
            self.graph.edges.pop((node, "BELONGS_TO", old_family), None)
            props["family"] = "other_oxide"
            self.graph.add_edge(node, "BELONGS_TO", self.graph.add_node("Family", "other_oxide"))
        if self.include_legacy_dopant_edges:
            for dopant in filter(None, (part.strip() for part in record.dopants.split(";"))):
                if _ELEMENT_SYMBOL.match(dopant):
                    self.graph.add_edge(node, "DOPED_WITH", self.graph.add_node("Element", dopant))
        if record.synthesis_method:
            method_id = _method_id(record.synthesis_method)
            if not method_id and self.ontology_version == ONTOLOGY_VERSION_R4B:
                method_id = "name-" + hashlib.sha256(record.synthesis_method.encode()).hexdigest()[:16]
            method = self.graph.add_node(
                "Method", method_id, name=record.synthesis_method, kind="synthesis"
            )
            self.graph.add_edge(node, "SYNTHESIZED_BY", method)

    def add_measurement(self, record: MeasurementRecord) -> bool:
        stats = self.graph.stats
        stats["measurements_seen"] += 1
        accepted_grounding = {"pass"} if self.ontology_version == ONTOLOGY_VERSION_R4B else {"pass", ""}
        if not self.include_ungrounded and (record.grounding_status not in accepted_grounding or record.plausibility):
            stats["measurements_skipped_ungrounded"] += 1
            return False
        resolved, material = self._material(
            record.paper_id, record.material_mention, record.formula, None, record.extraction_run_id
        )
        conditions = {name: getattr(record, name) for name in CONDITION_FIELDS}
        sample_key = _sample_key(record.paper_id, record.material_mention)
        measurement_parts = [record.paper_id, resolved.material_id]
        if self.sample_scoped_measurements:
            measurement_parts.extend([sample_key, record.unit])
        measurement_id = _hash(*measurement_parts, record.property, record.value, *conditions.values())
        measurement = self.graph.add_node(
            "Measurement",
            measurement_id,
            property=record.property,
            value=record.value,
            unit=record.unit,
            value_raw=record.value_raw,
            grounding_status=record.grounding_status,
            confidence=record.grounding_similarity,
            paper_id=record.paper_id,
            **({"sample_key": sample_key, "material_mention": record.material_mention} if self.sample_scoped_measurements else {}),
            **conditions,
            **self._common(record.extraction_run_id),
        )
        if sample_key:
            self._measurements_by_sample.setdefault(sample_key, set()).add(measurement)
        self._measurement_material[measurement] = material
        self.graph.add_edge(material, "HAS_MEASUREMENT", measurement)
        evidence_id = record.chunk_id or _hash(record.paper_id, record.evidence_quote)
        evidence = self.graph.add_node(
            "Evidence",
            f"{record.paper_id}:{evidence_id}",
            modality=record.modality,
            chunk_id=record.chunk_id,
            paper_id=record.paper_id,
        )
        quotes = self.graph.nodes[evidence].setdefault("quotes", [])
        if record.evidence_quote and record.evidence_quote not in quotes:
            quotes.append(record.evidence_quote)
        self.graph.add_edge(measurement, "SUPPORTED_BY", evidence, quote=record.evidence_quote)
        self.graph.add_edge(evidence, "FROM", self.add_publication(record.paper_id))
        stats["measurements_added"] += 1
        return True

    def _observation_evidence(self, paper_id: str, chunk_id: str, modality: str | None, quote: str) -> str:
        evidence = self.graph.add_node(
            "Evidence",
            f"{paper_id}:{chunk_id}",
            modality=modality or "text",
            chunk_id=chunk_id,
            paper_id=paper_id,
        )
        quotes = self.graph.nodes[evidence].setdefault("quotes", [])
        if quote and quote not in quotes:
            quotes.append(quote)
        self.graph.add_edge(evidence, "FROM", self.add_publication(paper_id))
        return evidence

    def _check_observation(self, record: MaterialObservationRecord | ControlObservationRecord) -> None:
        if self.ontology_version != ONTOLOGY_VERSION_R4B or not self.sample_scoped_measurements:
            raise ValueError("observation nodes require the separate R4b ontology")
        if record.sample_key != _sample_key(record.paper_id, record.mention):
            raise ValueError("observation sample_key does not match paper and sample label")
        if not record.observation_id.strip() or not record.paper_id.strip():
            raise ValueError("observation and paper IDs must be nonempty")
        if record.source_match_status == "unique_exact" and not (
            record.source_chunk_id and record.evidence_quote.strip()
            and record.candidate_chunk_ids == [record.source_chunk_id]
            and record.source_chunk_id in record.input_chunk_ids
            and record.source_modality
        ):
            raise ValueError("unique quote locator must identify exactly one of the input chunks")
        payload = record.model_dump(exclude={"extraction_run_id"})
        identity = (type(record).__name__, record.observation_id)
        previous = self._observation_payloads.get(identity)
        if previous is not None and previous != payload:
            raise ValueError("observation_id collision with conflicting payload")
        self._observation_payloads[identity] = payload

    def add_material_observation(self, record: MaterialObservationRecord) -> None:
        self._check_observation(record)
        resolved, material = self._material(
            record.paper_id, record.mention, record.formula, record.family, record.extraction_run_id
        )
        observation = self.graph.add_node(
            "MaterialObservation",
            record.observation_id,
            paper_id=record.paper_id,
            sample_key=record.sample_key,
            mention=record.mention,
            formula=record.formula,
            family=record.family,
            structure_type=record.structure_type,
            proposed_dopants=list(record.proposed_dopants),
            evidence_quote=record.evidence_quote,
            source_match_status=record.source_match_status,
            source_chunk_id=record.source_chunk_id,
            source_modality=record.source_modality,
            candidate_chunk_ids=list(record.candidate_chunk_ids),
            input_chunk_ids=list(record.input_chunk_ids),
            claim_status=record.claim_status,
            dopant_support_status=record.dopant_support_status,
            source=record.source,
            material_id=resolved.material_id,
            **self._common(record.extraction_run_id),
        )
        self.graph.add_edge(observation, "ABOUT_MATERIAL", material)
        self.graph.add_edge(observation, "OBSERVED_IN", self.add_publication(record.paper_id))
        for dopant in record.proposed_dopants:
            if _ELEMENT_SYMBOL.match(dopant):
                self.graph.add_edge(observation, "PROPOSED_DOPANT", self.graph.add_node("Element", dopant))
        if record.source_match_status == "unique_exact" and record.source_chunk_id:
            evidence = self._observation_evidence(
                record.paper_id, record.source_chunk_id, record.source_modality, record.evidence_quote
            )
            self.graph.add_edge(observation, "LOCATED_IN", evidence, locator_only=True)
        for measurement in sorted(self._measurements_by_sample.get(record.sample_key, set())):
            if self._measurement_material.get(measurement) == material:
                self.graph.add_edge(observation, "ASSOCIATED_WITH_MEASUREMENT", measurement, sample_key_match=True)
            else:
                self.graph.stats["observation_measurement_formula_conflicts"] += 1
        self.graph.stats["material_observations_added"] += 1

    def add_control_observation(self, record: ControlObservationRecord) -> None:
        self._check_observation(record)
        resolved, material = self._material(
            record.paper_id, record.mention, record.formula, None, record.extraction_run_id
        )
        observation = self.graph.add_node(
            "ControlObservation",
            record.observation_id,
            paper_id=record.paper_id,
            sample_key=record.sample_key,
            mention=record.mention,
            formula=record.formula,
            control_type=record.control_type,
            evidence_quote=record.evidence_quote,
            source_match_status=record.source_match_status,
            source_chunk_id=record.source_chunk_id,
            source_modality=record.source_modality,
            candidate_chunk_ids=list(record.candidate_chunk_ids),
            input_chunk_ids=list(record.input_chunk_ids),
            claim_status=record.claim_status,
            control_support_status=record.control_support_status,
            source=record.source,
            material_id=resolved.material_id,
            **self._common(record.extraction_run_id),
        )
        self.graph.add_edge(observation, "CONTROL_ABOUT_MATERIAL", material)
        self.graph.add_edge(observation, "CONTROL_OBSERVED_IN", self.add_publication(record.paper_id))
        if record.source_match_status == "unique_exact" and record.source_chunk_id:
            evidence = self._observation_evidence(
                record.paper_id, record.source_chunk_id, record.source_modality, record.evidence_quote
            )
            self.graph.add_edge(observation, "CONTROL_LOCATED_IN", evidence, locator_only=True)
        for measurement in sorted(self._measurements_by_sample.get(record.sample_key, set())):
            if self._measurement_material.get(measurement) == material:
                self.graph.add_edge(
                    observation, "CONTROL_ASSOCIATED_WITH_MEASUREMENT", measurement, sample_key_match=True
                )
            else:
                self.graph.stats["observation_measurement_formula_conflicts"] += 1
        self.graph.stats["control_observations_added"] += 1

    def resolution_summary(self) -> dict[str, Any]:
        materials = [node for node in self.graph.nodes.values() if node["_label"] == "Material"]
        mentions = sum(len(node.get("mentions", [])) for node in materials)
        resolved = [node for node in materials if node.get("resolution") != "paper_scoped"]
        papers_by_material: dict[str, set[str]] = {}
        for source, relation, target in self.graph.edges:
            if relation == "REPORTED_IN":
                papers_by_material.setdefault(source, set()).add(target)
        multi_paper = sum(1 for papers in papers_by_material.values() if len(papers) > 1)
        return {
            "material_nodes": len(materials),
            "material_mentions": mentions,
            "resolved_by_composition_or_alias": len(resolved),
            "paper_scoped": len(materials) - len(resolved),
            "materials_in_multiple_papers": multi_paper,
            "resolver": dict(self.resolver.stats),
            "families": dict(Counter(node.get("family") for node in materials)),
        }
