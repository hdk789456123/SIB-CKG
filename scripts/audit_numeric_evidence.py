"""Read-only quantity-format diagnostics for a hash-bound extraction snapshot.

No old grounding status is recalculated. Explicit units and scalar/range roles are
recorded for review, without claiming material/condition or quote-semantic support.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import tempfile
from collections import Counter
from decimal import Decimal, localcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.infrastructure.eval.figures import _rename_new_directory
from backend.infrastructure.ingestion.llm_extraction.grounding import value_in_text
from backend.infrastructure.ingestion.llm_extraction.router import route_paper
from backend.infrastructure.ingestion.llm_extraction.schemas import CANONICAL_UNITS
from backend.infrastructure.ingestion.numeric_evidence import (
    NUMERIC_EVIDENCE_VERSION,
    NumericEvidence,
    parse_numeric_evidence,
)

_FACTORS = {("Ah/g", "mAh/g"): Decimal("1000")}
_CODE_FILES = (
    "scripts/audit_numeric_evidence.py",
    "backend/infrastructure/ingestion/numeric_evidence.py",
    "backend/infrastructure/ingestion/text_normalization.py",
    "backend/infrastructure/ingestion/llm_extraction/grounding.py",
    "backend/infrastructure/ingestion/llm_extraction/router.py",
    "backend/infrastructure/ingestion/llm_extraction/schemas.py",
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rows(path: Path) -> list[dict]:
    result = []
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict):
            raise ValueError(f"expected object at {path}:{index}")
        result.append(row)
    return result


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, default=str)


def matching_quantities(quantities: list[NumericEvidence], value: Decimal, unit: str) -> list[dict]:
    """Match only exact decimal values with explicit compatible units.

    The only cross-scale conversion supported here is explicitly recorded Ah/g to
    mAh/g. Endpoints keep their role and never become scalar matches.
    """
    result = []
    for quantity in quantities:
        factor = Decimal(1) if quantity.unit == unit else _FACTORS.get((quantity.unit, unit))
        if factor is None:
            continue
        for number in quantity.numbers:
            with localcontext() as context:
                context.prec = max(80, len(number.value.as_tuple().digits) + 10)
                converted = number.value * factor
            if converted != value:
                continue
            result.append({
                "quantity_start": quantity.start, "quantity_end": quantity.end,
                "unit_start": quantity.unit_start, "unit_end": quantity.unit_end,
                "raw_unit": quantity.raw[quantity.unit_start - quantity.start:quantity.unit_end - quantity.start],
                "number_start": number.start, "number_end": number.end, "raw": number.raw,
                "raw_quantity": quantity.raw, "source_value": str(number.value),
                "source_unit": quantity.unit, "target_unit": unit, "exact_factor": str(factor),
                "kind": quantity.kind, "role": number.role,
            })
    return result


def inspect_record(row: dict, source_text: str | None) -> dict:
    quote, value, unit = row.get("evidence_quote"), row.get("value"), row.get("unit")
    if not isinstance(quote, str):
        raise ValueError("prediction evidence_quote must be a string")
    valid = (
        type(value) in (int, float) and math.isfinite(value)
        and row.get("property") in CANONICAL_UNITS
        and isinstance(unit, str)
        and unit == CANONICAL_UNITS.get(row.get("property"))
    )
    quote_quantities = parse_numeric_evidence(quote)
    source_quantities = parse_numeric_evidence(source_text) if source_text is not None else []
    q_matches = matching_quantities(quote_quantities, Decimal(str(value)), unit) if valid else []
    s_matches = matching_quantities(source_quantities, Decimal(str(value)), unit) if valid else []
    q_scalar, s_scalar = any(m["kind"] == "scalar" for m in q_matches), any(m["kind"] == "scalar" for m in s_matches)
    q_range = any(m["kind"] == "range" for m in q_matches)
    if not valid:
        classification = "invalid_target_or_noncanonical_unit"
    elif source_text is None:
        classification = "source_chunk_unresolved"
    elif q_scalar and s_scalar:
        classification = "exact_scalar_in_quote_and_source"
    elif q_range and not q_scalar:
        classification = "quote_range_endpoint_only"
    elif q_scalar:
        classification = "exact_scalar_in_quote_only"
    elif s_scalar:
        classification = "exact_scalar_in_source_only"
    else:
        classification = "no_exact_supported_quantity_match"
    return {
        "classification": classification,
        "source_chunk_resolved": source_text is not None,
        "legacy_value_in_quote": value_in_text(value, quote) if valid else None,
        "legacy_value_in_source": value_in_text(value, source_text) if valid and source_text is not None else None,
        "quote_quantity_count": len(quote_quantities), "source_quantity_count": len(source_quantities),
        "quote_matches": q_matches, "source_matches": s_matches,
        "quote_scalar_match": q_scalar, "source_scalar_match": s_scalar,
        "quote_range_endpoint_match": q_range,
        "new_grounding_status": None, "scientific_support_assessed": False,
    }


def audit(snapshot: Path, snapshot_sha: str, predictions: Path, predictions_sha: str,
          expected_papers: int, expected_rows: int) -> tuple[dict, list[dict], list[dict]]:
    if _sha(snapshot) != snapshot_sha or _sha(predictions) != predictions_sha:
        raise ValueError("frozen input SHA mismatch")
    protected = {str(snapshot.resolve()): snapshot_sha, str(predictions.resolve()): predictions_sha}
    code_sha = {name: _sha(ROOT / name) for name in _CODE_FILES}
    sources, records = _rows(snapshot), _rows(predictions)
    if len(sources) != expected_papers or len(records) != expected_rows:
        raise ValueError("unexpected source or prediction row count")
    chunks, source_by_paper = {}, {}
    for source in sources:
        paper = source["paper_id"]
        if not isinstance(paper, str) or not paper or paper in source_by_paper:
            raise ValueError("source paper IDs must be unique nonempty strings")
        markdown = Path(source["markdown_path"])
        if not markdown.is_absolute():
            markdown = ROOT / markdown
        digest = _sha(markdown)
        if digest != source["markdown_sha256"]:
            raise ValueError(f"Markdown SHA mismatch: {paper}")
        protected[str(markdown.resolve())] = digest
        source_by_paper[paper] = source
        routing = route_paper(paper, markdown.read_text(encoding="utf-8"), title=source.get("title", ""))
        chunks[paper] = {chunk.chunk_id: chunk.text for chunk in routing.chunks}

    all_rows, review_rows, counts = [], [], Counter()
    for line_number, row in enumerate(records, 1):
        if row.get("paper_id") not in source_by_paper:
            raise ValueError("prediction outside source snapshot")
        paper = row["paper_id"]
        source_text = chunks[paper].get(row.get("chunk_id", ""))
        comparison = inspect_record(row, source_text)
        counts[comparison["classification"]] += 1
        comparison.update({
            "prediction_line": line_number, "paper_id": paper,
            "prediction_row_sha256": hashlib.sha256(
                json.dumps(row, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            "chunk_id": row.get("chunk_id"), "property": row.get("property"),
            "value": row.get("value"), "unit": row.get("unit"),
            "historical_grounding_status": row.get("grounding_status"),
            "quote_sha256": hashlib.sha256(row["evidence_quote"].encode()).hexdigest(),
            "source_text_sha256": hashlib.sha256(source_text.encode()).hexdigest() if source_text is not None else None,
        })
        all_rows.append(comparison)
        # This queue is diagnostic only, not a promoted extraction dataset.
        changed = comparison["legacy_value_in_quote"] is False and bool(comparison["quote_matches"])
        endpoint_in_pass = comparison["quote_range_endpoint_match"] and row.get("grounding_status") == "pass"
        if changed or endpoint_in_pass:
            review_rows.append({**comparison, "evidence_quote": row["evidence_quote"],
                                "reason": "new_exact_unit_match" if changed else "range_endpoint_in_legacy_pass"})
    mismatches = [name for name, expected in protected.items() if _sha(Path(name)) != expected]
    if mismatches or any(_sha(ROOT / name) != digest for name, digest in code_sha.items()):
        raise ValueError("input or implementation changed during audit")
    report = {
        "status": "completed_offline_lexical_diagnostic", "parser_version": NUMERIC_EVIDENCE_VERSION,
        "papers": len(sources), "rows": len(records), "classifications": dict(counts),
        "source_chunk_resolved_rows": sum(row["source_chunk_resolved"] for row in all_rows),
        "source_chunk_unresolved_rows": sum(not row["source_chunk_resolved"] for row in all_rows),
        "review_queue_rows": len(review_rows), "input_sha256": protected,
        "implementation_sha256": code_sha, "historical_predictions_modified": False,
        "grounding_regraded": False, "human_labels_created": False, "scientific_quality_certified": False,
        "api_calls": 0, "gpu_training": False,
        "exact_unit_conversions": {"Ah/g->mAh/g": "1000"},
        "limitations": [
            "Literal quantities do not establish material, condition or quote-semantic support.",
            "Only exact decimal matches are compared; rounding differences remain unclassified.",
            "Ranges retain endpoint roles; no point estimate is inferred.",
            "Unsupported math, qualifier, fraction or unit formats remain unparsed.",
        ],
    }
    return report, all_rows, review_rows


def publish(out_dir: Path, report: dict, all_rows: list[dict], review_rows: list[dict]) -> None:
    if out_dir.exists() or out_dir.is_symlink():
        raise FileExistsError("refusing to overwrite audit directory")
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}-", dir=out_dir.parent))
    try:
        (staging / "report.json").write_text(_json(report) + "\n", encoding="utf-8")
        for name, rows in (("row_checks.jsonl", all_rows), ("review_queue.jsonl", review_rows)):
            (staging / name).write_text("".join(_json(row) + "\n" for row in rows), encoding="utf-8")
        _rename_new_directory(staging, out_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--snapshot-sha256", required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--predictions-sha256", required=True)
    parser.add_argument("--expected-papers", type=int, default=1934)
    parser.add_argument("--expected-rows", type=int, default=37637)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.out_dir.exists() or args.out_dir.is_symlink():
            raise FileExistsError("refusing to overwrite audit directory")
        report, all_rows, review_rows = audit(
            args.snapshot, args.snapshot_sha256, args.predictions, args.predictions_sha256,
            args.expected_papers, args.expected_rows,
        )
        publish(args.out_dir, report, all_rows, review_rows)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"numeric evidence audit failed: {error}\n")
    print(_json({key: report[key] for key in ("status", "parser_version", "papers", "rows", "classifications", "review_queue_rows")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
