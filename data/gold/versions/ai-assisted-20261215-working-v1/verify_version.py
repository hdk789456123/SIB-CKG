"""Read back the integrated working version against its actual source reviews."""

import csv
import hashlib
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
from scripts.validate_gold_drafts import check_row  # noqa: E402

REVIEW = ROOT / "outputs/audit/20261215-r0-full-source-review"
MATERIAL = ROOT / "outputs/audit/20261215-r0-material-source-followup"


def read(path):
    return json.loads(path.read_text())


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    binding = read(HERE / "input_binding.json")
    for path, digest in binding.items():
        assert sha(ROOT / path) == digest, path
    for path in (HERE / "base_snapshot").iterdir():
        assert path.read_bytes() == (ROOT / "data/gold" / path.name).read_bytes()
    reviews = {r["record_id"]: r for p in (REVIEW / "reviews").glob("*.json") for r in read(p)["records"]}
    base_rows = rows(HERE / "base_snapshot/measurements.csv")
    inputs = {p.stem: read(p) for p in (REVIEW / "inputs").glob("*.json")}
    for paper in inputs.values():
        assert sha(ROOT / paper["pdf_path"]) == paper["pdf_sha256"]
    cases = {c["candidate_id"]: c for c in read(REVIEW / "candidate_adjudication_v1/decisions.json")["cases"]}
    new_ids = {k for k, c in cases.items() if c["decision"] == "supported_pending_versioned_application"}
    excluded_ids = {k for k, r in reviews.items() if r["decision"] == "exclude_proposed"}
    existing_ids = reviews.keys() - excluded_ids
    integrated = rows(HERE / "measurements.csv")
    lineage = lines(HERE / "measurement_lineage.jsonl")
    assert len(integrated) == len(lineage) == 617
    assert [item["integrated_record"] for item in lineage] == integrated
    assert {item["record_id"] for item in lineage} == existing_ids | new_ids
    assert len({item["record_id"] for item in lineage}) == 617
    unresolved_ids = {k for k, r in reviews.items() if r["decision"].startswith("unresolved")}
    assert len(unresolved_ids) == 100 and unresolved_ids <= {item["record_id"] for item in lineage}
    changes, anchors, source_cache, duplicate_keys = Counter(), 0, {}, Counter()
    for index, (row, item) in enumerate(zip(integrated, lineage, strict=True), 1):
        rid = item["record_id"]
        source = reviews[rid] if rid in reviews else cases[rid]
        expected = source["proposed_record"]
        if item.get("merged_candidate_id"):
            merge = cases[item["merged_candidate_id"]]["merge_plan"]
            assert merge["target_record_id"] == rid and merge["target_before"] == expected
            expected = merge["proposed_merged_record"]
        for field, value in row.items():
            if field == "notes":
                assert f"AI辅助审核 AI-R0-007; 已整合至{HERE.name}工作版" in value
            elif field == "formula" and row["paper_id"] == "P084":
                assert value == read(MATERIAL / "measurement_followups.json")["proposed_formula"]
            else:
                assert value == expected[field], (rid, field)
        assert item["data_record_index_1_based"] == index
        assert item["source_review_status"] == source["decision"]
        assert item["human_review_completed"] is False and item["scientific_final_approval"] is False
        paths = item["quote_source_paths"]
        for path in paths:
            if path not in source_cache:
                source_cache[path] = (ROOT / path).read_text()
        assert not check_row(row, "\n".join(source_cache[p] for p in paths)), rid
        for ref in source["sources"]:
            s = next(s for s in inputs[row["paper_id"]]["sources"] if s["source_id"] == ref["source_id"])
            assert s["text_sha256"] == ref["source_text_sha256"]
            assert s["text"][ref["start"]:ref["end"]] == ref["quote"]
            anchors += 1
        keys = [row["paper_id"], row["material_mention"], row["property"], row["unit"]]
        for field in ["value", "current_density_mA_g", "c_rate", "voltage_low_V", "voltage_high_V", "cycle_number", "temperature_C"]:
            keys.append(Decimal(row[field]) if row[field] else None)
        duplicate_keys[tuple(keys)] += 1
        if rid in reviews:
            old = base_rows[reviews[rid]["gold_record_index"] - 1]
            changes.update(k for k in row if row[k] != old[k])
    assert max(duplicate_keys.values()) == 1
    dispositions = rows(HERE / "cohort_dispositions.csv")
    assert len(dispositions) == 572 and {d["record_id"] for d in dispositions} == reviews.keys()
    exclusions = lines(HERE / "excluded_or_replaced.jsonl")
    decisions = read(HERE / "exclusion_decisions.json")["decisions"]
    assert len(exclusions) == len(decisions) == 19
    assert {d["record_id"] for d in decisions} == excluded_ids
    decisions_by_id = {d["record_id"]: d for d in decisions}
    for item in exclusions:
        d = decisions_by_id[item["record_id"]]
        assert d == item["final_ai_decision"]
        assert d["decision_final_under_current_guideline"] is True and d["human_review_completed"] is False
        assert set(d["replacement_candidate_ids"]) <= new_ids
        if d["merge_target"]:
            assert d["merge_target"] in existing_ids
    kinds = Counter(d["decision"] for d in decisions)
    assert kinds == {"replace_joint_sample_record": 8, "merge_duplicate": 1, "exclude_mass_basis": 3,
                     "exclude_property_support": 4, "exclude_potassium_system": 3}
    assert sum(len(d["replacement_candidate_ids"]) for d in decisions) == 18
    candidate_rows = rows(HERE / "candidate_dispositions.csv")
    assert len(candidate_rows) == 79 and {r["candidate_id"] for r in candidate_rows} == cases.keys()
    assert Counter(r["working_disposition"] for r in candidate_rows) == {"integrated": 64, "merge_into_existing": 1, "unresolved_not_added": 14}
    inventory = read(HERE / "material_inventory.json")["inventory"]
    materials = rows(HERE / "materials.csv")
    samples = [m for m in inventory if m["decision"] != "series_group_pending_enumeration"]
    assert len(inventory) == 114 and len(samples) == len(materials) == 112
    assert inventory == read(MATERIAL / "effective_inventory.json")["inventory"]
    for row, sample in zip(materials, samples, strict=True):
        assert all(row[k] == v for k, v in sample["record"].items() if k != "notes")
        assert "AI辅助审核 AI-R0-007" in row["notes"]
    assert (HERE / "material_issues.csv").read_bytes() == (MATERIAL / "effective_issue_queue.csv").read_bytes()
    manifest = read(HERE / "manifest.json")
    assert manifest["by_split"] == dict(Counter(r["split"] for r in lineage)) == {"dev": 116, "test": 501}
    for flag in ["gold_frozen", "active_default_gold_changed", "scientific_final_approval",
                 "human_review_completed", "whole_paper_recall_certified", "gpu_training",
                 "formal_evaluation_authorized_by_this_manifest"]:
        assert manifest[flag] is False
    return {"status": "passed", "input_hashes": len(binding), "measurement_rows": 617,
            "material_rows": 112, "base_cohort_accounted": 572, "candidate_cohort_accounted": 79,
            "existing_unresolved_retained": 100, "candidate_unresolved_preserved": 14,
            "source_anchor_occurrences_checked": anchors, "numeric_duplicate_groups": 0,
            "ai_exclusion_decision_counts": dict(kinds), "retained_existing_changed_fields": dict(changes),
            "gold_frozen": False, "default_gold_changed": False, "gpu_training": False}


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
