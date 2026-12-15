"""Resource gates for controlled workflow experiments, without generation calls."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from langchain_core.documents import Document
from pydantic import field_validator, model_validator

from backend.infrastructure.diagnostics import capture_degradations
from backend.infrastructure.eval.workflow_protocol import (
    BoundFile,
    CompiledRecipe,
    WorkflowProtocol,
    _safe_settings,
    canonical_sha,
    compile_recipe,
)
from backend.infrastructure.graph.kg_store import Neo4jGraphStore, _neo4j_value
from backend.infrastructure.graph.ontology import NODE_LABELS
from backend.infrastructure.ingestion.retrieval_corpus import file_sha


class ResourceNotReady(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class ControlledProtocol(WorkflowProtocol):
    schema_version: Literal["controlled_workflow_protocol_v1"]
    encoding_contract: BoundFile
    bound_index_dir: Path
    reranker_files_sha256: dict[str, str]
    graph_entity_files_sha256: dict[str, str]
    figure_index_manifest: BoundFile | None = None
    regex_data_manifest: BoundFile | None = None

    @field_validator("bound_index_dir")
    @classmethod
    def absolute_index(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("bound index directory must be absolute")
        return value

    @field_validator("reranker_files_sha256", "graph_entity_files_sha256")
    @classmethod
    def valid_model_binding(cls, value: dict[str, str]) -> dict[str, str]:
        if not value:
            raise ValueError("complete model file bindings are required")
        for name, digest in value.items():
            path = PurePosixPath(name)
            if (
                path.is_absolute()
                or ".." in path.parts
                or not re.fullmatch(r"[0-9a-f]{64}", digest)
            ):
                raise ValueError("invalid model file binding")
        return value

    @model_validator(mode="after")
    def controlled_paths(self):
        if self.encoding_contract.path.name != "contract.json":
            raise ValueError("encoding contract must bind contract.json")
        if self.chroma_dir != self.bound_index_dir / "chroma":
            raise ValueError("dense store must be the selected bound index Chroma directory")
        if self.figure_index_dir is not None:
            if (
                self.figure_index_manifest is None
                or self.figure_index_manifest.path != self.figure_index_dir / "manifest.json"
            ):
                raise ValueError("configured figure index requires an explicit manifest binding")
        elif self.figure_index_manifest is not None:
            raise ValueError("figure manifest without a configured index")
        return self


def compile_controlled(
    protocol: ControlledProtocol, name: str, credentials: dict[str, str]
) -> CompiledRecipe:
    if (name == "regex_data") != (protocol.regex_data_manifest is not None):
        raise ResourceNotReady("regex_data_recipe_manifest_mismatch")
    recipe = compile_recipe(protocol, name, credentials)
    settings = recipe.settings.model_copy(
        update={
            "bound_hybrid_index_dir": protocol.bound_index_dir,
            "chat_sdk_max_retries": 0,
        }
    )
    public = {
        **recipe.public,
        "settings": _safe_settings(settings),
        "stage": "controlled_configuration_not_ready",
    }
    public.pop("recipe_sha256", None)
    public["recipe_sha256"] = canonical_sha(public)
    return replace(recipe, settings=settings, public=public)


def check_binding(binding: BoundFile, code: str) -> None:
    if not binding.path.is_file():
        raise ResourceNotReady(code + "_missing")
    if file_sha(binding.path) != binding.sha256:
        raise ResourceNotReady(code + "_changed")


def _rows(path: Path):
    with path.open() as handle:
        for line in handle:
            yield json.loads(line)


def expected_graph(nodes_path: Path, edges_path: Path) -> tuple[dict, Counter]:
    nodes, by_id = {}, {}
    for row in _rows(nodes_path):
        label = row["_label"]
        if label not in NODE_LABELS or not isinstance(row["_key"], str) or row["id"] in by_id:
            raise ResourceNotReady("invalid_graph_identity")
        identity = (label, row["_key"])
        if identity in nodes:
            raise ResourceNotReady("duplicate_graph_identity")
        clean = {
            k: _neo4j_value(v)
            for k, v in row.items()
            if not k.startswith("_") and k != "id" and v is not None
        }
        clean[NODE_LABELS[label]] = row["_key"]
        nodes[identity] = clean
        by_id[row["id"]] = identity
    edges = Counter()
    for row in _rows(edges_path):
        if row["source"] not in by_id or row["target"] not in by_id:
            raise ResourceNotReady("graph_edge_endpoint_missing")
        props = {
            k: _neo4j_value(v)
            for k, v in row.items()
            if k not in {"source", "relation", "target"} and v is not None
        }
        edges[
            (
                by_id[row["source"]],
                row["relation"],
                by_id[row["target"]],
                json.dumps(props, sort_keys=True, ensure_ascii=False),
            )
        ] += 1
    return nodes, edges


def verify_database(reader, nodes_path: Path, edges_path: Path) -> dict:
    """Require a dedicated database equal to the exact bound graph, not merely same counts.

    Query templates are not version-scoped. Additional versions/nodes would contaminate
    a controlled run, so this deliberately compares the entire database with the source.
    """
    expected_nodes, expected_edges = expected_graph(nodes_path, edges_path)
    observed = {}
    for row in reader.read("MATCH (n) RETURN labels(n) AS labels, properties(n) AS props"):
        labels, props = row["labels"], row["props"]
        if len(labels) != 1 or labels[0] not in NODE_LABELS:
            raise ResourceNotReady("database_unknown_node_labels")
        identity = (labels[0], props.get(NODE_LABELS[labels[0]]))
        if (
            identity in observed
            or identity not in expected_nodes
            or props != expected_nodes[identity]
        ):
            raise ResourceNotReady("database_node_content_mismatch")
        observed[identity] = props
    if observed != expected_nodes:
        raise ResourceNotReady("database_node_set_mismatch")

    def key(alias):
        return (
            "CASE "
            + " ".join(
                f"WHEN '{label}' IN labels({alias}) THEN {alias}.{field}"
                for label, field in NODE_LABELS.items()
            )
            + " END"
        )

    cypher = (
        "MATCH (a)-[r]->(b) RETURN labels(a) AS source_labels, " + key("a") + " AS source_key, "
        "type(r) AS relation, labels(b) AS target_labels, "
        + key("b")
        + " AS target_key, properties(r) AS props"
    )
    actual_edges = Counter()
    for row in reader.read(cypher):
        if len(row["source_labels"]) != 1 or len(row["target_labels"]) != 1:
            raise ResourceNotReady("database_edge_label_mismatch")
        actual_edges[
            (
                (row["source_labels"][0], row["source_key"]),
                row["relation"],
                (row["target_labels"][0], row["target_key"]),
                json.dumps(row["props"], sort_keys=True, ensure_ascii=False),
            )
        ] += 1
    if actual_edges != expected_edges:
        raise ResourceNotReady("database_edge_content_mismatch")
    digest = hashlib.sha256()
    for identity, props in sorted(expected_nodes.items()):
        digest.update(json.dumps([identity, props], sort_keys=True, ensure_ascii=False).encode())
    for identity, count in sorted(expected_edges.items()):
        digest.update(json.dumps([identity, count], ensure_ascii=False).encode())
    return {
        "nodes": len(expected_nodes),
        "edges": sum(expected_edges.values()),
        "content_sha256": digest.hexdigest(),
        "dedicated_database_matches_bound_graph": True,
        "scientific_quality_certified": False,
    }


def _check_model(directory: Path, expected: dict[str, str], code: str) -> dict:
    actual = {
        str(p.relative_to(directory)): file_sha(p)
        for p in sorted(directory.rglob("*"))
        if p.is_file()
    }
    if actual != expected:
        raise ResourceNotReady(code + "_files_changed")
    return {"path": str(directory), "files_sha256": actual, "content_sha256": canonical_sha(actual)}


def verify_unlinked_graph(nodes_path: Path, edges_path: Path) -> dict:
    """Reject a full-linker ablation over a graph that still merges material identities."""
    nodes = {}
    for row in _rows(nodes_path):
        if row["id"] in nodes:
            raise ResourceNotReady("entity_ablation_duplicate_node")
        nodes[row["id"]] = row
    materials = {key: row for key, row in nodes.items() if row.get("_label") == "Material"}
    measurements = {key: row for key, row in nodes.items() if row.get("_label") == "Measurement"}
    associations = Counter()
    parent_counts = Counter()
    for edge in _rows(edges_path):
        if edge.get("relation") == "HAS_MEASUREMENT":
            parent, child = edge["source"], edge["target"]
            if parent not in materials or child not in measurements:
                raise ResourceNotReady("entity_ablation_invalid_measurement_link")
            material, measurement = materials[parent], measurements[child]
            raw = json.loads(measurement.get("source_record_json") or "{}")
            if (
                material.get("resolution") != "entity_linking_disabled_source_row"
                or material.get("canonical") is not None
                or material.get("source_measurement_id") != measurement.get("_key")
                or material.get("label") != raw.get("material_mention")
                or material.get("formula") != raw.get("formula")
                or material.get("paper_id") != raw.get("paper_id")
            ):
                raise ResourceNotReady("entity_ablation_material_still_resolved")
            associations[child] += 1
            parent_counts[parent] += 1
    if (
        not measurements
        or set(associations) != set(measurements)
        or set(parent_counts) != set(materials)
        or any(value != 1 for value in (*associations.values(), *parent_counts.values()))
    ):
        raise ResourceNotReady("entity_ablation_graph_still_merges_materials")
    return {
        "material_nodes": len(materials),
        "source_measurements": len(measurements),
        "no_material_identity_merges": True,
    }


@dataclass
class ReadyResources:
    index: Any
    reader: Any
    metadata: dict

    def close(self):
        if self.reader is not None:
            self.reader.close()


def preflight(protocol: ControlledProtocol, recipe: CompiledRecipe) -> ReadyResources:
    """Validate all local models/data and optional read-only Neo4j before generation clients."""
    for name in ("corpus_manifest", "graph_nodes", "graph_edges", "aliases", "encoding_contract"):
        check_binding(getattr(protocol, name), name)
    ablation_graph = (
        verify_unlinked_graph(protocol.graph_nodes.path, protocol.graph_edges.path)
        if recipe.name == "no_entity_linking"
        else None
    )
    regex_data = None
    if recipe.name == "regex_data":
        from backend.infrastructure.eval.regex_ablation import verify_regex_graph

        regex_data = verify_regex_graph(protocol)
    manifest_path = protocol.bound_index_dir / "manifest.json"
    if not manifest_path.is_file():
        raise ResourceNotReady("bound_index_manifest_missing")
    encoding = json.loads(protocol.encoding_contract.path.read_text())
    from backend.infrastructure.retrieval.bound_index_store import runtime_index
    from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings

    runtime = RetrievalRuntimeSettings.from_app_settings(recipe.settings)
    index = runtime_index(runtime)
    if index.manifest["encoding_contract_sha256"] != canonical_sha(encoding):
        raise ResourceNotReady("index_encoding_contract_mismatch")
    if index.manifest["collection_name"] != protocol.collection_name:
        raise ResourceNotReady("index_collection_mismatch")
    if index.contract["corpus_manifest_sha256"] != protocol.corpus_manifest.sha256:
        raise ResourceNotReady("index_corpus_manifest_mismatch")
    model_checks = {}
    reader = None
    try:
        with capture_degradations() as events:
            # Actual local query inference proves the bound encoder can run. No generator calls.
            index.search("sodium ion cathode", top_k=1, channel="dense")
            index.search("sodium ion cathode", top_k=1, channel="sparse")
            if recipe.settings.reranker_enabled:
                model_checks["reranker"] = _check_model(
                    protocol.reranker_model_dir, protocol.reranker_files_sha256, "reranker"
                )
                from backend.infrastructure.retrieval.rerank import rerank_documents

                docs = rerank_documents(
                    "sodium cathode",
                    [Document(page_content="sodium ion cathode")],
                    str(protocol.reranker_model_dir),
                    top_k=1,
                    device="cpu",
                )
                if len(docs) != 1 or not math.isfinite(
                    float(docs[0].metadata.get("reranker_score", float("nan")))
                ):
                    raise ResourceNotReady("reranker_inference_failed")
            if recipe.settings.graph_entity_linking_enabled:
                model_checks["graph_entity"] = _check_model(
                    protocol.graph_entity_model_dir,
                    protocol.graph_entity_files_sha256,
                    "graph_entity",
                )
                from backend.infrastructure.retrieval.graph_entity_linking import (
                    build_local_graph_embedder,
                )

                embed = build_local_graph_embedder(protocol.graph_entity_model_dir)
                vectors = embed(["sodium cathode", "Na3V2(PO4)3"]) if embed else []
                if len(vectors) != 2 or any(
                    not row
                    or any(not math.isfinite(v) for v in row)
                    or abs(sum(v * v for v in row) - 1) > 1e-4
                    for row in vectors
                ):
                    raise ResourceNotReady("graph_entity_inference_failed")
            if protocol.figure_index_manifest is not None:
                check_binding(protocol.figure_index_manifest, "figure_index_manifest")
                from backend.infrastructure.retrieval.figure_index import (
                    search_indexed_figure_documents,
                )

                search_indexed_figure_documents(
                    "XRD diffraction", protocol.figure_index_dir, mode="hybrid", top_k=1
                )
            if events:
                raise ResourceNotReady("local_component_degraded")
        database = None
        if recipe.features.graph_query_enabled:
            f = recipe.features
            if not f.neo4j_uri or not f.neo4j_user or not f.neo4j_password:
                raise ResourceNotReady("neo4j_credentials_missing")
            reader = Neo4jGraphStore(f.neo4j_uri, f.neo4j_user, f.neo4j_password)
            database = verify_database(reader, protocol.graph_nodes.path, protocol.graph_edges.path)
        for name in (
            "corpus_manifest",
            "graph_nodes",
            "graph_edges",
            "aliases",
            "encoding_contract",
        ):
            check_binding(getattr(protocol, name), name)
        return ReadyResources(
            index,
            reader,
            {
                "operational_resources_verified": True,
                "index_manifest_sha256": file_sha(manifest_path),
                "index_chunks": index.manifest["rows"],
                "model_checks": model_checks,
                "database": database,
                "model_api_calls": 0,
                "local_cpu_inference_performed": True,
                "quality_certified": False,
                "entity_ablation_graph": ablation_graph,
                "regex_data_ablation": regex_data,
            },
        )
    except BaseException:
        if reader is not None:
            reader.close()
        raise
