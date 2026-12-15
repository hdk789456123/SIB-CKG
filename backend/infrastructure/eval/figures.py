"""Strict, model-free scoring of frozen R2b figure evaluation artifacts.

Only stdlib dependencies are used: loading this module cannot load a model or client.
The input contract is documented in docs/thesis_planning/2026-12-13-r2b-offline-eval-contract.md.
"""

from __future__ import annotations

import csv
import ctypes
import hashlib
import io
import json
import math
import os
import re
import sys
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "r2b-offline-v1"
# Kept explicit so evaluation does not import the ingestion/model pipeline.
FIGURE_TYPES = (
    "xrd", "gcd", "cv", "eis", "rate", "cycling", "sem", "tem", "xps", "xas",
    "schematic", "dsc_tga", "other",
)
INPUT_NAMES = ("gold", "candidates", "predictions", "qrels", "clip_rankings", "vlm_rankings")
GOLD_REQUIRED = {"sample_id", "paper_id", "figure_id", "image_sha256", "human_type", "annotator"}
GOLD_OPTIONAL = {
    "image_path", "caption", "family", "paper_title", "md_path", "width", "height", "notes",
}
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_UNKNOWN = {"unknown", "pending", "unreviewed", "none", "n/a", "na", "?"}


class FigureEvaluationError(ValueError):
    """An input does not satisfy the frozen offline evaluation contract."""


def _fail(message: str) -> Any:
    raise FigureEvaluationError(message)


def _object(value: Any, fields: set[str], where: str, *, optional: set[str] | None = None) -> dict:
    if not isinstance(value, dict):
        _fail(f"{where}: expected an object")
    missing = fields - value.keys()
    extra = value.keys() - fields - (optional or set())
    if missing or extra:
        _fail(f"{where}: missing fields {sorted(missing)}, unknown fields {sorted(extra)}")
    return value


def _text(value: Any, where: str) -> str:
    if (
        not isinstance(value, str) or not value.strip() or value != value.strip()
        or any(unicodedata.category(char) in {"Cc", "Cs"} for char in value)
        or value.casefold() in _UNKNOWN
    ):
        _fail(f"{where}: expected a nonempty, trimmed string without unknown markers")
    return value


