from __future__ import annotations

import csv
import hashlib
import json

import pytest

from backend.infrastructure.graph.kg_store import write_graph_files
from backend.infrastructure.graph.source_measurements import (
    SOURCE_MEASUREMENT_IDENTITY,
    SOURCE_MEASUREMENT_ONTOLOGY,
    SourceMeasurementGraphBuilder,
)
from backend.infrastructure.ingestion.llm_extraction.schemas import MaterialRecord


def fixture(tmp_path):
    from scripts import material_merge_review as cli
    source = tmp_path / "graph"
    registry = tmp_path / "registry.jsonl"
    model = tmp_path / "model"
    model.mkdir()
    (model / "config.json").write_text("{}")
    builder = SourceMeasurementGraphBuilder(graph_version="source-test")
    for paper, mention, formula in (("P1", "Sample A", None), ("P2", "NVP", "Na3V2(PO4)3")):
        builder.add_publication(paper, title=paper)
        builder.add_material_record(MaterialRecord(paper_id=paper, mention=mention, formula=formula, family="polyanion"))
        builder.add_source_measurement({
            "paper_id": paper, "material_mention": mention, "formula": formula,
            "property": "specific_capacity", "value": 130, "unit": "mAh/g",
            "evidence_quote": "It delivers 130 mAh/g.", "chunk_id": "c1",
            "grounding_status": "pass", "c_rate": 0.1,
        }, source_input_sha256="a" * 64, source_line_number=int(paper[1:]))
    write_graph_files(builder.graph, source)
    (source / "manifest.json").write_text(json.dumps({"ontology": SOURCE_MEASUREMENT_ONTOLOGY,
        "measurement_identity": SOURCE_MEASUREMENT_IDENTITY, "accepted_rows": 2,
        "quality_certified": False, "graph_version": "source-test"}))
    documents = []
    for paper in ("P1", "P2"):
        md = tmp_path / f"{paper}.md"
        md.write_text("Sample A is Na3V2(PO4)3. It delivers 130 mAh/g.")
        documents.append({"paper_id": paper, "md_path": str(md), "title": paper})
    registry.write_text("".join(json.dumps(r) + "\n" for r in documents))
    pack = tmp_path / "review"
    report = cli.prepare_merge_review(source, registry, model, pack, embed=lambda texts: [[1.0, 0.0] for _ in texts])
    return cli, source, registry, model, pack, report, builder.graph


def review_csv(pack, destination, **changes):
    with (pack / "review.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    rows[0].update(decision="accept", same_material="yes", reviewer="test reviewer",
        reviewed_at="2026-12-14T18:00:00+08:00", support_paper_id="P1",
        support_quote="Sample A is Na3V2(PO4)3.")
    rows[0].update(changes)
    with destination.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_prepare_has_blank_human_reviews_and_source_bindings(tmp_path):
    _, source, registry, _, pack, report, _ = fixture(tmp_path)
    assert report["quality_certified"] is False and report["human_review_performed"] is False
    assert report["candidate_count"] == report["eligible_count"] == report["required_review_count"] == 1
    assert report["embedding_backend"] == "injected"
    for name in ("manifest.json", "proposal.json", "materials.jsonl", "candidates.jsonl",
                 "vectors.npy", "source_documents.jsonl", "review.csv", "index.html"):
        assert (pack / name).is_file()
    with (pack / "review.csv").open(encoding="utf-8-sig", newline="") as f:
        row = next(csv.DictReader(f))
    for key in ("decision", "same_material", "reviewer", "reviewed_at", "support_quote", "support_paper_id"):
        assert row[key] == ""
    assert report["inputs"][str(registry)] == hashlib.sha256(registry.read_bytes()).hexdigest()
    assert str(source / "nodes.jsonl") in report["inputs"]


def test_apply_requires_authorization_before_reading_any_path(tmp_path):
    from scripts import material_merge_review as cli
    with pytest.raises(PermissionError):
        cli.apply_merge_review(tmp_path / "missing", tmp_path / "missing2", tmp_path / "missing3", tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_approved_fixture_preserves_measurement_identity_and_input_files(tmp_path):
    cli, source, _, _, pack, _, graph = fixture(tmp_path)
    before = {p: p.read_bytes() for p in source.iterdir()}
    reviews = tmp_path / "signed.csv"
    review_csv(pack, reviews)
    output = tmp_path / "merged"
    report = cli.apply_merge_review(source, pack, reviews, output, human_review_authorized=True)
    assert report["applied_merges"] == 1
    result = {r["id"]: {k: v for k, v in r.items() if k != "id"}
              for r in map(json.loads, (output / "nodes.jsonl").read_text().splitlines())}
    for key, node in graph.nodes.items():
        if node["_label"] != "Material":
            assert result[key] == node
    assert all(path.read_bytes() == data for path, data in before.items())
    assert (output / "merge_audit.jsonl").is_file()
    assert report["quality_certified"] is False and report["production_default_changed"] is False


@pytest.mark.parametrize("target", ["graph", "model", "vectors", "source"])
def test_changed_source_or_artifact_cannot_be_applied(tmp_path, target):
    cli, source, _, model, pack, _, _ = fixture(tmp_path)
    reviews = tmp_path / "signed.csv"
    review_csv(pack, reviews)
    changed = {"graph": source / "nodes.jsonl", "model": model / "config.json",
               "vectors": pack / "vectors.npy", "source": tmp_path / "P1.md"}[target]
    changed.write_bytes(changed.read_bytes() + b" ")
    with pytest.raises(ValueError, match="SHA|changed|binding"):
        cli.apply_merge_review(source, pack, reviews, tmp_path / "out", human_review_authorized=True)
    assert not (tmp_path / "out").exists()


def test_existing_output_or_input_subdirectory_is_not_overwritten(tmp_path):
    cli, source, registry, model, pack, _, _ = fixture(tmp_path)
    with pytest.raises(FileExistsError):
        cli.prepare_merge_review(source, registry, model, pack, embed=lambda _: [])
    with pytest.raises(ValueError, match="separate"):
        cli.prepare_merge_review(source, registry, model, source / "new", embed=lambda _: [])


@pytest.mark.parametrize("changes", [{"source_id": "changed"}, {"score": "0.0"},
    {"required_review": "no"}, {"support_quote": "absent quote"}])
def test_review_identity_and_quote_cannot_be_substituted(tmp_path, changes):
    cli, source, _, _, pack, _, _ = fixture(tmp_path)
    reviews = tmp_path / "signed.csv"
    review_csv(pack, reviews, **changes)
    with pytest.raises(ValueError):
        cli.apply_merge_review(source, pack, reviews, tmp_path / "out", human_review_authorized=True)
    assert not (tmp_path / "out").exists()
