"""AI-R4-002 scoring: explicit null and source-record-scoped gold formula names.

No graph aliases, references or old traces are edited. Formula acceptance is
generic over the question's frozen source_record_ids; all other scoring rules
retain the AI-R4-001 conjunction, source and all-returned-row requirements.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from scripts.eval_text2cypher_dev import (
    DEV,
    ROOT,
    aggregate,
    equal_number,
    load_scoring_inputs,
    norm,
    paper_set,
    row_matches,
    sha,
    write,
)
from scripts.score_text2cypher_execution import explicit_null_refusal

OUT = ROOT / "outputs/eval/r4/fix-20261218"
OLD = ROOT / "outputs/eval/r4/text2cypher_dev_execution.json"
SCORING_POLICY = {
    "name": "AI-R4-002-explicit-null-gold-formula-v1",
    "numeric": "all returned rows must conjoin material/property/value/unit/exact stated conditions and expected paper set; relative tolerance from frozen item",
    "unspecified_cycle": "only cycle_number null accepted, unchanged from AI-R4-001",
    "accepted_reference_names": "norm(reference.material) UNION norm(gold_formula) from ONLY this item's source_record_ids in r0-final; intersect row material/formula/graph-existing aliases",
    "aliases": "existing graph names only, JSONL Material:id and Neo4j _key mapped exactly; no parenthesis parsing or alias edits",
    "aggregate": "unchanged: source pair and difference, or explicit supported difference, with exact expected paper set",
    "multihop": "unchanged: exact expected_items/expected_papers and all rows source-bound to requested records",
    "unanswerable": "only explicit object cypher:null (status unanswerable) or successful empty read (status ok, rows empty); invalid_output is always incorrect",
    "mechanism": "correct=null, excluded from quality denominator (3 of29)",
    "transport_or_guard_failure": "never a correct refusal",
    "oracle_selection": False,
}


def load_fixed_inputs():
    aliases, records = load_scoring_inputs()
    aliases.update({key.removeprefix("Material:"): names for key, names in list(aliases.items())})
    base = ROOT / "data/gold/versions/r0-final-20261215-v1"
    with (base / "measurements.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    with (ROOT / "data/gold/measurements.csv").open(encoding="utf-8-sig", newline="") as stream:
        if rows != list(csv.DictReader(stream)):
            raise ValueError("r0-final rows differ from previous scorer input")
    provenance = [json.loads(line) for line in (base / "measurement_provenance.jsonl").read_text().splitlines()]
    for source in provenance:
        record_id = source["record_id"]
        records[record_id]["gold_formula"] = rows[source["data_record_index_1_based"] - 1]["formula"]
    return aliases, records


def reference_names(item, reference, records):
    names = {norm(reference["material"])}
    for identity in item.get("source_record_ids", []):
        if formula := records.get(identity, {}).get("gold_formula"):
            names.add(norm(formula))
    return names


def record_matches(row, reference, accepted_names, aliases):
    """Use the old conjunctive matcher, varying only explicitly accepted names."""
    return any(row_matches(row, {**reference, "material": name}, aliases) for name in accepted_names)


def score_result(item, result, aliases, source_records):
    category, rows, status = item["category"], result.get("rows", []), result["status"]
    if category == "mechanism":
        return {"correct": None, "reason": "mechanism_not_applicable"}
    if category == "unanswerable":
        valid_null = status == "unanswerable" and (
            "API_calls" not in result or explicit_null_refusal(result))
        correct = valid_null or (status == "ok" and rows == [])
        return {"correct": correct, "reason": "null_cypher_or_empty_success" if correct else "no_valid_refusal"}
    if status != "ok" or not rows:
        return {"correct": False, "reason": "execution_failed_or_empty"}
    expected_papers = set(item.get("expected_papers", []))
    if expected_papers and paper_set(rows) != expected_papers:
        return {"correct": False, "reason": "publication_set_mismatch_or_missing"}
    if category == "numeric":
        reference = {**item["expected_record"], "tolerance": item["tolerance"]}
        names = reference_names(item, reference, source_records)
        matches = [record_matches(row, reference, names, aliases) for row in rows]
        return {"correct": all(matches), "reason": "all_rows_match_record" if all(matches) else "record_mismatch",
                "matching_rows": sum(matches)}
    if category == "aggregate" and item.get("expected_value") is not None:
        target, tol = item["expected_value"], item["tolerance"]
        references = [source_records.get(identity) for identity in item.get("source_record_ids", [])]
        paired = False
        if len(rows) == len(references) == 2 and all(references):
            paired = any(all(record_matches(
                rows[i], references[order[i]], reference_names(item, references[order[i]], source_records), aliases)
                for i in range(2)) for order in [(0, 1), (1, 0)])
            paired = paired and equal_number(abs(rows[0]["value"] - rows[1]["value"]), target, tol)
        explicit = False
        if len(rows) == 1 and rows[0].get("unit") == item.get("expected_unit") and rows[0].get("evidence"):
            values = [rows[0][k] for k in ("difference", "absolute_difference", "delta") if k in rows[0]]
            explicit = len(values) == 1 and equal_number(values[0], target, tol)
        return {"correct": bool(paired or explicit),
                "reason": "source_pair_difference" if paired else "explicit_difference" if explicit else "difference_not_supported"}
    if category in {"aggregate", "multihop"}:
        expected_items = {norm(v) for v in item.get("expected_items", [])}
        returned_items = {norm(r.get("material")) for r in rows if r.get("material")}
        evidence = all(r.get("evidence_id") and r.get("evidence") for r in rows)
        correct = (not expected_items or expected_items == returned_items) and bool(expected_papers) and evidence
        if category == "multihop":
            references = [source_records.get(identity) for identity in item.get("source_record_ids", [])]
            correct = correct and bool(references) and all(references) and all(any(
                record_matches(row, ref, reference_names(item, ref, source_records), aliases)
                for ref in references) for row in rows)
        return {"correct": bool(correct), "reason": "source_bound_set_match" if correct else "items_or_source_binding_mismatch"}
    return {"correct": False, "reason": "unsupported_scoring_category"}


def check_old_scores(out=OUT):
    """Read-only prerequisite gate: exactly A017 may flip under formula acceptance."""
    target = Path(out) / "old_result_rescore.json"
    if target.exists():
        raise FileExistsError("old-result scoring gate already exists")
    old = json.loads(OLD.read_text())
    items = {item["id"]: item for item in [json.loads(line) for line in DEV.read_text().splitlines()]}
    aliases, records = load_fixed_inputs()
    changes, cases = [], []
    for case in old["cases"]:
        score = score_result(items[case["id"]], case, aliases, records)
        if case["score"]["correct"] != score["correct"]:
            changes.append({"id": case["id"], "before": case["score"]["correct"],
                            "after": score["correct"],
                            "reason": "source_record_ids限定的r0-final gold formula加入参考可接受名称；其它条件、原结果行和评分分母不变"})
        cases.append({**case, "score": score})
    expected = len(changes) == 1 and changes[0]["id"] == "A017" and changes[0]["before"] is False and changes[0]["after"] is True
    report = {"review_method": "AI辅助审核", "review_entry": "AI-R4-002", "source_file": str(OLD.relative_to(ROOT)),
              "source_sha256": sha(OLD), "dev_sha256": sha(DEV), "scoring_policy": SCORING_POLICY,
              "model_API_calls": 0, "database_queries": 0, "changed_count": len(changes),
              "changes": changes, "gate": "采纳" if expected else "排除并写理由：旧结果变化与授权不一致，禁止API执行",
              "old_metrics": old["metrics"], "new_metrics": aggregate(cases),
              "per_question": [{"id": before["id"], "old_correct": before["score"]["correct"],
                                "new_correct": after["score"]["correct"], "score": after["score"]}
                               for before, after in zip(old["cases"], cases, strict=True)]}
    write(target, report)
    print(f"old_result_rescore: changed={len(changes)}; ids={','.join(c['id'] for c in changes)}; "
          f"old_correct={old['metrics']['overall']['correct']}/26; "
          f"new_correct={report['new_metrics']['overall']['correct']}/26; "
          f"gate={'matched_A017_only' if expected else 'STOP'}; API_calls=0")
    if not expected:
        raise ValueError("old-result scoring discrepancy: see old_result_rescore.json; record OQ and stop")
    return report


if __name__ == "__main__":
    check_old_scores()
