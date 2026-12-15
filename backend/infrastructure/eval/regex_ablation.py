"""Independent legacy-regex graph for a controlled structured-data replacement ablation.

Regex guesses deliberately remain unverified. This module never reads LLM prediction
or material files to construct facts, and never marks candidates grounded or trainable.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import tempfile
from collections import Counter
from pathlib import Path

from backend.infrastructure.eval.extraction_io import regex_baseline_records
from backend.infrastructure.eval.figures import _rename_new_directory
from backend.infrastructure.eval.workflow_protocol import BoundFile, canonical_sha
from backend.infrastructure.graph.entity_resolution import AliasTable, EntityResolver
from backend.infrastructure.graph.kg_builder import KnowledgeGraphBuilder
from backend.infrastructure.graph.kg_store import graph_statistics, write_graph_files
from backend.infrastructure.graph.source_measurements import (
    SOURCE_MEASUREMENT_IDENTITY,
    SOURCE_MEASUREMENT_ONTOLOGY,
    canonical_record,
)
from backend.infrastructure.ingestion.llm_extraction.provenance import sample_key
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    CANONICAL_UNITS,
    CONDITION_FIELDS,
    MaterialRecord,
)
from backend.infrastructure.ingestion.retrieval_corpus import file_sha
from backend.infrastructure.retrieval.bound_hybrid_index import (
    iter_rows,
    validate_corpus,
    write_json,
)
from backend.infrastructure.retrieval.metadata_extraction import extract_metadata

SCHEMA = "controlled_regex_graph_v1"
ROOT = Path(__file__).resolve().parents[3]
ARTIFACTS = (
    "candidates.jsonl",
    "material_candidates.jsonl",
    "nodes.jsonl",
    "edges.jsonl",
    "graph.graphml",
)
IMPLEMENTATION = (
    "backend/infrastructure/eval/regex_ablation.py",
    "backend/infrastructure/eval/extraction_io.py",
    "backend/infrastructure/retrieval/metadata_extraction.py",
    "backend/infrastructure/graph/source_measurements.py",
    "backend/infrastructure/graph/entity_resolution.py",
    "backend/infrastructure/graph/formula.py",
    "backend/infrastructure/graph/kg_builder.py",
    "backend/infrastructure/graph/kg_store.py",
    "backend/infrastructure/ingestion/llm_extraction/schemas.py",
    "backend/infrastructure/ingestion/llm_extraction/provenance.py",
    "backend/infrastructure/ingestion/retrieval_corpus.py",
    "backend/infrastructure/retrieval/bound_hybrid_index.py",
    "backend/infrastructure/eval/workflow_protocol.py",
)


def rows(path):
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError("regex graph artifacts must contain JSON objects")
            yield value


def _legacy_key(record):
    fields = (
        ("c_rate", "voltage_low_V", "voltage_high_V")
        if record.property == "specific_capacity"
        else ("cycle_number", "c_rate")
    )
    return (
        record.paper_id,
        record.property,
        record.value,
        record.formula,
        tuple(sorted((field, getattr(record, field)) for field in fields)),
    )


def extract_candidates(directory: Path):
    """The original extractor/converter on exact common chunks, with its original dedup key."""
    candidates, materials, seen = [], [], {}
    counters, papers = Counter(), set()
    for line_number, source in enumerate(iter_rows(directory / "chunk_preview.jsonl"), 1):
        counters["common_chunks"] += 1
        metadata, text = source["metadata"], source["page_content"]
        if metadata.get("screen_label") != "cathode_research":
            continue
        counters["research_chunks"] += 1
        papers.add(metadata["paper_id"])
        extracted = extract_metadata(text)
        # The original converter derives paper identity from this legacy source string.
        # Keep the true common-corpus position separately, without a new number matcher.
        legacy_input = {
            **extracted,
            "source": f"{metadata['paper_id']}_common_chunk_{line_number}",
            "evidence_text": text[:500],
            "evidence_modality": metadata.get("modality"),
        }
        origin = {
            "common_line_number": line_number,
            "chunk_id": metadata["chunk_id"],
            "text_sha256": metadata["chunk_text_sha256"],
            "metadata": metadata,
        }
        for formula in extracted["formulas"]:
            materials.append(
                {
                    "paper_id": metadata["paper_id"],
                    "mention": formula,
                    "formula": formula,
                    "structure_type": extracted["structure_type"],
                    "synthesis_method": extracted["synthesis_method"],
                    "family": "unknown",
                    "dopants": "",
                    "source": "regex",
                    "origin": origin,
                    "claim_support": "not_assessed",
                }
            )
        for record in regex_baseline_records([legacy_input]):
            if any(
                value is not None and (type(value) not in (int, float) or not math.isfinite(value))
                for value in (record.value, *(getattr(record, field) for field in CONDITION_FIELDS))
            ):
                raise ValueError("legacy regex produced an unrepresentable numeric candidate")
            key = _legacy_key(record)
            if key in seen:
                candidates[seen[key]]["_regex"]["duplicate_origins"].append(origin)
                counters["duplicate_candidates"] += 1
                continue
            seen[key] = len(candidates)
            # Canonical unit labels are a schema adapter, not a new extraction rule.
            # Retain the untouched native record as evidence of this sole conversion.
            native = record.model_dump(mode="json")
            adapted = {
                **native,
                "unit": CANONICAL_UNITS[record.property],
                "chunk_id": metadata["chunk_id"],
                "grounding_status": "",
                "grounding_similarity": None,
                "extraction_run_id": "legacy_regex_common_chunks_v1",
                "_regex": {
                    "native_record": native,
                    "origin": origin,
                    "duplicate_origins": [],
                    "claim_support": "not_assessed",
                    "training_eligible": False,
                    "unit_adaptation": "property_implied_canonical_label",
                },
            }
            candidates.append(adapted)
    counters["research_papers"] = len(papers)
    counters["measurement_candidates"] = len(candidates)
    counters["material_candidates"] = len(materials)
    return candidates, materials, dict(counters), papers


def candidate_graph(candidates, materials, publications, *, input_sha, aliases, graph_version):
    builder = KnowledgeGraphBuilder(
        EntityResolver(AliasTable.load(aliases)),
        graph_version=graph_version,
        ontology_version=SOURCE_MEASUREMENT_ONTOLOGY,
        include_legacy_dopant_edges=False,
        sample_scoped_measurements=True,
    )
    for paper, metadata in sorted(publications.items()):
        builder.add_publication(
            paper,
            title=metadata.get("title") or metadata.get("source_title") or paper,
            doi=metadata.get("doi"),
            year=metadata.get("year"),
        )
    for row in materials:
        builder.add_material_record(MaterialRecord.model_validate(row))
    for number, row in enumerate(candidates, 1):
        if (
            row.get("source") != "regex"
            or row.get("grounding_status") != ""
            or row.get("grounding_similarity") is not None
        ):
            raise ValueError("regex ablation cannot consume grounded or teacher rows")
        record_sha = canonical_sha(row)
        identity = "regex:" + canonical_sha(
            {"input_sha256": input_sha, "line": number, "record": record_sha}
        )
        _, material = builder._material(
            row["paper_id"], row["material_mention"], row["formula"], None, row["extraction_run_id"]
        )
        node = builder.graph.add_node(
            "Measurement",
            identity,
            **{
                key: row[key]
                for key in (
                    "property",
                    "value",
                    "unit",
                    "value_raw",
                    "paper_id",
                    "material_mention",
                    *CONDITION_FIELDS,
                )
            },
            grounding_status="",
            confidence=None,
            sample_key=sample_key(row["paper_id"], row["material_mention"]),
            source_input_sha256=input_sha,
            source_line_number=number,
            source_record_sha256=record_sha,
            source_record_json=canonical_record(row),
            measurement_identity=SOURCE_MEASUREMENT_IDENTITY,
            claim_support="not_assessed",
            data_origin="legacy_regex",
            training_eligible=False,
            **builder._common(row["extraction_run_id"]),
        )
        origin = row["_regex"]["origin"]
        evidence = builder.graph.add_node(
            "Evidence",
            f"{row['paper_id']}:{row['chunk_id']}",
            paper_id=row["paper_id"],
            chunk_id=row["chunk_id"],
            modality=row["modality"],
            page=origin["metadata"]["page"],
            data_origin="legacy_regex",
        )
        quotes = builder.graph.nodes[evidence].setdefault("quotes", [])
        if row["evidence_quote"] not in quotes:
            quotes.append(row["evidence_quote"])
        builder.graph.add_edge(material, "HAS_MEASUREMENT", node)
        builder.graph.add_edge(
            node,
            "SUPPORTED_BY",
            evidence,
            quote=row["evidence_quote"],
            source_record_sha256=record_sha,
            quote_sha256=hashlib.sha256(row["evidence_quote"].encode()).hexdigest(),
        )
        builder.graph.add_edge(evidence, "FROM", builder.add_publication(row["paper_id"]))
    return builder.graph


def _load_common(binding):
    from backend.infrastructure.eval.controlled_resources import ControlledProtocol, check_binding

    check_binding(binding, "regex_common_protocol")
    common = ControlledProtocol.model_validate_json(binding.path.read_bytes())
    if common.regex_data_manifest is not None:
        raise ValueError("regex ablation must refer to an unmodified common protocol")
    for name in ("corpus_manifest", "graph_nodes", "graph_edges", "aliases", "encoding_contract"):
        check_binding(getattr(common, name), name)
    if common.corpus_manifest.path.parent != common.processed_dir:
        raise ValueError("common corpus path mismatch")
    return common


def _publications(directory, papers, graph_nodes):
    source = {
        row["paper_id"]: row
        for row in rows(directory / "sources.jsonl")
        if row["paper_id"] in papers
    }
    if set(source) != papers:
        raise ValueError("research publication inventory mismatch")
    original = {row["_key"]: row for row in rows(graph_nodes) if row.get("_label") == "Publication"}
    if set(original) != papers:
        raise ValueError("baseline graph publication inventory differs from regex research scope")
    for paper, item in source.items():
        if original[paper].get("title") != (item.get("title") or paper) or original[paper].get(
            "doi"
        ) != item.get("doi"):
            raise ValueError("baseline bibliography differs from common raw corpus")
    return original


def build_regex_graph(common_binding: BoundFile, out_dir: Path, *, graph_version="v2.2-regex-data"):
    common = _load_common(common_binding)
    if out_dir.exists() or out_dir.is_symlink():
        raise FileExistsError("regex graph requires a new directory")
    if not graph_version.endswith("-regex-data"):
        raise ValueError("explicit -regex-data graph version required")
    if any(
        out_dir.resolve().is_relative_to(path.resolve())
        for path in (common.processed_dir, common.graph_nodes.path.parent)
    ):
        raise ValueError("regex graph output must be separate from original inputs")
    corpus, _ = validate_corpus(common.processed_dir)
    code = {name: file_sha(ROOT / name) for name in IMPLEMENTATION}
    candidates, materials, counts, papers = extract_candidates(common.processed_dir)
    publications = _publications(common.processed_dir, papers, common.graph_nodes.path)
    if counts["research_papers"] != corpus["source_classes"]["cathode_research"]:
        raise ValueError("regex input did not cover every common research paper")
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}-", dir=out_dir.parent))
    try:
        for name, data in (
            ("candidates.jsonl", candidates),
            ("material_candidates.jsonl", materials),
        ):
            (staging / name).write_text("".join(canonical_record(row) + "\n" for row in data))
        graph = candidate_graph(
            candidates,
            materials,
            publications,
            input_sha=file_sha(staging / "candidates.jsonl"),
            aliases=common.aliases.path,
            graph_version=graph_version,
        )
        write_graph_files(graph, staging)
        manifest = {
            "schema": SCHEMA,
            "graph_version": graph_version,
            "data_origin": "legacy_regex",
            "common_protocol": common_binding.model_dump(mode="json"),
            "corpus_manifest_sha256": common.corpus_manifest.sha256,
            "counts": counts,
            "graph": graph_statistics(graph),
            "implementation_sha256": code,
            "artifacts_sha256": {name: file_sha(staging / name) for name in ARTIFACTS},
            "quality_certified": False,
            "human_review_completed": False,
            "training_eligible": False,
            "source_scope": "same common raw chunks; structured measurements and material facts replaced by legacy regex",
            "limitations": [
                "block maxima and first parseable formula are unverified associations",
                "native duplicate policy and 500-character evidence truncation retained",
                "no LLM materials, measurements, predictions or candidate completions consumed",
                "raw text and optional figure-description input stay common; this is structured-graph data ablation",
            ],
        }
        write_json(staging / "manifest.json", manifest)
        _load_common(common_binding)
        validate_corpus(common.processed_dir)
        if {name: file_sha(ROOT / name) for name in IMPLEMENTATION} != code:
            raise ValueError("regex implementation changed during build")
        _rename_new_directory(staging, out_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return manifest


def verify_regex_graph(protocol):
    from backend.infrastructure.eval.controlled_resources import ResourceNotReady, check_binding

    binding = protocol.regex_data_manifest
    if binding is None:
        raise ResourceNotReady("regex_data_manifest_missing")
    check_binding(binding, "regex_data_manifest")
    directory = binding.path.parent
    manifest = json.loads(binding.path.read_bytes())
    if (
        manifest.get("schema") != SCHEMA
        or manifest.get("data_origin") != "legacy_regex"
        or manifest.get("quality_certified") is not False
        or manifest.get("human_review_completed") is not False
        or manifest.get("training_eligible") is not False
        or not str(manifest.get("graph_version")).endswith("-regex-data")
    ):
        raise ResourceNotReady("regex_data_manifest_invalid")
    common = _load_common(BoundFile.model_validate(manifest["common_protocol"]))
    if manifest.get("corpus_manifest_sha256") != common.corpus_manifest.sha256:
        raise ResourceNotReady("regex_data_corpus_binding_mismatch")
    excluded = {"graph_nodes", "graph_edges", "regex_data_manifest"}
    if protocol.model_dump(mode="json", exclude=excluded) != common.model_dump(
        mode="json", exclude=excluded
    ):
        raise ResourceNotReady("regex_data_common_configuration_changed")
    if (
        protocol.graph_nodes.path != directory / "nodes.jsonl"
        or protocol.graph_edges.path != directory / "edges.jsonl"
    ):
        raise ResourceNotReady("regex_data_graph_paths_mismatch")
    if manifest["implementation_sha256"] != {
        name: file_sha(ROOT / name) for name in IMPLEMENTATION
    }:
        raise ResourceNotReady("regex_data_implementation_changed")
    if set(manifest["artifacts_sha256"]) != set(ARTIFACTS) or any(
        file_sha(directory / name) != digest
        for name, digest in manifest["artifacts_sha256"].items()
    ):
        raise ResourceNotReady("regex_data_artifacts_changed")
    validate_corpus(common.processed_dir)
    candidates, materials, counts, papers = extract_candidates(common.processed_dir)
    if (
        candidates != list(rows(directory / "candidates.jsonl"))
        or materials != list(rows(directory / "material_candidates.jsonl"))
        or counts != manifest["counts"]
    ):
        raise ResourceNotReady("regex_data_source_replay_mismatch")
    graph = candidate_graph(
        candidates,
        materials,
        _publications(common.processed_dir, papers, common.graph_nodes.path),
        input_sha=file_sha(directory / "candidates.jsonl"),
        aliases=common.aliases.path,
        graph_version=manifest["graph_version"],
    )
    expected_nodes = [{"id": key, **props} for key, props in graph.nodes.items()]
    expected_edges = [
        {"source": s, "relation": r, "target": t, **props}
        for (s, r, t), props in graph.edges.items()
    ]
    if expected_nodes != list(rows(directory / "nodes.jsonl")) or expected_edges != list(
        rows(directory / "edges.jsonl")
    ):
        raise ResourceNotReady("regex_data_graph_replay_mismatch")
    if manifest["graph"] != graph_statistics(graph):
        raise ResourceNotReady("regex_data_graph_statistics_mismatch")
    return {
        "data_origin": "legacy_regex",
        "source_replay_verified": True,
        "counts": counts,
        "graph": manifest["graph"],
        "quality_certified": False,
        "training_eligible": False,
    }
