from __future__ import annotations

import csv
import hashlib
import io
import json
import shutil
from pathlib import Path

import pytest

from backend.infrastructure.eval import figures
from backend.infrastructure.eval.figures import (
    FigureEvaluationError,
    evaluate_contract,
    run_evaluation,
)

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "r2b_offline"


def _read(root: Path, name: str) -> dict:
    return json.loads((root / f"{name}.json").read_text())


def _write(root: Path, name: str, value: dict) -> None:
    (root / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rehash(root: Path) -> None:
    contract = _read(root, "contract")
    for item in contract["inputs"].values():
        item["sha256"] = _sha(root / item["path"])
    _write(root, "contract", contract)


def _freeze(root: Path) -> None:
    """Freeze synthetic test mutations; production inputs are never edited."""
    corpus_sha = _sha(root / "candidates.json")
    qrels = _read(root, "qrels")
    qrels["candidate_corpus_sha256"] = corpus_sha
    _write(root, "qrels", qrels)
    pred = _read(root, "predictions")
    pred["gold_sha256"] = _sha(root / "gold.csv")
    _write(root, "predictions", pred)
    for name in ("clip_rankings", "vlm_rankings"):
        ranks = _read(root, name)
        ranks["candidate_corpus_sha256"] = corpus_sha
        ranks["qrels_sha256"] = _sha(root / "qrels.json")
        _write(root, name, ranks)
    _rehash(root)


@pytest.fixture
def frozen(tmp_path: Path) -> Path:
    root = tmp_path / "fixture"
    shutil.copytree(FIXTURE, root)
    return root


def _gold_rows(root: Path) -> tuple[list[str], list[dict]]:
    reader = csv.DictReader(io.StringIO((root / "gold.csv").read_text(encoding="utf-8-sig")))
    return list(reader.fieldnames or []), list(reader)


def _write_gold(root: Path, fields: list[str], rows: list[dict]) -> None:
    with (root / "gold.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    _freeze(root)


def test_full_gold_denominator_and_macro_recall_include_missing_outputs(frozen: Path) -> None:
    report = evaluate_contract(frozen / "contract.json")
    score = report["classification"]
    assert score["n_gold"] == 3 and score["n_predicted"] == 2 and score["correct"] == 1
    assert score["accuracy"] == pytest.approx(1 / 3)
    assert score["coverage"] == pytest.approx(2 / 3)
    assert score["present_only_accuracy"] == 0.5 and score["missing_predictions"] == 1
    assert score["confusion"] == {"gcd->cv": 1, "sem-><missing>": 1}
    assert report["retrieval"]["clip"]["macro_recall_at_5"] == 0.25
    assert report["retrieval"]["vlm"]["macro_recall_at_5"] == 0.5
    assert report["retrieval"]["clip"]["output_coverage"] == 0.5
    assert report["retrieval"]["vlm"]["output_coverage"] == 1
    assert report["retrieval"]["vlm"]["nonempty_output_coverage"] == 0.5
    assert report["retrieval"]["clip"]["per_query"][0]["n_relevant"] == 2
    assert report["retrieval"]["clip"]["per_query"][0]["n_relevant_retrieved"] == 1
    assert report["retrieval"]["clip"]["per_query"][1]["ranking_provided"] is False
    assert report["retrieval"]["clip"]["per_query"][1]["n_relevant"] == 1
    assert report["scope"] == "synthetic_fixture" and report["quality_certified"] is False
    assert report["plan_acceptance_claimed"] is False and report["scale"]["custom_scale"] is True


def test_cross_paper_same_figure_id_is_unambiguous_and_hashes_include_bom(frozen: Path) -> None:
    report = evaluate_contract(frozen / "contract.json")
    rows = report["classification"]["per_figure"]
    assert rows[0]["figure_id"] == rows[1]["figure_id"] == "Fig. 1"
    assert rows[0]["paper_id"] != rows[1]["paper_id"]
    assert (frozen / "gold.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    for name, item in report["inputs"].items():
        assert item["sha256"] == _sha(Path(item["path"])), name
    assert report["contract"]["sha256"] == _sha(frozen / "contract.json")


def test_empty_outputs_keep_all_denominators(frozen: Path) -> None:
    for name, field in (("predictions", "predictions"), ("clip_rankings", "rankings"), ("vlm_rankings", "rankings")):
        doc = _read(frozen, name)
        doc[field] = []
        _write(frozen, name, doc)
    _freeze(frozen)
    report = evaluate_contract(frozen / "contract.json")
    assert report["classification"]["accuracy"] == 0
    assert report["classification"]["present_only_accuracy"] is None
    for scores in report["retrieval"].values():
        assert scores["n_queries"] == 2 and scores["macro_recall_at_5"] == 0
        assert scores["output_coverage"] == scores["nonempty_output_coverage"] == 0


@pytest.mark.parametrize("field,value", [
    ("scope", "fixture"), ("scope", None), ("schema_version", "future"),
    ("expected_figures", True), ("expected_figures", 3.0), ("expected_figures", 0),
    ("expected_queries", -1), ("expected_queries", "2"), ("unexpected", "field"),
])
def test_invalid_contract_fields(frozen: Path, field: str, value: object) -> None:
    doc = _read(frozen, "contract")
    doc[field] = value
    _write(frozen, "contract", doc)
    with pytest.raises(FigureEvaluationError):
        evaluate_contract(frozen / "contract.json")


def test_default_size_is_100_figures_10_queries_and_custom_size_is_explicit(frozen: Path) -> None:
    doc = _read(frozen, "contract")
    del doc["expected_figures"]
    del doc["expected_queries"]
    _write(frozen, "contract", doc)
    with pytest.raises(FigureEvaluationError, match="gold 3/100, queries 2/10"):
        evaluate_contract(frozen / "contract.json")


def test_default_standard_size_is_accepted_but_fixture_never_claims_plan_acceptance(frozen: Path) -> None:
    candidates = _read(frozen, "candidates")
    for index in range(5, 101):
        candidates["figures"].append({
            "sample_id": f"F{index:03d}", "paper_id": f"P{index:03d}",
            "figure_id": "Fig. 1", "image_sha256": hashlib.sha256(f"synthetic-{index}".encode()).hexdigest(),
        })
    _write(frozen, "candidates", candidates)
    fields, rows = _gold_rows(frozen)
    rows += [row | {"human_type": "xrd", "annotator": "synthetic-fixture-author", "width": "128", "height": "128"}
             for row in candidates["figures"][3:]]
    _write_gold(frozen, fields, rows)
    qrels = _read(frozen, "qrels")
    qrels["queries"] += [
        {"query_id": f"Q{index:03d}", "query": "Synthetic size-only query", "relevant_ids": ["F001"],
         "annotator": "synthetic-fixture-author"} for index in range(3, 11)
    ]
    _write(frozen, "qrels", qrels)
    _freeze(frozen)
    contract = _read(frozen, "contract")
    del contract["expected_figures"]
    del contract["expected_queries"]
    _write(frozen, "contract", contract)
    report = evaluate_contract(frozen / "contract.json")
    assert report["scale"]["actual_gold_figures"] == 100
    assert report["scale"]["actual_queries"] == 10
    assert report["scale"]["standard_100_figures_10_queries"] is True
    assert report["scale"]["custom_scale"] is False
    assert report["quality_certified"] is report["plan_acceptance_claimed"] is False


@pytest.mark.parametrize("field,value", [
    ("human_type", ""), ("human_type", "unknown"), ("human_type", "banana"),
    ("human_type", " cv"), ("annotator", ""), ("annotator", "pending"),
    ("image_sha256", "f" * 64), ("paper_id", "P-other"), ("figure_id", "Fig. 999"),
    ("sample_id", "F999"), ("width", "NaN"), ("height", "-1"), ("width", "1.5"),
])
def test_gold_must_be_complete_reviewed_and_source_bound(frozen: Path, field: str, value: str) -> None:
    fields, rows = _gold_rows(frozen)
    rows[0][field] = value
    _write_gold(frozen, fields, rows)
    with pytest.raises(FigureEvaluationError):
        evaluate_contract(frozen / "contract.json")


def test_gold_duplicate_ids_and_headers_rejected(frozen: Path) -> None:
    fields, rows = _gold_rows(frozen)
    _write_gold(frozen, fields, [*rows, rows[0]])
    with pytest.raises(FigureEvaluationError, match="duplicate ID"):
        evaluate_contract(frozen / "contract.json")
    (frozen / "gold.csv").write_text("sample_id,sample_id\nF1,F1\n")
    _freeze(frozen)
    with pytest.raises(FigureEvaluationError, match="duplicate CSV headers"):
        evaluate_contract(frozen / "contract.json")


@pytest.mark.parametrize("raw", ["sample_id,annotator\nF1\n", "sample_id,annotator\nF1,test,extra\n", "\xff"])
def test_malformed_gold_is_rejected(frozen: Path, raw: str) -> None:
    (frozen / "gold.csv").write_bytes(raw.encode("latin1"))
    _freeze(frozen)
    with pytest.raises(FigureEvaluationError):
        evaluate_contract(frozen / "contract.json")


@pytest.mark.parametrize("extra_cell", [False, True])
def test_valid_csv_headers_do_not_hide_missing_or_extra_cells(frozen: Path, extra_cell: bool) -> None:
    fields, _rows = _gold_rows(frozen)
    raw = (frozen / "gold.csv").read_text(encoding="utf-8-sig").splitlines()
    cells = next(csv.reader([raw[1]]))
    cells = [*cells, "extra"] if extra_cell else cells[:-1]
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(fields)
    writer.writerow(cells)
    (frozen / "gold.csv").write_text(output.getvalue(), encoding="utf-8-sig")
    _freeze(frozen)
    with pytest.raises(FigureEvaluationError, match="wrong number of CSV cells"):
        evaluate_contract(frozen / "contract.json")


@pytest.mark.parametrize("name,operation", [
    ("candidates", "duplicate"), ("candidates", "duplicate_source"), ("candidates", "unknown_field"),
    ("predictions", "duplicate"), ("predictions", "outside_gold"), ("predictions", "empty_type"),
    ("predictions", "illegal_type"), ("predictions", "wrong_sha"), ("predictions", "unknown_field"),
    ("qrels", "duplicate"), ("qrels", "no_relevant"), ("qrels", "duplicate_relevant"),
    ("qrels", "unknown_relevant"), ("qrels", "missing_annotator"), ("qrels", "unknown_field"),
    ("clip_rankings", "duplicate"), ("clip_rankings", "duplicate_figure"),
    ("clip_rankings", "unknown_query"), ("vlm_rankings", "unknown_figure"),
    ("vlm_rankings", "too_long"), ("vlm_rankings", "unknown_field"),
])
def test_duplicate_out_of_range_and_malformed_artifacts_rejected(frozen: Path, name: str, operation: str) -> None:
    doc = _read(frozen, name)
    field = {"candidates": "figures", "predictions": "predictions", "qrels": "queries"}.get(name, "rankings")
    row = doc[field][0]
    if operation == "duplicate":
        doc[field].append(row.copy())
    elif operation == "duplicate_source":
        doc[field][1].update(paper_id=row["paper_id"], figure_id=row["figure_id"])
    elif operation == "unknown_field":
        row["unexpected"] = 42
    elif operation == "outside_gold":
        row["sample_id"] = "F004"
    elif operation == "empty_type":
        row["figure_type"] = ""
    elif operation == "illegal_type":
        row["figure_type"] = "unknown"
    elif operation == "wrong_sha":
        row["image_sha256"] = "f" * 64
    elif operation == "no_relevant":
        row["relevant_ids"] = []
    elif operation == "duplicate_relevant":
        row["relevant_ids"] = ["F001", "F001"]
    elif operation == "unknown_relevant":
        row["relevant_ids"] = ["F999"]
    elif operation == "missing_annotator":
        row["annotator"] = ""
    elif operation == "duplicate_figure":
        row["figure_ids"] = ["F001", "F001"]
    elif operation == "unknown_query":
        row["query_id"] = "Q999"
    elif operation == "unknown_figure":
        row["figure_ids"] = ["F999"]
    elif operation == "too_long":
        row["figure_ids"] = ["F001"] * 6
    _write(frozen, name, doc)
    _freeze(frozen)
    with pytest.raises(FigureEvaluationError):
        evaluate_contract(frozen / "contract.json")


@pytest.mark.parametrize("name,field", [
    ("predictions", "gold_sha256"), ("qrels", "candidate_corpus_sha256"),
    ("clip_rankings", "candidate_corpus_sha256"), ("vlm_rankings", "qrels_sha256"),
    ("clip_rankings", "method_id"), ("vlm_rankings", "model_id"),
])
def test_cross_input_hashes_and_method_ids_must_match(frozen: Path, name: str, field: str) -> None:
    doc = _read(frozen, name)
    doc[field] = "f" * 64 if field.endswith("sha256") else "different-method"
    _write(frozen, name, doc)
    _rehash(frozen)
    with pytest.raises(FigureEvaluationError):
        evaluate_contract(frozen / "contract.json")


@pytest.mark.parametrize("fragment", [
    '"expected_figures":3,"expected_figures":3',
    '"expected_figures":NaN', '"expected_figures":Infinity', '"expected_figures":-Infinity',
    '"expected_figures":1e999',
])
def test_duplicate_json_keys_and_nonfinite_numbers_rejected(frozen: Path, fragment: str) -> None:
    path = frozen / "contract.json"
    doc = _read(frozen, "contract")
    path.write_text(json.dumps(doc, separators=(",", ":")).replace('"expected_figures":3', fragment))
    with pytest.raises(FigureEvaluationError):
        evaluate_contract(path)


def test_duplicate_nested_keys_and_malformed_json_rejected(frozen: Path) -> None:
    path = frozen / "vlm_rankings.json"
    path.write_text(path.read_text().replace('"rankings":', '"rankings":[],"rankings":', 1))
    _rehash(frozen)
    with pytest.raises(FigureEvaluationError, match="duplicate ID"):
        evaluate_contract(frozen / "contract.json")
    path.write_text('{"rankings":[')
    _rehash(frozen)
    with pytest.raises(FigureEvaluationError, match="invalid UTF-8 JSON"):
        evaluate_contract(frozen / "contract.json")


@pytest.mark.parametrize("character", ["\u007f", "\u0085", "\u009f", "\ud800"])
def test_control_and_surrogate_characters_rejected(frozen: Path, character: str) -> None:
    doc = _read(frozen, "contract")
    doc["methods"]["classification"]["method_id"] = f"fixture-{character}classification"
    _write(frozen, "contract", doc)
    with pytest.raises(FigureEvaluationError, match="expected a nonempty, trimmed string"):
        evaluate_contract(frozen / "contract.json")


def test_legal_chinese_and_scientific_text_remains_supported(frozen: Path) -> None:
    qrels = _read(frozen, "qrels")
    qrels["queries"][0]["query"] = "在 0.1 C、25 °C 时，α-Na₀.₇MnO₂ 的循环曲线？"
    _write(frozen, "qrels", qrels)
    _freeze(frozen)
    report = evaluate_contract(frozen / "contract.json")
    assert report["retrieval"]["clip"]["n_queries"] == 2
    assert report["inputs"]["qrels"]["sha256"] == _sha(frozen / "qrels.json")


@pytest.mark.parametrize("raw,error", [
    ("[" * 1100 + "0" + "]" * 1100, r"contract: (?:invalid UTF-8 JSON|expected an object)"),
    ('{"oversized":' + "1" * 5000 + "}", "contract: invalid UTF-8 JSON"),
], ids=["excessive-nesting", "oversized-integer"])
def test_oversized_integer_and_excessive_nesting_are_input_errors(
    frozen: Path, raw: str, error: str,
) -> None:
    """Keep decoder-dependent nesting failures distinct from contract rejection.

    Python 3.13 can decode this nested list; the object contract then rejects it.
    Other runtimes can reject its depth during decoding. Both must surface as
    FigureEvaluationError, without requiring the decoder to raise RecursionError.
    """
    (frozen / "contract.json").write_text(raw)
    with pytest.raises(FigureEvaluationError, match=error):
        evaluate_contract(frozen / "contract.json")


@pytest.mark.parametrize("change", ["scope_only", "qrels_pending", "qrels_incomplete", "reviewer_missing"])
def test_real_scope_cannot_bypass_human_review_contract(frozen: Path, change: str) -> None:
    doc = _read(frozen, "contract")
    doc["scope"] = "human_reviewed"
    if change != "scope_only":
        for field in ("gold_review", "qrels_review"):
            doc[field]["status"] = "human_reviewed_complete"
    if change == "qrels_pending":
        doc["qrels_review"]["status"] = "pending"
    elif change == "qrels_incomplete":
        doc["qrels_review"]["complete_for_frozen_corpus"] = False
    elif change == "reviewer_missing":
        doc["gold_review"]["reviewer"] = ""
    _write(frozen, "contract", doc)
    with pytest.raises(FigureEvaluationError):
        evaluate_contract(frozen / "contract.json")


def test_tampered_input_sha_rejected(frozen: Path) -> None:
    path = frozen / "gold.csv"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(FigureEvaluationError, match="SHA256 mismatch"):
        evaluate_contract(frozen / "contract.json")


def test_atomic_reports_and_no_input_mutation(frozen: Path, tmp_path: Path) -> None:
    before = {path.name: path.read_bytes() for path in frozen.iterdir() if path.is_file()}
    output = tmp_path / "new-output"
    report = run_evaluation(frozen / "contract.json", output)
    assert {path.name for path in output.iterdir()} == {"report.json", "summary.md"}
    assert json.loads((output / "report.json").read_text()) == report
    assert "quality_certified=false" in (output / "summary.md").read_text()
    assert before == {path.name: path.read_bytes() for path in frozen.iterdir() if path.is_file()}
    with pytest.raises(FigureEvaluationError, match="output already exists"):
        run_evaluation(frozen / "contract.json", output)


def test_all_inputs_validated_before_output_is_created(frozen: Path, tmp_path: Path) -> None:
    doc = _read(frozen, "vlm_rankings")
    doc["rankings"][-1]["figure_ids"] = ["unknown"]
    _write(frozen, "vlm_rankings", doc)
    _rehash(frozen)
    output = tmp_path / "new-parent" / "result"
    with pytest.raises(FigureEvaluationError):
        run_evaluation(frozen / "contract.json", output)
    assert not output.parent.exists()


@pytest.mark.parametrize("kind", ["file", "empty_directory", "symlink", "broken_symlink"])
def test_existing_output_is_never_overwritten(frozen: Path, tmp_path: Path, kind: str) -> None:
    output = tmp_path / "occupied"
    if kind == "file":
        output.write_text("keep")
    elif kind == "empty_directory":
        output.mkdir()
    else:
        output.symlink_to(frozen if kind == "symlink" else tmp_path / "missing", target_is_directory=True)
    with pytest.raises(FigureEvaluationError, match="output already exists"):
        run_evaluation(frozen / "contract.json", output)
    assert output.is_symlink() or output.exists()


def test_failed_staging_leaves_no_report(frozen: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_report: dict) -> str:
        raise OSError("synthetic staging failure")

    monkeypatch.setattr(figures, "markdown_summary", fail)
    output = tmp_path / "failed"
    with pytest.raises(OSError, match="synthetic staging failure"):
        run_evaluation(frozen / "contract.json", output)
    assert not output.exists() and not list(tmp_path.glob(".failed.staging-*"))


def test_target_occupied_during_publish_is_not_replaced(frozen: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original = figures._rename_new_directory

    def occupied(source: Path, target: Path) -> None:
        target.mkdir()
        original(source, target)

    monkeypatch.setattr(figures, "_rename_new_directory", occupied)
    output = tmp_path / "raced"
    with pytest.raises(FileExistsError):
        run_evaluation(frozen / "contract.json", output)
    assert output.is_dir() and not list(output.iterdir())
    assert not list(tmp_path.glob(".raced.staging-*"))
