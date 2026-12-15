"""Read batch-1 deliverables independently; do not execute historical audit packages.

This verifies dispositions, unchanged original fields, source anchors, and totals.
It does not certify source ambiguities, whole-paper recall, or scientific accuracy.
"""

import csv
import hashlib
import json
import re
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
PRIOR = ROOT / "data/gold/versions/ai-assisted-20261215-working-v1"
FIELDS = ["record_id", "原值", "结论", "依据类型(PDF原文/规范/无据)", "依据位置", "审核方式", "依据摘要"]
ADOPTED = {"P0114-G0008", "P053-G0259", "P064-G0348", "P083-G0470", "P083-G0473", "P093-G0530", "P096-G0537"}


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
    manifest = read(HERE / "manifest.json")
    bindings = read(HERE / "input_bindings.json")
    for path, digest in bindings.items():
        assert sha(ROOT / path) == digest, path
    base = rows(HERE / "base_measurements.csv")
    assert len(base) == 572
    assert (HERE / "base_measurements.csv").read_bytes() == (PRIOR / "base_snapshot/measurements.csv").read_bytes()
    assert (HERE / "base_materials.csv").read_bytes() == (PRIOR / "base_snapshot/materials.csv").read_bytes()
    reviews = {r["record_id"]: r for p in (REVIEW / "reviews").glob("*.json") for r in read(p)["records"]}
    inputs = {p.stem: read(p) for p in (REVIEW / "inputs").glob("*.json")}
    cases = {c["candidate_id"]: c for c in read(REVIEW / "candidate_adjudication_v1/decisions.json")["cases"]}
    exclusions = {d["record_id"]: d for d in read(PRIOR / "exclusion_decisions.json")["decisions"]}
    old_unresolved = {rid for rid, r in reviews.items() if r["decision"].startswith("unresolved")}
    candidate_unresolved = {rid for rid, c in cases.items() if c["decision"].startswith("unresolved")}
    decisions = rows(HERE / "decisions.csv")
    assert len(decisions) == len({d["record_id"] for d in decisions}) == 133
    assert list(decisions[0]) == FIELDS
    assert {d["record_id"] for d in decisions} == old_unresolved | exclusions.keys() | candidate_unresolved
    assert (len(old_unresolved), len(exclusions), len(candidate_unresolved)) == (100, 19, 14)
    decision_counts = Counter(d["结论"] for d in decisions)
    assert decision_counts == {"采纳": 7, "保留原值": 92, "排除": 34} == manifest["decision_counts"]
    for decision in decisions:
        rid = decision["record_id"]
        original = base[reviews[rid]["gold_record_index"] - 1] if rid in reviews else cases[rid]["proposed_record"]
        assert json.loads(decision["原值"]) == original, rid
        assert decision["审核方式"] == "AI辅助" and all(v.strip() for v in decision.values())
        assert decision[FIELDS[3]] in {"PDF原文", "规范", "无据"}
        assert "理由：" in decision["依据位置"] and "物理页" in decision["依据位置"]
        assert 0 < len(decision["依据摘要"]) <= 40
        if decision["结论"] == "排除":
            assert decision[FIELDS[3]] == "PDF原文" and "原审核JSON" not in decision["依据位置"]
            assert "文件：" in decision["依据位置"] and "原文片段：『" in decision["依据位置"]
    by_decision = {d["record_id"]: d for d in decisions}
    assert {rid for rid, d in by_decision.items() if d["结论"] == "采纳"} == ADOPTED
    excluded_ids = exclusions.keys() | {"P082-G0451"}
    assert all(by_decision[rid]["结论"] == "排除" for rid in excluded_ids | candidate_unresolved)
    for name in ["measurements", "materials"]:
        assert (HERE / f"{name}.csv").read_bytes() == (ROOT / f"data/gold/{name}.csv").read_bytes()
        assert sha(HERE / f"{name}.csv") == manifest[f"{name}_sha256"]

    measurements = rows(HERE / "measurements.csv")
    provenance = lines(HERE / "measurement_provenance.jsonl")
    prior = {p["record_id"]: p for p in lines(PRIOR / "measurement_lineage.jsonl")}
    assert len(measurements) == len(provenance) == 616
    assert len({p["record_id"] for p in provenance}) == 616
    assert {p["record_id"] for p in provenance} == prior.keys() - {"P082-G0451"}
    split = {p["paper_id"]: p["split"] for p in rows(ROOT / "data/gold/papers.csv")}
    assert Counter(split.values()) == {"dev": 5, "test": 25}
    current, duplicate_keys, sources = {}, Counter(), {}
    for index, (row, p) in enumerate(zip(measurements, provenance, strict=True), 1):
        rid = p["record_id"]
        current[rid] = row
        assert list(row) == list(base[0])
        assert p["data_record_index_1_based"] == index and p["split"] == split[row["paper_id"]]
        assert p["审核方式"] == "AI辅助" and p["登记编号"] == "AI-R0-008"
        assert "AI辅助审核 AI-R0-008" in row["notes"]
        if rid in old_unresolved:
            action = by_decision[rid]["结论"]
            expected = base[reviews[rid]["gold_record_index"] - 1] if action == "保留原值" else reviews[rid]["proposed_record"]
        else:
            action, expected = "采纳", prior[rid]["integrated_record"]
        assert p["结论"] == action
        for field in row:
            if field != "notes":
                assert row[field] == expected[field], (rid, field)
        for path in p["quote_source_paths"]:
            sources.setdefault(path, (ROOT / path).read_text())
        assert not check_row(row, "\n".join(sources[path] for path in p["quote_source_paths"])), rid
        key = [row[k] for k in ["paper_id", "material_mention", "property", "unit"]]
        key += [Decimal(row[k]) if row[k] else None for k in ["value", "current_density_mA_g", "c_rate", "voltage_low_V", "voltage_high_V", "cycle_number", "temperature_C"]]
        duplicate_keys[tuple(key)] += 1
    duplicate_groups = sum(n > 1 for n in duplicate_keys.values())
    assert duplicate_groups == 0
    counts = Counter(p["split"] for p in provenance)
    assert counts == manifest["by_split"] == {"dev": 116, "test": 500}
    assert set(current) & set(reviews) == reviews.keys() - excluded_ids
    assert len(set(current) - set(reviews)) == 64
    differences = rows(HERE / "row_diff.csv")
    assert len(differences) == len({d["record_id"] for d in differences}) == 636
    assert {d["record_id"] for d in differences} == reviews.keys() | current.keys()
    changes, retained, added, removed, substantive = Counter(), 0, 0, 0, 0
    for d in differences:
        rid = d["record_id"]
        if rid not in reviews:
            assert d["变更字段"] == "新增" and not d["旧记录序号"] and rid in current
            added += 1
        elif rid not in current:
            assert d["变更字段"] == "整行排除" and d["结论"] == "排除" and not d["新记录序号"]
            removed += 1
        else:
            before = base[reviews[rid]["gold_record_index"] - 1]
            fields = [k for k in before if before[k] != current[rid][k]]
            assert d["变更字段"] == ";".join(fields), rid
            changes.update(fields)
            substantive += any(k != "notes" for k in fields)
            retained += 1
    assert (retained, removed, added, substantive) == (552, 20, 64, 305)

    materials = rows(HERE / "materials.csv")
    inventory = read(MATERIAL / "effective_inventory.json")["inventory"]
    samples = [m for m in inventory if m["decision"] != "series_group_pending_enumeration"]
    series = [m for m in inventory if m["decision"] == "series_group_pending_enumeration"]
    series_rows = rows(HERE / "material_series_groups.csv")
    assert len(samples) == len(materials) == 112 and len(series) == len(series_rows) == 2
    missing = Counter()
    for row, item in zip(materials, samples, strict=True):
        assert all(v.strip() for v in row.values())
        assert "AI辅助审核 AI-R0-008；结论=采纳" in row["notes"]
        for key, old in item["record"].items():
            if key != "notes":
                assert row[key] == (old if old.strip() else "来源未给出"), (item["material_id"], key)
                if not old.strip():
                    missing[key] += 1
    assert sum(missing.values()) == 88 and missing == manifest["missing_material_cells_marked"]
    for row, item in zip(series_rows, series, strict=True):
        assert row["material_id"] == item["material_id"] and row["结论"] == "保留原值"
        assert "AI辅助审核 AI-R0-008；结论=保留原值" in row["notes"]

    questions = (ROOT / "docs/thesis_planning/OPEN_QUESTIONS.md").read_text()
    qids = re.findall(r"^## (OQ-R0-\d{3}) — (.+)$", questions, re.M)
    assert [qid for qid, _ in qids] == [f"OQ-R0-{i:03d}" for i in range(1, 120)]
    assert len({rid for _, rid in qids}) == 119
    measurement_qids = {rid for _, rid in qids if not rid.startswith("MI-")}
    assert measurement_qids == old_unresolved - ADOPTED | candidate_unresolved
    assert Counter(re.findall(r"^类别：([^；]+)", questions, re.M)) == {"样品归属": 93, "来源/条件口径": 14, "材料来源/组成": 12}
    assert len(re.findall(r"^类别：.+；结论：(采纳|保留原值|排除)。$", questions, re.M)) == 119
    freeze = (HERE / "R0-FREEZE.md").read_text()
    assert re.findall(r"^([1-6])\. ", freeze, re.M) == list("123456")
    assert "能否用于正式报告：no（作为已认证科学金标）" in freeze
    assert manifest["formal_report_eligible"] is False and manifest["human_review_completed"] is False
    assert manifest["test_split_rerun"] is False and manifest["gpu_training_started"] is False

    anchors = 0
    for r in [*reviews.values(), *cases.values()]:
        pid = r["proposed_record"]["paper_id"]
        source_by_id = {s["source_id"]: s for s in inputs[pid]["sources"]}
        for ref in r["sources"]:
            source = source_by_id[ref["source_id"]]
            assert source["text_sha256"] == ref["source_text_sha256"]
            assert source["text"][ref["start"]:ref["end"]] == ref["quote"]
            anchors += 1
    exclusion_anchors = read(HERE / "exclusion_source_anchors.json")
    assert len({a["record_id"] for a in exclusion_anchors}) == 34
    for anchor in exclusion_anchors:
        decision = by_decision[anchor["record_id"]]
        pid = json.loads(decision["原值"])["paper_id"]
        source = next(s for s in inputs[pid]["sources"] if s["source_id"] == f"pdf:{anchor['physical_page']}")
        assert anchor["file"] == inputs[pid]["pdf_path"]
        assert len(anchor["quote"]) >= 20 and anchor["quote"] in decision["依据位置"]
        assert source["text"][anchor["start"]:anchor["end"]] == anchor["quote"]
    membership = rows(HERE / "sensitivity_membership.csv")
    assert len(membership) == 107 and sum(int(r["in_frozen_measurements"]) for r in membership) == 92
    assert {r["record_id"] for r in membership} == measurement_qids
    assert "不得只报有利的一套" in freeze
    print(f"decisions={len(decisions)}; cohort_coverage=100+19+14; 采纳=7; 保留原值=92; 排除=34; fourth_state=0")
    print(f"measurements={len(measurements)}; dev={counts['dev']}; test={counts['test']}; source_anchor_occurrences={anchors}; numeric_duplicate_groups={duplicate_groups}")
    print(f"old_retained={retained}; old_excluded={removed}; new_rows={added}; substantive_changes={substantive}; notes_only={retained - substantive}; kept_original_nonnotes=92")
    print("materials=112; series_groups=2; empty_cells=0; explicit_missing_cells=88; open_questions=119; formal_report=no")
    print(f"input_sha256_checked={len(bindings)}; root_version_byte_mismatches=0; R0_FREEZE_answers=6")
    print("retained_existing_changed_fields=" + json.dumps(dict(changes), ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
