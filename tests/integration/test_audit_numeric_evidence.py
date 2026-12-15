from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

from backend.infrastructure.ingestion.numeric_evidence import parse_numeric_evidence
from scripts.audit_numeric_evidence import audit, inspect_record, matching_quantities, publish


def _row(quote="capacity of216 mAh/g", **overrides):
    return {"paper_id": "P1", "property": "specific_capacity", "value": 216.0,
            "unit": "mAh/g", "evidence_quote": quote, "grounding_status": "fail", **overrides}


def test_exact_unit_comparison_cannot_use_unrelated_percent_or_thousand_factor() -> None:
    quantities = parse_numeric_evidence("216% and 216000 mAh/g and 0.216 Ah/g")
    matches = matching_quantities(quantities, Decimal("216"), "mAh/g")
    assert len(matches) == 1
    assert matches[0]["source_unit"] == "Ah/g"
    assert matches[0]["exact_factor"] == "1000"
    assert matching_quantities(parse_numeric_evidence("216 C"), Decimal("216"), "%") == []


def test_range_endpoints_never_pass_as_scalars() -> None:
    text = "5.77×10- 12to4.43e-10cm2s-1"
    result = inspect_record(_row(text, property="diffusion_coefficient", value=5.77e-12, unit="cm2/s"), text)
    assert result["classification"] == "quote_range_endpoint_only"
    assert result["quote_scalar_match"] is False
    assert result["source_scalar_match"] is False
    assert result["quote_matches"][0]["role"] == "first_endpoint"
    assert result["new_grounding_status"] is None


def test_source_and_quote_values_are_checked_separately() -> None:
    result = inspect_record(_row(), "capacity of150 mAh/g")
    assert result["classification"] == "exact_scalar_in_quote_only"
    assert result["source_matches"] == []
    assert result["new_grounding_status"] is None
    assert inspect_record(_row(), None)["classification"] == "source_chunk_unresolved"


@pytest.mark.parametrize("updates", [{"value": True}, {"unit": "%"}, {"property": "unknown", "unit": None}])
def test_invalid_targets_cannot_match(updates) -> None:
    result = inspect_record(_row(**updates), "capacity of216 mAh/g")
    assert result["classification"] == "invalid_target_or_noncanonical_unit"
    assert result["quote_matches"] == []


def _inputs(tmp_path: Path):
    markdown = tmp_path / "full.md"
    markdown.write_text("# Results\n\nMaterial delivers a capacity of216 mAh/g at 1 C.\n")
    snapshot = tmp_path / "snapshot.jsonl"
    snapshot.write_text(json.dumps({"paper_id": "P1", "title": "Title", "markdown_path": str(markdown),
                                    "markdown_sha256": hashlib.sha256(markdown.read_bytes()).hexdigest()}) + "\n")
    predictions = tmp_path / "predictions.jsonl"
    predictions.write_text(json.dumps(_row()) + "\n")
    return snapshot, predictions


def test_audit_and_publication_preserve_inputs_and_unresolved_sources(tmp_path) -> None:
    snapshot, predictions = _inputs(tmp_path)
    before = {path: path.read_bytes() for path in (snapshot, predictions)}
    report, rows, review = audit(snapshot, hashlib.sha256(before[snapshot]).hexdigest(), predictions,
                                 hashlib.sha256(before[predictions]).hexdigest(), 1, 1)
    assert report["classifications"] == {"source_chunk_unresolved": 1}
    assert report["grounding_regraded"] is False
    assert rows[0]["historical_grounding_status"] == "fail"
    assert rows[0]["new_grounding_status"] is None
    out = tmp_path / "result"
    publish(out, report, rows, review)
    assert {path: path.read_bytes() for path in before} == before
    assert json.loads((out / "row_checks.jsonl").read_text())["classification"] == "source_chunk_unresolved"
    with pytest.raises(FileExistsError):
        publish(out, report, rows, review)


def test_changed_source_and_wrong_count_abort_audit(tmp_path) -> None:
    snapshot, predictions = _inputs(tmp_path)
    snapshot_sha = hashlib.sha256(snapshot.read_bytes()).hexdigest()
    prediction_sha = hashlib.sha256(predictions.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="row count"):
        audit(snapshot, snapshot_sha, predictions, prediction_sha, 2, 1)
    (tmp_path / "full.md").write_text("changed")
    with pytest.raises(ValueError, match="Markdown SHA"):
        audit(snapshot, snapshot_sha, predictions, prediction_sha, 1, 1)


def test_symlink_output_cannot_replace_any_target(tmp_path) -> None:
    target = tmp_path / "kept"
    target.mkdir()
    out = tmp_path / "output"
    out.symlink_to(target, target_is_directory=True)
    with pytest.raises(FileExistsError):
        publish(out, {}, [], [])
    assert target.is_dir() and out.is_symlink()
