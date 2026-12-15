"""Immutable optional figure-description indexes with full source provenance.

No VLM calls, downloads, training, or automatic scientific approvals. Dense indexes
use an explicit existing local CPU model. Evidence nodes describe figures; they
never create Measurement nodes or material-property assertions.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import math
import shutil
import tempfile
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

from langchain_core.documents import Document

from backend.infrastructure.diagnostics import report_degradation
from backend.infrastructure.retrieval.figure_evidence import (
    _file_identity,
    _verified_image_path,
    load_verified_figure_documents,
)
from backend.infrastructure.retrieval.graph_entity_linking import build_local_graph_embedder
from backend.infrastructure.retrieval.text_index import _BM25Index
from backend.infrastructure.retrieval.tokenization import tokenize

SCHEMA = "figure-evidence-index-v1"
_LOG = logging.getLogger(__name__)
_FILES = (
    "records.jsonl",
    "publications.json",
    "publications.jsonl",
    "documents.jsonl",
    "vectors.json",
    "embedding_windows.jsonl",
    "evidence_nodes.jsonl",
    "evidence_edges.jsonl",
    "candidate_catalog.json",
    "candidate_predictions.json",
    "figure_type_review.csv",
    "candidate_run_manifest.json",
    "candidate_binding.json",
)


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8"
    )


def _jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n" for row in rows),
        encoding="utf-8",
    )


def _model_signature(path: Path) -> dict[str, str]:
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("dense figure index requires an existing absolute local model directory")
    files = {str(p.relative_to(path)): _sha(p) for p in sorted(path.rglob("*")) if p.is_file()}
    if not files:
        raise ValueError("local model directory is empty")
    return files


def _description_token_contract(
    path: Path,
    documents: list[Document],
) -> tuple[dict[str, Any], list[str], list[int], list[dict[str, Any]]]:
    """Prepare overlapping bounded windows so long readouts are not silently truncated."""
    from transformers import AutoTokenizer

    config_path = path / "sentence_bert_config.json"
    config = json.loads(config_path.read_text()) if config_path.is_file() else {}
    tokenizer = AutoTokenizer.from_pretrained(
        str(path),
        local_files_only=True,
        trust_remote_code=False,
    )
    limit = int(config.get("max_seq_length") or tokenizer.model_max_length)
    special_tokens = tokenizer.num_special_tokens_to_add(pair=False)
    payload_limit = limit - special_tokens
    overlap = min(64, max(0, payload_limit // 4))
    inputs: list[str] = []
    document_indices: list[int] = []
    window_rows: list[dict[str, Any]] = []
    lengths: list[int] = []
    rows_over_limit = 0
    for index, document in enumerate(documents):
        text = document.metadata["generated_description"]
        token_ids = tokenizer.backend_tokenizer.encode(text, add_special_tokens=False).ids
        full_length = len(token_ids) + special_tokens
        lengths.append(full_length)
        if full_length <= limit:
            inputs.append(text)
            document_indices.append(index)
            window_rows.append(
                {
                    "document_index": index,
                    "token_start": 0,
                    "token_end": len(token_ids),
                    "source_token_count": len(token_ids),
                    "text": text,
                    "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
                }
            )
            continue
        rows_over_limit += 1
        stride = max(1, payload_limit - overlap)
        for start in range(0, len(token_ids), stride):
            window = token_ids[start : start + payload_limit]
            if not window:
                break
            window_text = tokenizer.decode(
                window, skip_special_tokens=True, clean_up_tokenization_spaces=False
            )
            if (
                len(tokenizer.backend_tokenizer.encode(window_text, add_special_tokens=True).ids)
                > limit
            ):
                raise ValueError("decoded embedding window exceeds the bound encoder token limit")
            inputs.append(window_text)
            document_indices.append(index)
            window_rows.append(
                {
                    "document_index": index,
                    "token_start": start,
                    "token_end": start + len(window),
                    "source_token_count": len(token_ids),
                    "text": window_text,
                    "text_sha256": hashlib.sha256(window_text.encode()).hexdigest(),
                }
            )
            if start + payload_limit >= len(token_ids):
                break
    return (
        {
            "configured_model_max_seq_length": limit,
            "description_token_count_min": min(lengths),
            "description_token_count_max": max(lengths),
            "description_rows_over_limit": rows_over_limit,
            "embedding_windows": len(inputs),
            "window_overlap_tokens": overlap,
            "query_truncation": "query is encoded with the bound model default max_seq_length",
        },
        inputs,
        document_indices,
        window_rows,
    )


def _vectors(rows: Any, count: int) -> tuple[list[list[float]], int]:
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError("embedding row count mismatch")
    width = None
    normalized = []
    for row in rows:
        if (
            not isinstance(row, list)
            or not row
            or any(type(x) not in (int, float) or not math.isfinite(x) for x in row)
        ):
            raise ValueError("embedding vectors must contain finite numbers")
        if width is None:
            width = len(row)
        if len(row) != width:
            raise ValueError("embedding dimensions differ")
        norm = math.sqrt(sum(x * x for x in row))
        if not math.isfinite(norm) or norm <= 0:
            raise ValueError("embedding norm is zero or nonfinite")
        normalized.append([x / norm for x in row])
    return normalized, width or 0


def _publication_documents(
    documents: list[Document], publications: Mapping[str, Any]
) -> list[Document]:
    result = []
    for document in documents:
        copied = document.model_copy(deep=True)
        paper = str(copied.metadata["paper_id"])
        publication = publications.get(paper)
        if not isinstance(publication, Mapping) or not str(publication.get("title") or "").strip():
            raise ValueError(f"figure has no bound publication: {paper}")
        copied.metadata.update(
            title=publication["title"],
            source_title=publication["title"],
            source_name=publication["title"],
            doi=publication.get("doi"),
            publication_id=f"Publication:{paper}",
            publication_record_sha256=publication.get("record_sha256"),
            visual_sample_id=None,
            model_predicted_type=None,
            sample_caption_original=None,
            sample_caption_match_basis=None,
            evidence_id=f"Evidence:{copied.metadata['chunk_id']}",
        )
        copied.page_content = (
            copied.page_content.rsplit("\n文献: ", 1)[0] + f"\n文献: {publication['title']}"
        )
        result.append(copied)
    return result


def _bind_sample_contract(
    documents: list[Document],
    *,
    candidate_catalog_path: Path | None,
    predictions_path: Path | None,
    figure_types_path: Path | None,
    run_manifest_path: Path | None,
) -> tuple[dict[str, Any] | None, dict[str, bytes]]:
    paths = (candidate_catalog_path, predictions_path, figure_types_path, run_manifest_path)
    if not any(paths):
        return None, {
            "candidate_catalog.json": b"{}\n",
            "candidate_predictions.json": b"{}\n",
            "figure_type_review.csv": b"",
            "candidate_run_manifest.json": b"{}\n",
            "candidate_binding.json": b"{}\n",
        }
    if any(p is None for p in paths):
        raise ValueError(
            "sample contract requires candidate, prediction, label and run-manifest files"
        )
    catalog_path, prediction_path, labels_path, manifest_path = (
        Path(p).resolve(strict=True) for p in paths
    )
    catalog = json.loads(catalog_path.read_text())
    predictions = json.loads(prediction_path.read_text())
    run_manifest = json.loads(manifest_path.read_text())
    with labels_path.open(encoding="utf-8-sig", newline="") as handle:
        label_rows = list(csv.DictReader(handle))
    candidates = catalog.get("figures")
    predicted = predictions.get("predictions")
    if not isinstance(candidates, list) or not isinstance(predicted, list):
        raise ValueError("sample catalog or predictions have an invalid schema")
    candidate_by_id = {str(c["sample_id"]): c for c in candidates}
    if len(candidate_by_id) != len(candidates) or not candidates:
        raise ValueError("candidate sample IDs are empty or duplicated")
    labels_by_id = {str(r["sample_id"]): r for r in label_rows}
    if len(labels_by_id) != len(label_rows) or set(labels_by_id) != set(candidate_by_id):
        raise ValueError("candidate set does not match the human-label worksheet")
    if any(r.get("human_type", "").strip() or r.get("annotator", "").strip() for r in label_rows):
        raise ValueError("source figure-type worksheet already contains human labels")
    predicted_by_id = {str(r["sample_id"]): r for r in predicted}
    if len(predicted_by_id) != len(predicted) or not set(predicted_by_id) <= set(candidate_by_id):
        raise ValueError("prediction sample IDs are duplicated or outside the candidate set")
    if len(predicted) != run_manifest.get("sample_ids_with_output"):
        raise ValueError("prediction count differs from the frozen run manifest")
    if len(candidates) != run_manifest.get("rows_in_frozen_sample"):
        raise ValueError("candidate count differs from the frozen run manifest")
    if predictions.get("gold_sha256") != _sha(labels_path) or run_manifest.get(
        "source_gold_csv_sha256"
    ) != _sha(labels_path):
        raise ValueError("figure-type worksheet SHA differs from the frozen prediction contract")
    docs_by_image = {d.metadata["image_sha256"]: d for d in documents}
    if len(docs_by_image) != len(documents):
        raise ValueError("figure records contain duplicate image hashes")
    sample_id_by_image = {}
    caption_whitespace_only = []
    for sample_id, candidate in candidate_by_id.items():
        expected = {
            "paper_id": candidate["paper_id"],
            "figure_id": candidate["figure_id"],
            "image_sha256": candidate["image_sha256"],
        }
        label = labels_by_id[sample_id]
        if any(label.get(k) != v for k, v in expected.items()):
            raise ValueError("human worksheet and candidate catalog disagree")
        if candidate["image_sha256"] in sample_id_by_image:
            raise ValueError("sample reuses an image hash across multiple sample IDs")
        sample_id_by_image[candidate["image_sha256"]] = sample_id
    for sample_id, prediction in predicted_by_id.items():
        candidate = candidate_by_id[sample_id]
        if prediction.get("image_sha256") != candidate["image_sha256"]:
            raise ValueError("prediction image SHA differs from candidate catalog")
        document = docs_by_image.get(candidate["image_sha256"])
        if document is None:
            raise ValueError("prediction has no corresponding full FigureRecord")
        label = labels_by_id[sample_id]
        record_caption = document.metadata["figure_group_caption"]
        label_caption = label.get("caption")
        if (
            document.metadata["paper_id"] != candidate["paper_id"]
            or document.metadata["figure_id"] != candidate["figure_id"]
            or not isinstance(label_caption, str)
            or " ".join(record_caption.split()) != " ".join(label_caption.split())
            or Path(document.metadata["image_path"]).resolve()
            != Path(label["image_path"]).resolve()
            or document.metadata["model"] != run_manifest.get("model")
            or document.metadata["prompt_version"] != run_manifest.get("prompt_version")
        ):
            raise ValueError("full FigureRecord source differs from its bound sample or model run")
        if prediction.get("figure_type") != document.metadata["figure_type"]:
            raise ValueError("prediction type differs from full FigureRecord")
        if record_caption != label_caption:
            caption_whitespace_only.append(sample_id)
        document.metadata.update(
            visual_sample_id=sample_id,
            model_predicted_type=prediction["figure_type"],
            sample_caption_original=label_caption,
            sample_caption_match_basis="exact"
            if record_caption == label_caption
            else "whitespace_only",
        )
    indexed_ids = {
        sample_id
        for sample_id, candidate in candidate_by_id.items()
        if candidate["image_sha256"] in docs_by_image
    }
    if indexed_ids != set(predicted_by_id):
        raise ValueError("indexed figure descriptions differ from prediction coverage")
    summary = {
        "candidate_count": len(candidates),
        "prediction_count": len(predicted),
        "indexed_count": len(indexed_ids),
        "missing_candidate_ids": sorted(set(candidate_by_id) - indexed_ids),
        "caption_whitespace_only_sample_ids": sorted(caption_whitespace_only),
        "human_fields_blank": True,
        "human_accuracy_computed": False,
        "candidate_catalog_sha256": _sha(catalog_path),
        "prediction_file_sha256": _sha(prediction_path),
        "human_label_file_sha256": _sha(labels_path),
        "run_manifest_sha256": _sha(manifest_path),
    }
    copies = {
        "candidate_catalog.json": catalog_path.read_bytes(),
        "candidate_predictions.json": prediction_path.read_bytes(),
        "figure_type_review.csv": labels_path.read_bytes(),
        "candidate_run_manifest.json": manifest_path.read_bytes(),
        "candidate_binding.json": (
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
        ).encode(),
    }
    return summary, copies


def _verify_publication_registry(
    path_value: str | None, expected_sha: str | None, publications: Mapping[str, Any]
) -> None:
    if not path_value and not expected_sha:
        return  # Fixture indexes may use an explicitly supplied, isolated publication map.
    if not path_value or not expected_sha:
        raise ValueError("publication registry path and SHA must be bound together")
    path = Path(path_value).resolve(strict=True)
    if _sha(path) != expected_sha:
        raise ValueError("publication registry changed after figure index build")
    registry = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        paper = str(record["paper_id"])
        if paper in registry:
            raise ValueError("publication registry has duplicate paper IDs")
        record_sha = hashlib.sha256(
            json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        registry[paper] = {
            "title": record.get("title"),
            "doi": record.get("doi"),
            "record_sha256": record_sha,
        }
    for paper, bound in publications.items():
        if registry.get(paper) != bound:
            raise ValueError("indexed publication metadata differs from the bound source registry")


def build_figure_index(
    source: Path,
    output: Path,
    *,
    publications: Mapping[str, Any],
    model_path: Path | None = None,
    publication_registry_path: Path | None = None,
    publication_registry_sha256: str | None = None,
    candidate_catalog_path: Path | None = None,
    predictions_path: Path | None = None,
    figure_types_path: Path | None = None,
    run_manifest_path: Path | None = None,
) -> dict[str, Any]:
    """Build into a new directory; failure never replaces an existing artifact."""
    source, output = source.resolve(strict=True), output.absolute()
    if output.exists():
        raise FileExistsError(output)
    documents = _publication_documents(
        load_verified_figure_documents(source, strict=True), publications
    )
    if not documents:
        raise ValueError("figure source is empty")
    sample_summary, sample_copies = _bind_sample_contract(
        documents,
        candidate_catalog_path=candidate_catalog_path,
        predictions_path=predictions_path,
        figure_types_path=figure_types_path,
        run_manifest_path=run_manifest_path,
    )
    source_hash = _sha(source)
    model = None
    vectors = []
    vector_document_indices: list[int] = []
    embedding_window_rows: list[dict[str, Any]] = []
    width = 0
    token_contract = None
    if model_path is not None:
        model_path = model_path.absolute() if model_path.is_absolute() else model_path
        signature = _model_signature(model_path)
        encoder = build_local_graph_embedder(model_path)
        if encoder is None:
            raise ValueError("local CPU encoder unavailable")
        token_contract, embedding_inputs, vector_document_indices, embedding_window_rows = (
            _description_token_contract(model_path, documents)
        )
        # Keep full evidence documents; embedding uses the caption/description text.
        vectors, width = _vectors(encoder(embedding_inputs), len(embedding_inputs))
        if signature != _model_signature(model_path):
            raise ValueError("local model changed during index build")
        model = {
            "path": str(model_path.resolve()),
            "files_sha256": signature,
            "device": "cpu",
            "local_files_only": True,
            "trust_remote_code": False,
            "input": "all description tokens represented by bounded overlapping embedding windows",
        }
    if _sha(source) != source_hash or any(_verified_image_path(d) is None for d in documents):
        raise ValueError("figure inputs changed during build")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=".figure-index-", dir=output.parent))
    try:
        shutil.copyfile(source, temporary / "records.jsonl")
        for filename, content in sample_copies.items():
            (temporary / filename).write_bytes(content)
        used_publications = {
            str(d.metadata["paper_id"]): dict(publications[str(d.metadata["paper_id"])])
            for d in documents
        }
        _json(temporary / "publications.json", used_publications)
        _jsonl(
            temporary / "publications.jsonl",
            [
                {
                    "id": f"Publication:{paper}",
                    "_label": "Publication",
                    "_key": paper,
                    "title": value["title"],
                    "doi": value.get("doi"),
                    "source_record_sha256": value.get("record_sha256"),
                }
                for paper, value in sorted(used_publications.items())
            ],
        )
        _jsonl(
            temporary / "documents.jsonl",
            [{"page_content": d.page_content, "metadata": d.metadata} for d in documents],
        )
        _json(
            temporary / "vectors.json",
            {
                "vectors": vectors,
                "document_indices": vector_document_indices,
                "window_overlap_tokens": token_contract["window_overlap_tokens"]
                if token_contract
                else 0,
            },
        )
        _jsonl(temporary / "embedding_windows.jsonl", embedding_window_rows)
        _jsonl(
            temporary / "evidence_nodes.jsonl",
            [
                {
                    "id": d.metadata["evidence_id"],
                    "_label": "Evidence",
                    "modality": "figure",
                    "quote": d.metadata["evidence_quote"],
                    "generated_description": d.metadata["generated_description"],
                    **{
                        k: d.metadata[k]
                        for k in (
                            "paper_id",
                            "figure_id",
                            "image_path",
                            "image_sha256",
                            "model",
                            "prompt_version",
                            "source_input_sha256",
                            "source_line_number",
                            "source_record_sha256",
                            "visual_sample_id",
                            "model_predicted_type",
                            "sample_caption_original",
                            "sample_caption_match_basis",
                            "claim_support",
                            "reading_confidence",
                            "model_reading_confidence",
                            "visual_validation_status",
                            "measurement_eligible",
                            "numeric_training_allowed",
                            "numeric_use_allowed",
                        )
                    },
                }
                for d in documents
            ],
        )
        _jsonl(
            temporary / "evidence_edges.jsonl",
            [
                {
                    "source": d.metadata["evidence_id"],
                    "relation": "FROM",
                    "target": d.metadata["publication_id"],
                }
                for d in documents
            ],
        )
        manifest = {
            "schema": SCHEMA,
            "source_path": str(source),
            "source_sha256": source_hash,
            "publication_registry_path": str(publication_registry_path.resolve())
            if publication_registry_path
            else None,
            "publication_registry_sha256": publication_registry_sha256,
            "sample_contract": sample_summary,
            "documents": len(documents),
            "dense_dimensions": width,
            "model": model,
            "token_contract": token_contract,
            "artifacts_sha256": {name: _sha(temporary / name) for name in _FILES},
            "quality_certified": False,
            "human_review_performed": False,
            "measurements_created": 0,
            "api_calls": 0,
            "network_attempts": 0,
            "external_model_calls": 0,
            "gpu_used": False,
        }
        _json(temporary / "manifest.json", manifest)
        if output.exists():
            raise FileExistsError(output)
        temporary.rename(output)
        return manifest
    except BaseException:
        shutil.rmtree(temporary)
        raise


@lru_cache(maxsize=2)
def _load(
    path: str, stamp: tuple
) -> tuple[
    dict,
    tuple[Document, ...],
    list[list[float]],
    list[int],
    _BM25Index,
]:
    del stamp
    directory = Path(path)
    manifest = json.loads((directory / "manifest.json").read_text())
    if (
        manifest.get("schema") != SCHEMA
        or manifest.get("quality_certified") is not False
        or manifest.get("human_review_performed") is not False
        or manifest.get("measurements_created") != 0
    ):
        raise ValueError("unsupported or incorrectly approved figure index")
    if set(manifest["artifacts_sha256"]) != set(_FILES):
        raise ValueError("incomplete figure index artifacts")
    for name in _FILES:
        if _sha(directory / name) != manifest["artifacts_sha256"][name]:
            raise ValueError("figure index artifact changed")
    source = Path(manifest["source_path"])
    if (
        _sha(source) != manifest["source_sha256"]
        or _sha(directory / "records.jsonl") != manifest["source_sha256"]
    ):
        raise ValueError("figure source changed after index build")
    publications = json.loads((directory / "publications.json").read_text())
    _verify_publication_registry(
        manifest.get("publication_registry_path"),
        manifest.get("publication_registry_sha256"),
        publications,
    )
    expected = _publication_documents(
        load_verified_figure_documents(source, strict=True), publications
    )
    if manifest.get("sample_contract") is not None:
        sample_summary, _ = _bind_sample_contract(
            expected,
            candidate_catalog_path=directory / "candidate_catalog.json",
            predictions_path=directory / "candidate_predictions.json",
            figure_types_path=directory / "figure_type_review.csv",
            run_manifest_path=directory / "candidate_run_manifest.json",
        )
        if sample_summary != manifest["sample_contract"]:
            raise ValueError("sample contract differs from its original bound artifacts")
    documents = tuple(
        Document(**json.loads(line))
        for line in (directory / "documents.jsonl").read_text().splitlines()
    )
    if len(documents) != manifest["documents"] or len(documents) != len(expected):
        raise ValueError("figure document count mismatch")
    for actual, reference in zip(documents, expected, strict=True):
        if actual.page_content != reference.page_content or actual.metadata != reference.metadata:
            raise ValueError("indexed document differs from its original figure record")
    raw = json.loads((directory / "vectors.json").read_text())
    if not isinstance(raw, dict) or set(raw) != {
        "vectors",
        "document_indices",
        "window_overlap_tokens",
    }:
        raise ValueError("invalid vector window file")
    vectors, width = (
        _vectors(raw["vectors"], len(raw["vectors"])) if manifest["model"] is not None else ([], 0)
    )
    vector_document_indices = raw["document_indices"]
    window_rows = [
        json.loads(line)
        for line in (directory / "embedding_windows.jsonl").read_text().splitlines()
        if line
    ]
    if (
        width != manifest["dense_dimensions"]
        or len(vector_document_indices) != len(vectors)
        or len(window_rows) != len(vectors)
        or any(type(i) is not int or not 0 <= i < len(documents) for i in vector_document_indices)
        or (manifest["model"] is None and (raw["vectors"] or vector_document_indices))
    ):
        raise ValueError("dense vector metadata mismatch")
    intervals: dict[int, list[tuple[int, int, int]]] = {}
    for window, document_index in zip(window_rows, vector_document_indices, strict=True):
        if (
            window["document_index"] != document_index
            or hashlib.sha256(window["text"].encode()).hexdigest() != window["text_sha256"]
            or not 0 <= window["token_start"] < window["token_end"] <= window["source_token_count"]
        ):
            raise ValueError("dense embedding window provenance mismatch")
        intervals.setdefault(document_index, []).append(
            (window["token_start"], window["token_end"], window["source_token_count"])
        )
    if manifest["model"] is not None:
        if set(intervals) != set(range(len(documents))):
            raise ValueError("dense window index does not cover every description")
        for rows in intervals.values():
            rows.sort()
            if (
                rows[0][0] != 0
                or rows[-1][1] != rows[0][2]
                or any(row[2] != rows[0][2] for row in rows)
            ):
                raise ValueError("dense windows do not span the complete description")
            if any(left[1] < right[0] for left, right in zip(rows, rows[1:], strict=False)):
                raise ValueError("dense windows contain a token gap")
    elif window_rows:
        raise ValueError("BM25-only index unexpectedly contains dense windows")
    return (
        manifest,
        documents,
        vectors,
        vector_document_indices,
        _BM25Index(list(documents), k1=1.5, b=0.75),
    )


def search_indexed_figure_documents(
    query: str,
    directory: Path | None,
    *,
    mode: str = "hybrid",
    top_k: int = 5,
    model_path: Path | None = None,
) -> list[Document]:
    """Search a verified index; unavailable optional artifacts yield no candidates."""
    if directory is None or top_k <= 0 or not query.strip():
        return []
    try:
        directory = directory.resolve(strict=True)
        manifest_path = directory / "manifest.json"
        preview = json.loads(manifest_path.read_text())
        source = Path(preview["source_path"])
        input_paths = [manifest_path, *(directory / f for f in _FILES), source]
        if preview.get("publication_registry_path"):
            input_paths.append(Path(preview["publication_registry_path"]))
        stamp = tuple(_file_identity(p.stat()) for p in input_paths)
        manifest, docs, vectors, vector_document_indices, bm25 = _load(str(directory), stamp)
        if mode not in {"bm25", "dense", "hybrid"}:
            raise ValueError("unknown figure search mode")
        formulas = {t for t in tokenize(query) if t.startswith("chem:")}
        eligible = {
            i
            for i, doc in enumerate(docs)
            if not formulas
            or formulas.issubset(set(tokenize(doc.metadata["generated_description"])))
        }
        rank_lists = []
        id_index = {d.metadata["chunk_id"]: i for i, d in enumerate(docs)}
        if mode in {"bm25", "hybrid"}:
            rank_lists.append(
                [
                    id_index[d.metadata["chunk_id"]]
                    for d in bm25.search(query, top_k=len(docs))
                    if id_index[d.metadata["chunk_id"]] in eligible
                ]
            )
        if mode in {"dense", "hybrid"} and manifest["model"] is not None:
            bound = manifest["model"]
            if model_path is not None and str(model_path.resolve()) != bound["path"]:
                raise ValueError("query encoder does not match indexed model")
            local_path = Path(bound["path"])
            if _model_signature(local_path) != bound["files_sha256"]:
                raise ValueError("query model changed after build")
            encode = build_local_graph_embedder(local_path)
            if encode is None:
                raise ValueError("local query encoder unavailable")
            q, width = _vectors(encode([query]), 1)
            if width != manifest["dense_dimensions"]:
                raise ValueError("query embedding dimensions mismatch")
            scores_by_document: dict[int, float] = {}
            for vector, document_index in zip(vectors, vector_document_indices, strict=True):
                if document_index not in eligible:
                    continue
                score = sum(a * b for a, b in zip(q[0], vector, strict=True))
                scores_by_document[document_index] = max(
                    scores_by_document.get(document_index, float("-inf")),
                    score,
                )
            ranked = sorted(
                scores_by_document.items(),
                key=lambda item: (-item[1], docs[item[0]].metadata["chunk_id"]),
            )
            rank_lists.append([i for i, score in ranked if score > 0])
        scores: dict[int, float] = {}
        for ranking in rank_lists:
            for rank, i in enumerate(ranking, 1):
                scores[i] = scores.get(i, 0.0) + 1 / (60 + rank)
        results = []
        for i in sorted(scores, key=lambda i: (-scores[i], docs[i].metadata["chunk_id"])):
            image = _verified_image_path(docs[i])
            if image is None:
                report_degradation("figure_retrieval", "source_image_integrity_failed")
                continue
            copied = docs[i].model_copy(deep=True)
            copied.metadata.update(
                image_path=str(image),
                image_integrity_status="sha256_verified",
                retrieval_channel=f"figure_index_{mode}",
                score=scores[i],
                figure_index_path=str(directory),
                figure_index_schema=SCHEMA,
            )
            results.append(copied)
            if len(results) >= top_k:
                break
        return results
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as error:
        report_degradation("figure_retrieval", "index_unavailable", error)
        _LOG.warning("Optional figure index unavailable: %s", directory, exc_info=True)
        return []
