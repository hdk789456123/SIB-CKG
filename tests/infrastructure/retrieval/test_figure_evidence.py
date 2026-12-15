from __future__ import annotations

import hashlib
import importlib
import json
import os
from pathlib import Path

import pytest

from backend.infrastructure.ingestion.llm_extraction.figures import FigureRecord


def _module():
    try:
        return importlib.import_module("backend.infrastructure.retrieval.figure_evidence")
    except ModuleNotFoundError as error:
        pytest.fail(f"local figure evidence consumer is missing: {error}")


def _record(**changes) -> dict:
    row = {
        "paper_id": "P1", "figure_id": "Fig. 3#2",
        "image_path": "/fixture/P1/images/cv.png", "image_sha256": "a" * 64,
        "caption": "Fig. 3. Na3V2(PO4)3 cyclic voltammetry at several scan rates.",
        "description": {
            "figure_type": "cv",
            "x_axis": {"label": "Voltage", "unit": "V"},
            "y_axis": {"label": "Current", "unit": "mA"},
            "series": ["0.1 mV/s", "0.2 mV/s"],
            "observations": [{"text": "An oxidation peak appears near 3.4 V.",
                              "value": 3.4, "unit": "V"}],
            "reading_confidence": "high",
        },
        "model": "fixture-vlm", "prompt_version": "figure_v1", "source": "figure",
    }
    row.update(changes)
    return row


def _write(path: Path, rows: list[dict]) -> Path:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


def _local_record(directory: Path, **changes) -> dict:
    image = directory / "cv.png"
    image.write_bytes(b"synthetic-image-content")
    return _record(image_path=str(image), image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(), **changes)


def test_adapter_preserves_visual_provenance_and_separates_caption_from_generated_readout():
    record = FigureRecord.model_validate(_record())
    document = _module().figure_record_to_document(record, source=Path("/fixture/figures.jsonl"))
    metadata = document.metadata
    assert metadata["modality"] == "figure"
    assert metadata["image_sha256"] == "a" * 64
    assert metadata["figure_id"] == "Fig. 3#2"
    assert metadata["paper_id"] == "P1"
    assert metadata["model"] == "fixture-vlm"
    assert metadata["prompt_version"] == "figure_v1"
    assert metadata["reading_confidence"] == "low"
    assert metadata["model_reading_confidence"] == "high"
    assert metadata["measurement_eligible"] is False
    assert metadata["numeric_training_allowed"] is False
    assert metadata["evidence_quote"] == record.caption
    assert "3.4" not in metadata["evidence_quote"]
    assert all(part in document.page_content for part in (
        "图注原文:", record.caption, "模型读图描述（未人工验证）:",
        "3.4 V", "reading_confidence=low", "不可作为数值测量或训练样本",
    ))
    assert not {"measurement_id", "property", "value", "conditions"} & metadata.keys()
    assert document.metadata["chunk_id"] == _module().figure_record_to_document(
        record, source=Path("/other/location/figures.jsonl")
    ).metadata["chunk_id"]


def test_local_search_reads_full_records_and_rejects_lossy_or_untraceable_rows(tmp_path):
    source = _write(tmp_path / "figures.jsonl", [
        _local_record(tmp_path),
        {"paper_id": "P2", "figure_id": "Fig. 1", "text": "Na3V2(PO4)3 CV"},
        _record(paper_id="P3", image_sha256=""),
        _record(paper_id="P4", model=""),
    ])
    docs = _module().search_figure_evidence("Na3V2(PO4)3 cyclic voltammetry", source, top_k=5)
    assert len(docs) == 1 and docs[0].metadata["paper_id"] == "P1"
    assert docs[0].metadata["retrieval_channel"] == "figure_description_lexical"
    assert _module().search_figure_evidence("Na99XeO99 cyclic voltammetry", source) == []
    assert _module().search_figure_evidence("unrelateddiffractiontoken", source) == []


def test_sidecar_file_refreshes_without_leaking_result_mutations(tmp_path):
    source = _write(tmp_path / "figures.jsonl", [_local_record(tmp_path)])
    module = _module()
    first = module.search_figure_evidence("cyclic voltammetry", source)
    first[0].metadata["reading_confidence"] = "high"
    assert module.search_figure_evidence("cyclic voltammetry", source)[0].metadata["reading_confidence"] == "low"
    before = source.stat().st_mtime_ns
    _write(source, [_local_record(tmp_path, paper_id="P2")])
    os.utime(source, ns=(before + 1_000_000, before + 1_000_000))
    assert module.search_figure_evidence("cyclic voltammetry", source)[0].metadata["paper_id"] == "P2"


def test_missing_empty_and_malformed_optional_sidecars_are_nonfatal(tmp_path):
    module = _module()
    assert module.search_figure_evidence("CV", None) == []
    assert module.search_figure_evidence("CV", tmp_path / "missing.jsonl") == []
    source = tmp_path / "figures.jsonl"
    source.write_text("", encoding="utf-8")
    assert module.search_figure_evidence("CV", source) == []
    source.write_text("{not-json}\n[]\n", encoding="utf-8")
    assert module.search_figure_evidence("CV", source) == []
    _write(source, [_record()])
    assert module.search_figure_evidence("CV", source, top_k=0) == []
    assert module.search_figure_evidence("", source) == []
