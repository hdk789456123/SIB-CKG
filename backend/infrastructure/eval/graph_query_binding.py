"""Bind controlled Neo4j result rows back to the exact graph snapshot under evaluation."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path

from backend.infrastructure.tools.graph_statistics import attest_statistics, digest


class GraphQueryBindingError(RuntimeError):
    """A graph query result cannot be tied to a row in the bound graph."""


def _rows(path: Path):
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            raise GraphQueryBindingError("blank_row_in_bound_graph")
        yield json.loads(line)


class BoundGraphRowAttestor:
    """Check query-returned identities, measurements, status and quote against graph JSONL.

    This verifies that returned values belong to the selected input graph. It does not
    claim that the source quote semantically supports the measurement.
    """

    _FIELDS = (
        "measurement_id",
        "material_id",
        "publication_id",
        "paper_id",
        "evidence_id",
        "chunk_id",
        "material",
        "formula",
        "family",
        "property",
        "value",
        "unit",
        "value_raw",
        "current_density_mA_g",
        "c_rate",
        "voltage_low_V",
        "voltage_high_V",
        "cycle_number",
        "temperature_C",
        "grounding_status",
        "confidence",
        "extraction_run_id",
        "graph_version",
        "ontology",
        "claim_support",
        "data_origin",
        "training_eligible",
        "measurement_identity",
        "source_input_sha256",
        "source_line_number",
        "source_record_sha256",
        "paper_title",
        "doi",
        "year",
        "material_mention",
        "sample_key",
        "source_record_json",
        "evidence_modality",
        "page",
        "section",
        "table_id",
        "figure_id",
        "evidence",
    )

    def __init__(self, nodes_path: Path, edges_path: Path):
        self.nodes_path, self.edges_path = nodes_path, edges_path
        self.snapshot_sha256 = digest(
            {
                "nodes_sha256": hashlib.sha256(nodes_path.read_bytes()).hexdigest(),
                "edges_sha256": hashlib.sha256(edges_path.read_bytes()).hexdigest(),
            }
        )
        nodes, by_key = {}, {}
        for node in _rows(nodes_path):
            identity = node.get("id")
            key = (node.get("_label"), node.get("_key"))
            if not isinstance(identity, str) or identity in nodes or key in by_key:
                raise GraphQueryBindingError("invalid_bound_graph_identity")
            nodes[identity] = node
            by_key[key] = node
        outgoing = defaultdict(list)
        incoming = defaultdict(list)
        for edge in _rows(edges_path):
            if edge.get("source") not in nodes or edge.get("target") not in nodes:
                raise GraphQueryBindingError("invalid_bound_graph_edge")
            outgoing[(edge["source"], edge["relation"])].append(edge)
            incoming[(edge["target"], edge["relation"])].append(edge)
        expected, variants = {}, {}
        for node in nodes.values():
            if node.get("_label") != "Measurement":
                continue
            identity = node["_key"]
            parents = incoming[(node["id"], "HAS_MEASUREMENT")]
            supports = outgoing[(node["id"], "SUPPORTED_BY")]
            if len(parents) != 1 or not supports:
                raise GraphQueryBindingError("measurement_graph_cardinality_invalid")
            material = nodes[parents[0]["source"]]
            # A result is bound to one exact measurement/evidence pair.
            for support in sorted(supports, key=lambda edge: nodes[edge["target"]]["_key"]):
                evidence = nodes[support["target"]]
                publications = outgoing[(evidence["id"], "FROM")]
                if (
                    material.get("_label") != "Material"
                    or evidence.get("_label") != "Evidence"
                    or len(publications) != 1
                ):
                    raise GraphQueryBindingError("measurement_source_chain_invalid")
                publication = nodes[publications[0]["target"]]
                if publication.get("_label") != "Publication":
                    raise GraphQueryBindingError("measurement_publication_invalid")
                quote = support.get("quote")
                if not isinstance(quote, str) or not quote.strip():
                    aggregate = evidence.get("quotes")
                    quote = (
                        aggregate[0] if isinstance(aggregate, list) and len(aggregate) == 1 else None
                    )
                row = {
                    "measurement_id": identity,
                    "material_id": material["_key"],
                    "publication_id": publication["_key"],
                    "paper_id": node.get("paper_id") or publication["_key"],
                    "evidence_id": evidence["_key"],
                    "chunk_id": evidence.get("chunk_id"),
                    "material": material.get("label"),
                    "formula": material.get("formula"),
                    "family": material.get("family"),
                    **{
                        field: node.get(field)
                        for field in (
                            "property",
                            "value",
                            "unit",
                            "value_raw",
                            "current_density_mA_g",
                            "c_rate",
                            "voltage_low_V",
                            "voltage_high_V",
                            "cycle_number",
                            "temperature_C",
                            "grounding_status",
                            "confidence",
                            "extraction_run_id",
                            "graph_version",
                            "ontology",
                            "claim_support",
                            "data_origin",
                            "training_eligible",
                            "measurement_identity",
                            "source_input_sha256",
                            "source_line_number",
                            "source_record_sha256",
                            "material_mention",
                            "sample_key",
                            "source_record_json",
                        )
                    },
                    "paper_title": publication.get("title"),
                    "doi": publication.get("doi"),
                    "year": publication.get("year"),
                    "evidence_modality": evidence.get("modality"),
                    "page": evidence.get("page"),
                    "section": evidence.get("section"),
                    "table_id": evidence.get("table_id"),
                    "figure_id": evidence.get("figure_id"),
                    "evidence": quote,
                }
                pair = (identity, row["evidence_id"])
                if pair in variants:
                    raise GraphQueryBindingError("duplicate_bound_measurement_evidence_pair")
                variants[pair] = row
                expected.setdefault(identity, row)
        if not expected:
            raise GraphQueryBindingError("bound_graph_has_no_measurements")
        self.expected = expected
        self.variants = variants

    def verify(self, rows):
        if not isinstance(rows, list):
            raise GraphQueryBindingError("query_rows_not_a_list")
        if any(isinstance(row, dict) and "aggregate_schema" in row for row in rows):
            try:
                aggregates = attest_statistics(
                    rows,
                    self.expected,
                    self.verify_aggregate_measurements,
                    self.snapshot_sha256,
                )
            except ValueError as error:
                raise GraphQueryBindingError(str(error)) from error
            return {
                "rows": len(rows),
                "unique_measurements": sum(item["n"] for item in aggregates),
                "all_returned_rows_bound": True,
                "all_aggregate_members_complete": True,
                "source_semantics_certified": False,
                "aggregates": aggregates,
            }
        for row in rows:
            if not isinstance(row, dict):
                raise GraphQueryBindingError("query_row_not_an_object")
            identity = row.get("measurement_id")
            if not isinstance(identity, str) or identity not in self.expected:
                raise GraphQueryBindingError("query_measurement_not_in_bound_graph")
            expected = self.variants.get((identity, row.get("evidence_id")))
            if expected is None:
                raise GraphQueryBindingError("query_evidence_not_in_bound_measurement")
            missing = [field for field in self._FIELDS if field not in row]
            if missing:
                raise GraphQueryBindingError("query_row_missing_bound_fields")
            if set(row) - set(self._FIELDS):
                raise GraphQueryBindingError("query_row_unexpected_fields")
            mismatches = [
                field
                for field in self._FIELDS
                if row[field] != expected[field]
                or (isinstance(row[field], bool) != isinstance(expected[field], bool))
            ]
            if mismatches:
                raise GraphQueryBindingError("query_row_differs_from_bound_graph")
        return {
            "rows": len(rows),
            "unique_measurements": len({r.get("measurement_id") for r in rows}),
            "all_returned_rows_bound": True,
            "source_semantics_certified": False,
        }

    def verify_aggregate_measurements(self, rows):
        fields = set(self._FIELDS) - {"source_record_json"}
        if not isinstance(rows, list):
            raise GraphQueryBindingError("aggregate_members_not_a_list")
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) != fields:
                raise GraphQueryBindingError("aggregate_member_fields_invalid")
            identity = row.get("measurement_id")
            if not isinstance(identity, str) or identity not in self.expected or identity in seen:
                raise GraphQueryBindingError("aggregate_member_identity_invalid")
            seen.add(identity)
            # Aggregates use the stable first evidence witness, once per measurement.
            expected = self.expected[identity]
            if any(
                row[field] != expected[field]
                or (isinstance(row[field], bool) != isinstance(expected[field], bool))
                for field in fields
            ):
                raise GraphQueryBindingError("aggregate_member_differs_from_bound_graph")
        return {"rows": len(rows), "all_returned_rows_bound": True}


class BoundGraphQueryTool:
    def __init__(self, delegate, attestor: BoundGraphRowAttestor):
        self._delegate, self._attestor = delegate, attestor
        # The native workflow requires a real Text2Cypher instance for S4.
        self._text2cypher = delegate._text2cypher
        self.calls = []

    def query(self, question: str):
        trace = {
            "question_sha256": hashlib.sha256(question.encode()).hexdigest(),
            "status": "running",
        }
        self.calls.append(trace)
        try:
            result = self._delegate.query(question)
            attestation = self._attestor.verify(result.rows)
            result.aggregate_attestations = attestation.get("aggregates", [])
            trace.update(
                status="verified" if result.rows else result.status,
                query_status=result.status, graph_hit=bool(result.rows),
                method=result.method, measurement_ids=[row.get('measurement_id') for row in result.rows],
                **attestation,
            )
            return result
        except Exception as error:
            trace.update(status="failed", error_type=type(error).__name__)
            raise