def _sha(value: Any, where: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        _fail(f"{where}: expected lowercase SHA256 (64 hex characters)")
    return value


def _positive_int(value: Any, where: str) -> int:
    if type(value) is not int or value <= 0:
        _fail(f"{where}: expected a positive integer")
    return value


def _list(value: Any, where: str, *, nonempty: bool = False) -> list:
    if not isinstance(value, list) or (nonempty and not value):
        _fail(f"{where}: expected {'a nonempty' if nonempty else 'an'} array")
    return value


def _type(value: Any, where: str) -> str:
    if not isinstance(value, str) or value not in FIGURE_TYPES:
        _fail(f"{where}: invalid figure type; expected one of {FIGURE_TYPES}")
    return value


def _unique_insert(mapping: dict, key: Any, value: Any, where: str) -> None:
    if key in mapping:
        _fail(f"{where}: duplicate ID {key!r}")
    mapping[key] = value


def _pairs(pairs: list[tuple[str, Any]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        _unique_insert(result, key, value, "JSON object key")
    return result


def _float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        _fail(f"JSON: non-finite number {value!r}")
    return number


def _load_json(raw: bytes, where: str) -> Any:
    try:
        return json.loads(
            raw.decode("utf-8-sig"), object_pairs_hook=_pairs, parse_float=_float,
            parse_constant=lambda value: _fail(f"{where}: illegal numeric constant {value}"),
        )
    except FigureEvaluationError:
        raise
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise FigureEvaluationError(f"{where}: invalid UTF-8 JSON: {exc}") from exc


def _document(raw: bytes, fields: set[str], where: str) -> dict:
    document = _object(_load_json(raw, where), fields | {"schema_version"}, where)
    if document["schema_version"] != SCHEMA_VERSION:
        _fail(f"{where}: schema_version must be {SCHEMA_VERSION!r}")
    return document


def _review(value: Any, scope: str, where: str, *, qrels: bool = False) -> dict:
    fields = {"status", "reviewer"} | ({"complete_for_frozen_corpus"} if qrels else set())
    review = _object(value, fields, where)
    status = "synthetic_fixture" if scope == "synthetic_fixture" else "human_reviewed_complete"
    if review["status"] != status:
        _fail(f"{where}: status must be {status!r} for scope {scope!r}")
    _text(review["reviewer"], f"{where}.reviewer")
    if qrels and review["complete_for_frozen_corpus"] is not True:
        _fail(f"{where}: complete_for_frozen_corpus must be true")
    return review


def _methods(value: Any) -> dict:
    methods = _object(value, {"classification", "clip", "vlm"}, "methods")
    for name, method in methods.items():
        _object(method, {"method_id", "model_id"}, f"methods.{name}")
        for field, item in method.items():
            _text(item, f"methods.{name}.{field}")
    return methods


def _candidates(raw: bytes) -> dict[str, dict]:
    document = _document(raw, {"figures"}, "candidates")
    result: dict[str, dict] = {}
    source_ids: dict[tuple[str, str], str] = {}
    for index, item in enumerate(_list(document["figures"], "candidates.figures", nonempty=True)):
        where = f"candidates.figures[{index}]"
        row = _object(item, {"sample_id", "paper_id", "figure_id", "image_sha256"}, where)
        for field in ("sample_id", "paper_id", "figure_id"):
            _text(row[field], f"{where}.{field}")
        _sha(row["image_sha256"], f"{where}.image_sha256")
        _unique_insert(result, row["sample_id"], row, where)
        _unique_insert(source_ids, (row["paper_id"], row["figure_id"]), row["sample_id"], where)
    return result


def _gold(raw: bytes, candidates: dict[str, dict]) -> dict[str, dict]:
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        headers = reader.fieldnames
        if not headers or len(headers) != len(set(headers)):
            _fail("gold: missing or duplicate CSV headers")
        if GOLD_REQUIRED - set(headers) or set(headers) - GOLD_REQUIRED - GOLD_OPTIONAL:
            _fail("gold: requires known annotation-sheet headers including sample_id and annotator")
        result: dict[str, dict] = {}
        for index, row in enumerate(reader, start=2):
            where = f"gold CSV row {index}"
            if None in row or any(value is None for value in row.values()):
                _fail(f"{where}: wrong number of CSV cells")
            for field in ("sample_id", "paper_id", "figure_id", "annotator"):
                _text(row[field], f"{where}.{field}")
            _sha(row["image_sha256"], f"{where}.image_sha256")
            _type(row["human_type"], f"{where}.human_type")
            for field in ("width", "height"):
                if row.get(field, "") and (
                    not row[field].isascii() or not row[field].isdigit()
                    or not any(character != "0" for character in row[field])
                ):
                    _fail(f"{where}.{field}: expected an empty cell or positive integer")
            sample_id = row["sample_id"]
            if sample_id not in candidates:
                _fail(f"{where}: unknown sample_id {sample_id!r}")
            for field in ("paper_id", "figure_id", "image_sha256"):
                if row[field] != candidates[sample_id][field]:
                    _fail(f"{where}: {field} differs from frozen candidate {sample_id!r}")
            _unique_insert(result, sample_id, row, where)
    except (UnicodeError, csv.Error) as exc:
        raise FigureEvaluationError(f"gold: invalid UTF-8 CSV: {exc}") from exc
    if not result:
        _fail("gold: no reviewed labels")
    return result


def _method_document(raw: bytes, fields: set[str], where: str, method: dict) -> dict:
    document = _document(raw, fields | {"method_id", "model_id"}, where)
    for field in ("method_id", "model_id"):
        if document[field] != method[field]:
            _fail(f"{where}.{field}: differs from contract method identifier")
    return document


def _bound_hash(document: dict, field: str, expected: str, where: str) -> None:
    if _sha(document[field], f"{where}.{field}") != expected:
        _fail(f"{where}.{field}: differs from the frozen input SHA256")


def _predictions(raw: bytes, gold: dict, method: dict, gold_sha: str) -> dict[str, str]:
    document = _method_document(raw, {"gold_sha256", "predictions"}, "predictions", method)
    _bound_hash(document, "gold_sha256", gold_sha, "predictions")
    result: dict[str, str] = {}
    for index, item in enumerate(_list(document["predictions"], "predictions.predictions")):
        where = f"predictions[{index}]"
        row = _object(item, {"sample_id", "image_sha256", "figure_type"}, where)
        sample_id = _text(row["sample_id"], f"{where}.sample_id")
        if sample_id not in gold:
            _fail(f"{where}: prediction outside gold: {sample_id!r}")
        _bound_hash(row, "image_sha256", gold[sample_id]["image_sha256"], where)
        _unique_insert(result, sample_id, _type(row["figure_type"], where), where)
    return result


def _qrels(raw: bytes, candidates: dict, corpus_sha: str) -> dict[str, dict]:
    document = _document(raw, {"candidate_corpus_sha256", "queries"}, "qrels")
    _bound_hash(document, "candidate_corpus_sha256", corpus_sha, "qrels")
    result: dict[str, dict] = {}
    for index, item in enumerate(_list(document["queries"], "qrels.queries", nonempty=True)):
        where = f"qrels.queries[{index}]"
        row = _object(item, {"query_id", "query", "relevant_ids", "annotator"}, where)
        for field in ("query_id", "query", "annotator"):
            _text(row[field], f"{where}.{field}")
        relevant: dict[str, bool] = {}
        for value in _list(row["relevant_ids"], f"{where}.relevant_ids", nonempty=True):
            figure_id = _text(value, f"{where}.relevant_ids")
            if figure_id not in candidates:
                _fail(f"{where}: relevant figure outside frozen corpus: {figure_id!r}")
            _unique_insert(relevant, figure_id, True, where)
        _unique_insert(result, row["query_id"], row, where)
    return result


def _rankings(raw: bytes, candidates: dict, qrels: dict, method: dict, hashes: dict, name: str) -> dict:
    document = _method_document(
        raw, {"candidate_corpus_sha256", "qrels_sha256", "rankings"}, name, method,
    )
    _bound_hash(document, "candidate_corpus_sha256", hashes["candidates"], name)
    _bound_hash(document, "qrels_sha256", hashes["qrels"], name)
    result: dict[str, list[str]] = {}
    for index, item in enumerate(_list(document["rankings"], f"{name}.rankings")):
        where = f"{name}.rankings[{index}]"
        row = _object(item, {"query_id", "figure_ids"}, where)
        query_id = _text(row["query_id"], f"{where}.query_id")
        if query_id not in qrels:
            _fail(f"{where}: unknown query {query_id!r}")
        figures = _list(row["figure_ids"], f"{where}.figure_ids")
        if len(figures) > 5:
            _fail(f"{where}: accepts at most 5 ranked figures; freeze top-5 explicitly")
        seen: dict[str, bool] = {}
        for figure in figures:
            figure_id = _text(figure, f"{where}.figure_ids")
            if figure_id not in candidates:
                _fail(f"{where}: unknown figure {figure_id!r}")
            _unique_insert(seen, figure_id, True, where)
        _unique_insert(result, query_id, figures, where)
    return result


def _classification(gold: dict, predicted: dict) -> dict:
    correct = sum(predicted.get(key) == row["human_type"] for key, row in gold.items())
    n, present = len(gold), len(predicted)
    confusion = Counter(
        (row["human_type"], predicted.get(key, "<missing>"))
        for key, row in gold.items() if predicted.get(key) != row["human_type"]
    )
    return {
        "n_gold": n, "n_predicted": present, "correct": correct,
        "missing_predictions": n - present, "accuracy": correct / n,
        "coverage": present / n, "present_only_accuracy": correct / present if present else None,
        "confusion": {f"{g}->{p}": count for (g, p), count in sorted(confusion.items())},
        "per_figure": [
            {"sample_id": key, "paper_id": row["paper_id"], "figure_id": row["figure_id"],
             "image_sha256": row["image_sha256"], "gold_type": row["human_type"],
             "predicted_type": predicted.get(key), "correct": predicted.get(key) == row["human_type"]}
            for key, row in gold.items()
        ],
    }


def _retrieval(qrels: dict, rankings: dict) -> dict:
    rows = []
    for query_id, query in qrels.items():
        figures = rankings.get(query_id, [])
        relevant = query["relevant_ids"]
        hits = len(set(figures) & set(relevant))
        rows.append({
            "query_id": query_id, "ranking_provided": query_id in rankings,
            "n_relevant": len(relevant), "n_relevant_retrieved": hits,
            "n_retrieved": len(figures), "recall_at_5": hits / len(relevant),
            "figure_ids": figures, "relevant_ids": relevant,
        })
    n = len(rows)
    return {
        "k": 5, "n_queries": n, "n_rankings_provided": len(rankings),
        "n_nonempty_rankings": sum(bool(row["figure_ids"]) for row in rows),
        "output_coverage": len(rankings) / n,
        "nonempty_output_coverage": sum(bool(row["figure_ids"]) for row in rows) / n,
        "macro_recall_at_5": sum(row["recall_at_5"] for row in rows) / n,
        "per_query": rows,
    }


def evaluate_contract(contract_path: Path) -> dict:
    """Validate byte snapshots of every input, then compute full-denominator metrics."""
    contract_path = contract_path.resolve(strict=True)
    contract_raw = contract_path.read_bytes()
    contract = _object(
        _load_json(contract_raw, "contract"),
        {"schema_version", "scope", "gold_review", "qrels_review", "methods", "inputs"},
        "contract", optional={"expected_figures", "expected_queries"},
    )
    if contract["schema_version"] != SCHEMA_VERSION:
        _fail(f"contract: schema_version must be {SCHEMA_VERSION!r}")
    scope = contract["scope"]
    if scope not in ("synthetic_fixture", "human_reviewed"):
        _fail("contract: scope must be synthetic_fixture or human_reviewed")
    _review(contract["gold_review"], scope, "gold_review")
    _review(contract["qrels_review"], scope, "qrels_review", qrels=True)
    methods = _methods(contract["methods"])
    expected_figures = _positive_int(contract.get("expected_figures", 100), "expected_figures")
    expected_queries = _positive_int(contract.get("expected_queries", 10), "expected_queries")
    descriptors = _object(contract["inputs"], set(INPUT_NAMES), "inputs")
    raws, hashes, provenance = {}, {}, {}
    for name in INPUT_NAMES:
        descriptor = _object(descriptors[name], {"path", "sha256"}, f"inputs.{name}")
        path = Path(_text(descriptor["path"], f"inputs.{name}.path"))
        expected_hash = _sha(descriptor["sha256"], f"inputs.{name}.sha256")
        path = (contract_path.parent / path).resolve(strict=True)
        raw = path.read_bytes()
        actual_hash = hashlib.sha256(raw).hexdigest()
        if actual_hash != expected_hash:
            _fail(f"inputs.{name}: SHA256 mismatch")
        raws[name], hashes[name] = raw, actual_hash
        provenance[name] = {"path": str(path), "sha256": actual_hash}
    candidates = _candidates(raws["candidates"])
    gold = _gold(raws["gold"], candidates)
    predicted = _predictions(raws["predictions"], gold, methods["classification"], hashes["gold"])
    qrels = _qrels(raws["qrels"], candidates, hashes["candidates"])
    if len(gold) != expected_figures or len(qrels) != expected_queries:
        _fail(
            f"contract size mismatch: gold {len(gold)}/{expected_figures}, "
            f"queries {len(qrels)}/{expected_queries}; declare custom sizes explicitly"
        )
    rankings = {
        name: _rankings(raws[f"{name}_rankings"], candidates, qrels, methods[name], hashes, name)
        for name in ("clip", "vlm")
    }
    return {
        "schema_version": SCHEMA_VERSION, "scope": scope, "quality_certified": False,
        "plan_acceptance_claimed": False, "execution": "offline_fixed_artifacts_only",
        "model_calls": 0, "training_performed": False, "test_result_tuning_performed": False,
        "contract": {"path": str(contract_path), "sha256": hashlib.sha256(contract_raw).hexdigest()},
        "inputs": provenance, "methods": methods,
        "review_declarations": {"gold": contract["gold_review"], "qrels": contract["qrels_review"]},
        "scale": {
            "expected_gold_figures": expected_figures, "actual_gold_figures": len(gold),
            "expected_queries": expected_queries, "actual_queries": len(qrels),
            "candidate_figures": len(candidates),
            "standard_100_figures_10_queries": expected_figures == 100 and expected_queries == 10,
            "custom_scale": expected_figures != 100 or expected_queries != 10,
        },
        "classification": _classification(gold, predicted),
        "retrieval": {name: _retrieval(qrels, rows) for name, rows in rankings.items()},
        "limits": [
            "Synthetic fixtures are software checks, not real R2b experiments.",
            "Review declarations are supplied input claims; semantic quality is not certified.",
            "No model, API, training, index, teacher cache or ledger is read or changed.",
        ],
    }


def _md(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def markdown_summary(report: dict) -> str:
    classification, scale = report["classification"], report["scale"]
    lines = [
        "# R2b frozen offline evaluation", "",
        f"Scope: **{report['scope']}**. quality_certified=false; plan_acceptance_claimed=false.",
        "Synthetic fixtures do not represent a real experiment. Input review claims do not certify semantic quality.",
        f"Scale: {scale['actual_gold_figures']} gold figures; {scale['actual_queries']} queries; "
        f"{scale['candidate_figures']} frozen candidates. custom_scale={str(scale['custom_scale']).lower()}.",
        "Default plan scale: 100 figures / 10 queries. Custom scale does not establish plan acceptance.",
        "", "| Classification | Value |", "|---|---:|",
        f"| Correct / all gold | {classification['correct']} / {classification['n_gold']} |",
        f"| Accuracy (all gold) | {classification['accuracy']:.6f} |",
        f"| Prediction coverage | {classification['coverage']:.6f} |",
        f"| Present-only accuracy | {classification['present_only_accuracy']} |",
        "", "Missing predictions count as incorrect; missing rankings count as zero recall.",
        "Recall@5 = relevant figures retrieved / all relevant figures for that query, macro averaged over all queries.",
    ]
    for name, scores in report["retrieval"].items():
        lines += [
            "", f"## {name.upper()}", "",
            f"Method: {_md(report['methods'][name]['method_id'])}; model: {_md(report['methods'][name]['model_id'])}.",
            f"Macro Recall@5: {scores['macro_recall_at_5']:.6f}; output coverage: {scores['output_coverage']:.6f}; "
            f"nonempty output coverage: {scores['nonempty_output_coverage']:.6f}.", "",
            "| Query | Ranking supplied | Hits / all relevant | Returned | Recall@5 |", "|---|---|---:|---:|---:|",
        ]
        lines += [
            f"| {_md(row['query_id'])} | {row['ranking_provided']} | {row['n_relevant_retrieved']} / "
            f"{row['n_relevant']} | {row['n_retrieved']} | {row['recall_at_5']:.6f} |"
            for row in scores["per_query"]
        ]
    lines += ["", "## Input bindings", "", "| Input | SHA256 |", "|---|---|"]
    lines += [f"| {_md(name)} | `{item['sha256']}` |" for name, item in {"contract": report["contract"], **report["inputs"]}.items()]
    lines += ["", "No model execution, training or tuning is performed by this entry point.", ""]
    return "\n".join(lines)


def _rename_new_directory(source: Path, target: Path) -> None:
    """Atomically publish without replacing even an empty directory or symlink."""
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        rename = libc.renamex_np
        rename.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
        result = rename(os.fsencode(source), os.fsencode(target), 4)  # RENAME_EXCL
    elif sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        rename = libc.renameat2
        rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
        result = rename(-100, os.fsencode(source), -100, os.fsencode(target), 1)  # RENAME_NOREPLACE
    else:
        raise OSError("atomic no-replace directory publication requires macOS or Linux rename support")
    if result:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(target))


def run_evaluation(contract_path: Path, out_dir: Path) -> dict:
    """Validate all inputs before staging; atomically publish exactly two report files."""
    out_dir = out_dir.absolute()
    if os.path.lexists(out_dir):
        _fail(f"output already exists; refusing to overwrite: {out_dir}")
    report = evaluate_contract(contract_path)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{out_dir.name}.staging-", dir=out_dir.parent) as temporary:
        staging = Path(temporary)
        (staging / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8",
        )
        (staging / "summary.md").write_text(markdown_summary(report), encoding="utf-8")
        _rename_new_directory(staging, out_dir)
    return report
