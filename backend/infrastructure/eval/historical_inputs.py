"""Source-bound data adaptation for the unchanged public v0.5 GraphRAG consumer.

This prepares common v2 source records for a controlled old-code comparison, not a
recovery of the old private corpus or a certification of its scientific correctness.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
from collections import Counter, defaultdict
from pathlib import Path

from backend.infrastructure.eval.historical_baseline import verify_baseline
from backend.infrastructure.eval.workflow_protocol import BoundFile
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    CANONICAL_UNITS,
    CONDITION_FIELDS,
)
from backend.infrastructure.ingestion.retrieval_corpus import file_sha
from backend.infrastructure.retrieval.bound_hybrid_index import validate_corpus, write_json

SCHEMA = "historical_v05_inputs_v1"
# Only fields read by the original builder. No proxy property is invented for the others.
LEGACY_PROPERTY_FIELDS = {
    "specific_capacity": "capacity_mAh_g",
    "capacity_retention": "retention_pct",
    "average_voltage": "voltage_V",
    "initial_coulombic_efficiency": "coulombic_efficiency",
}


def _rows(path):
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError("historical input rows must be objects")
            yield row


def _check(binding):
    if file_sha(binding.path) != binding.sha256:
        raise ValueError("historical input source binding changed")


def project_source_graph(nodes_path: Path, edges_path: Path) -> tuple[list[dict], dict]:
    """One original row per source measurement; original fields remain byte-value faithful."""
    nodes = {}
    for row in _rows(nodes_path):
        identity = row["id"]
        if identity in nodes:
            raise ValueError("duplicate source node identity")
        nodes[identity] = row
    materials, evidence, publications = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in _rows(edges_path):
        if row["source"] not in nodes or row["target"] not in nodes:
            raise ValueError("source edge endpoint missing")
        relation = row["relation"]
        if relation == "HAS_MEASUREMENT":
            materials[row["target"]].append(row["source"])
        elif relation == "SUPPORTED_BY":
            evidence[row["source"]].append(row)
        elif relation == "FROM":
            publications[row["source"]].append(row["target"])
    projected = []
    properties, unsupported, condition_counts = Counter(), Counter(), Counter()
    source_locations = set()
    for identity, node in nodes.items():
        if node.get("_label") != "Measurement":
            continue
        if node.get("measurement_identity") != "source_row_measurement_v1":
            raise ValueError("only row-identified measurements can enter the common S2 input")
        raw = json.loads(node["source_record_json"])
        payload = json.dumps(
            raw, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        )
        if hashlib.sha256(payload.encode()).hexdigest() != node["source_record_sha256"]:
            raise ValueError("original source row SHA mismatch")
        location = node["source_input_sha256"], node["source_line_number"]
        if location in source_locations:
            raise ValueError("source measurement location is duplicated")
        source_locations.add(location)
        if len(materials[identity]) != 1 or len(evidence[identity]) != 1:
            raise ValueError("source measurement requires one material and one evidence link")
        material = nodes[materials[identity][0]]
        link = evidence[identity][0]
        anchor = nodes[link["target"]]
        parents = publications[link["target"]]
        if (
            material.get("_label") != "Material"
            or anchor.get("_label") != "Evidence"
            or len(parents) != 1
            or nodes[parents[0]].get("_label") != "Publication"
        ):
            raise ValueError("invalid material/evidence/publication chain")
        paper = raw["paper_id"]
        if (
            paper != node["paper_id"]
            or paper != anchor["paper_id"]
            or paper != nodes[parents[0]]["_key"]
            or raw["chunk_id"] != anchor["chunk_id"]
        ):
            raise ValueError("source publication/chunk identity mismatch")
        quote = raw["evidence_quote"]
        if (
            not isinstance(quote, str)
            or not quote.strip()
            or quote != link.get("quote")
            or link.get("source_record_sha256") != node["source_record_sha256"]
            or link.get("quote_sha256") != hashlib.sha256(quote.encode()).hexdigest()
        ):
            raise ValueError("source measurement quote mismatch")
        if raw.get("grounding_status") != "pass" or raw.get("plausibility"):
            raise ValueError("unexpected source graph inclusion status")
        if any(
            raw.get(name) != node.get(name) for name in ("property", "unit", "grounding_status")
        ):
            raise ValueError("source measurement property/unit/status mismatch")
        prop = raw["property"]
        if prop not in CANONICAL_UNITS or raw["unit"] != CANONICAL_UNITS[prop]:
            raise ValueError("legacy input requires existing canonical units, without conversion")
        for name in ("value", *CONDITION_FIELDS):
            value = raw.get(name)
            if value != node.get(name):
                raise ValueError("source measurement numeric/condition mismatch")
            if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
                raise ValueError("nonfinite or nonnumeric source measurement")
        if (
            not isinstance(raw.get("material_mention"), str)
            or not raw["material_mention"].strip()
            or raw["material_mention"] != node["material_mention"]
        ):
            raise ValueError("source sample identity mismatch")
        if any(
            key in raw
            for key in (
                *LEGACY_PROPERTY_FIELDS.values(),
                "material",
                "source_name",
                "text",
                "cathode_family",
                "_s2_source",
            )
        ):
            raise ValueError("source fields conflict with the explicit legacy adaptation")
        output = {
            **raw,
            "material": raw["material_mention"],
            "source_name": paper,
            "text": quote,
            "cathode_family": material.get("family"),
            "_s2_source": {
                "measurement_id": identity,
                "material_id": material["id"],
                "evidence_id": anchor["id"],
                "source_input_sha256": node["source_input_sha256"],
                "source_line_number": node["source_line_number"],
                "source_record_sha256": node["source_record_sha256"],
                "original_source_record": raw,
                "claim_support": node.get("claim_support"),
                "human_review_completed": False,
            },
        }
        if prop in LEGACY_PROPERTY_FIELDS:
            output[LEGACY_PROPERTY_FIELDS[prop]] = raw["value"]
        else:
            unsupported[prop] += 1
        properties[prop] += 1
        for name in CONDITION_FIELDS:
            if raw.get(name) is not None:
                condition_counts[name] += 1
        projected.append(output)
    if not projected:
        raise ValueError("historical input requires a nonempty source measurement graph")
    return projected, {
        "source_measurements": len(projected),
        "papers": len({row["paper_id"] for row in projected}),
        "properties": dict(sorted(properties.items())),
        "legacy_property_aliases": LEGACY_PROPERTY_FIELDS,
        "properties_without_native_legacy_field": dict(sorted(unsupported.items())),
        "present_conditions_preserved_but_not_read_by_legacy_builder": dict(
            sorted(condition_counts.items())
        ),
        "legacy_material_identity": "original sample label, globally keyed by native v0.5 code",
        "conditions_synthesized_as_cycle_count_property": False,
        "scientific_quality_certified": False,
    }


def prepare_historical_inputs(
    snapshot: Path, corpus: BoundFile, graph_nodes: BoundFile, graph_edges: BoundFile, out_dir: Path
) -> dict:
    snapshot, out_dir = snapshot.resolve(), out_dir.resolve()
    source_manifest = verify_baseline(snapshot)
    if not source_manifest["public_v05_release_identified"]:
        raise ValueError("historical input adaptation requires the identified v0.5 source")
    for source in (snapshot, corpus.path.parent, graph_nodes.path.parent, graph_edges.path.parent):
        if out_dir == source or out_dir.is_relative_to(source):
            raise ValueError("historical inputs must be outside original source/data directories")
    if graph_nodes.path.parent != graph_edges.path.parent:
        raise ValueError("source graph pair must come from one directory")
    if out_dir.exists():
        raise FileExistsError("historical input adaptation requires a new directory")
    for binding in (corpus, graph_nodes, graph_edges):
        _check(binding)
    corpus_data, _ = validate_corpus(corpus.path.parent)
    records, summary = project_source_graph(graph_nodes.path, graph_edges.path)
    out_dir.mkdir(parents=True, exist_ok=False)
    chunks = corpus.path.parent / "chunk_preview.jsonl"
    shutil.copyfile(chunks, out_dir / chunks.name)
    with (out_dir / "extraction_preview.jsonl").open("x", encoding="utf-8") as handle:
        for row in records:
            handle.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    if file_sha(out_dir / chunks.name) != file_sha(chunks):
        raise ValueError("legacy chunk copy is not byte-identical")
    for binding in (corpus, graph_nodes, graph_edges):
        _check(binding)
    verify_baseline(snapshot)
    manifest = {
        "schema": SCHEMA,
        "status": "inputs_prepared_native_runtime_unverified",
        "snapshot_dir": str(snapshot),
        "snapshot_manifest_sha256": file_sha(snapshot / "manifest.json"),
        "revision": source_manifest["revision"],
        "tree": source_manifest["tree"],
        "bound_inputs": {
            name: binding.model_dump(mode="json")
            for name, binding in (
                ("corpus_manifest", corpus),
                ("graph_nodes", graph_nodes),
                ("graph_edges", graph_edges),
            )
        },
        "implementation_sha256": file_sha(Path(__file__)),
        "chunks": corpus_data["chunks"],
        "indexed_papers": corpus_data["indexed_papers"],
        "known_incomplete_papers": corpus_data.get("known_incomplete_papers", []),
        "source_input_files_checked": len(corpus_data["inputs_sha256"]),
        "artifacts_sha256": {
            name: file_sha(out_dir / name)
            for name in ("chunk_preview.jsonl", "extraction_preview.jsonl")
        },
        "projection": summary,
        "controlled_common_data_comparison": True,
        "historical_private_configuration_recovered": False,
        "qa_evaluated": False,
        "human_review_completed": False,
        "quality_certified": False,
        "model_api_calls": 0,
        "training": False,
    }
    write_json(out_dir / "manifest.json", manifest)
    return manifest


def validate_historical_inputs(directory: Path) -> dict:
    manifest = json.loads((directory / "manifest.json").read_text())
    if (
        manifest.get("schema") != SCHEMA
        or manifest.get("status") != "inputs_prepared_native_runtime_unverified"
        or set(manifest["artifacts_sha256"]) != {"chunk_preview.jsonl", "extraction_preview.jsonl"}
    ):
        raise ValueError("invalid historical input manifest")
    snapshot = Path(manifest["snapshot_dir"])
    source = verify_baseline(snapshot)
    if (
        not source["public_v05_release_identified"]
        or source["revision"] != manifest["revision"]
        or source["tree"] != manifest["tree"]
        or file_sha(snapshot / "manifest.json") != manifest["snapshot_manifest_sha256"]
    ):
        raise ValueError("historical source identity changed")
    for binding in manifest["bound_inputs"].values():
        _check(BoundFile.model_validate(binding))
    for name, expected in manifest["artifacts_sha256"].items():
        if (directory / name).is_symlink() or file_sha(directory / name) != expected:
            raise ValueError("historical input artifact changed")
    inputs = manifest["bound_inputs"]
    corpus = json.loads(Path(inputs["corpus_manifest"]["path"]).read_text())
    if (
        manifest["chunks"] != corpus["chunks"]
        or manifest["indexed_papers"] != corpus["indexed_papers"]
        or file_sha(directory / "chunk_preview.jsonl")
        != corpus["artifacts_sha256"]["chunk_preview.jsonl"]
    ):
        raise ValueError("historical chunk copy/count differs from the bound corpus")
    records, summary = project_source_graph(
        Path(inputs["graph_nodes"]["path"]), Path(inputs["graph_edges"]["path"])
    )
    actual = iter(_rows(directory / "extraction_preview.jsonl"))
    if (
        any(next(actual, None) != row for row in records)
        or next(actual, None) is not None
        or manifest["projection"] != summary
    ):
        raise ValueError("historical projection differs from original source records")
    return manifest
