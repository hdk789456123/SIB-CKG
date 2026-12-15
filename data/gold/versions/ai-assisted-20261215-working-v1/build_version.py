"""Integrate existing AI-reviewed proposals into an explicitly unfrozen data version."""

import copy
import csv
import hashlib
import io
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
from scripts.build_gold_measurements import HEADER  # noqa: E402
from scripts.validate_gold_drafts import check_row  # noqa: E402

REVIEW = ROOT / "outputs/audit/20261215-r0-full-source-review"
MATERIAL = ROOT / "outputs/audit/20261215-r0-material-source-followup"
ENTRY = "AI-R0-007"
VERSION = HERE.name
REPLACEMENTS = {
    "P0217-G0212": ["P0217-split110-NLCR-Ar", "P0217-split110-NLCR-Air"],
    "P058-G0313": ["P058-split-G0313-γ=0.25", "P058-split-G0313-γ=0.5"],
    "P058-G0315": ["P058-split-G0315-γ=0.25", "P058-split-G0315-γ=0.5"],
    "P058-G0317": ["P058-split-G0317-γ=0.25", "P058-split-G0317-γ=0.5"],
    "P073-G0390": ["P073-split-G390-NFPP-E", "P073-split-G390-NFPP-C"],
    "P073-G0391": ["P073-split-G391-NFPP-E", "P073-split-G391-NFPP-C"],
    "P079-G0402": ["P079-shared-average-KVOP", "P079-shared-average-NaVOP"],
    "P096-G0539": [f"P096-shared-initial-NFCN-{i}" for i in range(1, 5)],
}
EXCLUSION_RULES = {
    "P0131-G0052": ("exclude_mass_basis", "§3：145 Wh/kg明示整个软包质量口径，不以未知质量比例换算成正极材料口径。"),
    "P0180-G0147": ("exclude_mass_basis", "§3：151.5 Wh/kg明示正负极活性物质总质量，不作为以正极计的能量密度。"),
    "P0221-G0224": ("exclude_property_support", "§3：作者只确认midpoint voltage，不能把3.2 V改认整体平均放电电压。"),
    "P0221-G0225": ("exclude_mass_basis", "§3：154 Wh/kg明示whole battery质量，原值保留，不换算。"),
    "P050-G0238": ("exclude_property_support", "§3：3.4 V为局部斜坡区平均值，另有3.6 V平台，不能代表整个放电过程平均值。"),
    "P058-G0314": ("exclude_property_support", "§1/§3：3.7 V用作能量密度讨论的代表电位，主文不足以认证目标实验平均放电电压；此裁决不声称已证明其理论或错误。"),
    "P061-G0333": ("merge_duplicate", "§6.1：70:30:5正是Methods默认配方，与G0325的130重复；没有独立新条件，不按换标签再计一次。"),
    "P084-G0477": ("exclude_potassium_system", "§1：215 mAh/g属于K2SO4/K+测试，保留原事实，排除出钠体系金标。"),
    "P084-G0479": ("exclude_property_support", "§3：98.3%只定义为round-trip efficiency，主文不足以认证ICE属性；不声称该数值错误或两种效率必然不同。"),
    "P084-G0481": ("exclude_potassium_system", "§1：97%/10000圈属于K2SO4/K+测试，不纳入钠体系目标。"),
    "P084-G0482": ("exclude_potassium_system", "§1：95.9%首圈round-trip efficiency属K体系；不因新补合成态公式恢复钠体系或ICE标签。"),
}


def final_exclusion_decision(review):
    rid = review["record_id"]
    if rid in REPLACEMENTS:
        disposition, reason = "replace_joint_sample_record", "§6.3：原文明确共同赋值，分别落到每个已命名样品；保留近似/下限及来源条件，不按顺序猜不同值。"
    else:
        disposition, reason = EXCLUSION_RULES[rid]
    return {"record_id": rid, "paper_id": review["proposed_record"]["paper_id"] ,
            "decision": disposition, "rationale_zh": reason,
            "replacement_candidate_ids": REPLACEMENTS.get(rid, []),
            "merge_target": "P061-G0325" if rid == "P061-G0333" else "",
            "source_review_path": str((REVIEW / "reviews" / f"{review['proposed_record']['paper_id']}.json").relative_to(ROOT)),
            "source_anchor_indices_0_based": list(range(len(review["sources"]))),
            "review_method": "ai_assisted", "reviewer": "Codex",
            "decision_final_under_current_guideline": True, "human_review_completed": False,
            "scientific_judgment_independently_certified": False, "gold_frozen": False}


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def save(name, text):
    path = HERE / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="") as handle:
        handle.write(text)


def save_json(name, obj):
    save(name, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def save_csv(name, records, columns):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    save(name, stream.getvalue())


def updated_notes(old):
    result = old
    for text in ["提案尚未回写", "二审提案未应用", "提案未应用"]:
        result = result.replace(text, "历史提案，现仅整合至审核工作版")
    return result + f"; AI辅助审核 {ENTRY}; 已整合至{VERSION}工作版，未批准冻结或正式评测"


def main():
    assert not (HERE / "manifest.json").exists(), "Existing version must not be overwritten"
    binding = {}

    def bind(path):
        path = path.resolve()
        binding[str(path.relative_to(ROOT))] = sha(path)

    gold = ROOT / "data/gold"
    for name in ["measurements.csv", "materials.csv", "papers.csv", "annotation_guideline.md"]:
        bind(gold / name)
    old_rows = csv_rows(gold / "measurements.csv")
    assert len(old_rows) == 572
    split_of = {p["paper_id"]: p["split"] for p in csv_rows(gold / "papers.csv")}
    reviews, original_inputs, quote_sources = [], {}, {}
    for path in sorted((REVIEW / "reviews").glob("*.json")):
        bind(path)
        review = read(path)
        reviews.extend(review["records"])
        inp = REVIEW / "inputs" / path.name
        bind(inp)
        original_inputs[path.stem] = read(inp)
        sheet = gold / "sheets_v2" / f"{path.stem}.md"
        bind(sheet)
        quote_sources[path.stem] = [sheet]
        addendum = REVIEW / "source_addenda" / f"{path.stem}.md"
        if addendum.exists():
            bind(addendum)
            quote_sources[path.stem].append(addendum)
    reviews.sort(key=lambda r: r["gold_record_index"])
    assert [r["gold_record_index"] for r in reviews] == list(range(1, 573))
    for r in reviews:
        inp = original_inputs[r["proposed_record"]["paper_id"]]
        original = next(x for x in inp["records"] if x["record_id"] == r["record_id"])
        assert old_rows[r["gold_record_index"] - 1] == original["record"], r["record_id"]
    candidates_path = REVIEW / "candidate_adjudication_v1/decisions.json"
    bind(candidates_path)
    candidates = read(candidates_path)["cases"]
    bind(MATERIAL / "effective_inventory.json")
    bind(MATERIAL / "artifact_sha256.json")
    bind(MATERIAL / "measurement_followups.json")
    bind(MATERIAL / "source_refs.json")
    bind(REVIEW / "candidate_adjudication_v1/existing_record_followups.json")
    merged = {c["merge_plan"]["target_record_id"]: c for c in candidates if c["decision"] == "merge_into_existing_proposed"}
    records, lineage, dispositions, exclusions, candidate_dispositions = [], [], [], [], []

    def integrate(identifier, record, status, source_path, sources, source_kind, quote_paths, original=None):
        row = copy.deepcopy(record)
        corrections = {}
        if row["paper_id"] == "P084":
            # Only the three retained sodium records reach this function.
            before = row["formula"]
            row["formula"] = read(MATERIAL / "measurement_followups.json")["proposed_formula"]
            corrections["formula"] = {"before": before, "after": row["formula"], "basis": "AI-R0-006 author-approximate as-synthesized composite, not cycled occupancy"}
            row["notes"] += "; 作者近似合成态组成；反应后MoSO1.7估计基底，不当精确实测或循环后Na/K占位；仅PB相fcc"
        if identifier == "P093-G0530":
            outdated = "conflict, unverified: Results prose 108±3 at70mA/g vs Table2 106 at70mA/g; both Results, no unique priority"
            row["notes"] = row["notes"].replace(outdated, "report-context unresolved: Table2 106 is within prose108±3; not a categorical numerical contradiction; representative/aggregate duplication and mass basis remain unresolved")
            corrections["source_issue_rationale"] = "AI-R0-004: 106 lies within 108±3; retain unresolved report/normalization context"
        row["notes"] = updated_notes(row["notes"])
        sheet = "\n".join(p.read_text() for p in quote_paths)
        errors = check_row(row, sheet)
        assert not errors, (identifier, errors)
        sources_by_id = {s["source_id"]: s for s in original_inputs[row["paper_id"]]["sources"]}
        for ref in sources:
            s = sources_by_id[ref["source_id"]]
            assert s["text_sha256"] == ref["source_text_sha256"]
            assert s["text"][ref["start"]:ref["end"]] == ref["quote"]
        records.append(row)
        lineage.append({"data_record_index_1_based": len(records), "record_id": identifier,
                        "source_kind": source_kind, "source_path": str(source_path.relative_to(ROOT)),
                        "source_review_status": status, "split": split_of[row["paper_id"]],
                        "source_record": original or record, "integrated_record": row,
                        "integration_overrides": corrections, "quote_source_paths": [str(p.relative_to(ROOT)) for p in quote_paths],
                        "review_method": "ai_assisted", "applied_to_working_version": True,
                        "scientific_final_approval": False, "human_review_completed": False})

    for r in reviews:
        rid, row = r["record_id"], r["proposed_record"]
        path = REVIEW / "reviews" / f"{row['paper_id']}.json"
        disposition = {"record_id": rid, "base_data_record_index_1_based": r["gold_record_index"],
                       "paper_id": row["paper_id"], "source_review_status": r["decision"],
                       "working_disposition": "retained_with_review_proposal", "linked_candidate_ids": "",
                       "merge_target": "", "rationale_zh": r["rationale_zh"],
                       "review_method": "ai_assisted", "scientific_final_approval": False}
        if r["decision"] == "exclude_proposed":
            final = final_exclusion_decision(r)
            disposition["working_disposition"] = final["decision"]
            disposition["linked_candidate_ids"] = "|".join(final["replacement_candidate_ids"])
            disposition["merge_target"] = final["merge_target"]
            disposition["rationale_zh"] = final["rationale_zh"]
            disposition["scientific_final_approval"] = True
            exclusions.append({"record_id": rid, "original_record": old_rows[r["gold_record_index"] - 1],
                               "reviewed_record": row, "rationale_zh": r["rationale_zh"],
                               "sources": r["sources"], "status": final["decision"],
                               "source_path": str(path.relative_to(ROOT)), "final_ai_decision": final,
                               "scientific_final_approval": True, "human_review_completed": False})
        else:
            if rid in merged:
                case = merged[rid]
                plan = case["merge_plan"]
                assert row == plan["target_before"]
                row = plan["proposed_merged_record"]
                disposition["working_disposition"] = "retained_with_proposed_candidate_merge"
                disposition["linked_candidate_ids"] = case["candidate_id"]
            refs = merged[rid]["merge_plan"]["sources"] if rid in merged else r["sources"]
            integrate(rid, row, r["decision"], path, refs, "existing_gold_review",
                      quote_sources[row["paper_id"]], original=r["proposed_record"])
            if rid in merged:
                lineage[-1]["merged_candidate_id"] = merged[rid]["candidate_id"]
                lineage[-1]["merge_source_path"] = str(candidates_path.relative_to(ROOT))
        dispositions.append(disposition)
        if rid == "P093-G0530":
            disposition["rationale_zh"] = "AI-R0-004后续：106位于108±3范围内，不再断言数值矛盾；代表值/聚合复述去重及质量口径继续未定。"
    for c in candidates:
        qp = ROOT / c["quote_source_path"]
        if not qp.exists():
            qp = REVIEW / c["quote_source_path"]
        bind(qp)
        status = c["decision"]
        target = c.get("merge_plan", {}).get("target_record_id", "") if c.get("merge_plan") else ""
        candidate_dispositions.append({"candidate_id": c["candidate_id"], **c["proposed_record"],
            "source_review_status": status, "working_disposition": "integrated" if status == "supported_pending_versioned_application" else "merge_into_existing" if target else "unresolved_not_added",
            "merge_target": target, "rationale_zh": c["rationale_zh"], "review_method": "ai_assisted",
            "scientific_final_approval": False})
        if status == "supported_pending_versioned_application":
            integrate(c["candidate_id"], c["proposed_record"], status, candidates_path, c["sources"], "new_candidate_review", [qp])
    materials = read(MATERIAL / "effective_inventory.json")["inventory"]
    sample_materials = [m for m in materials if m["decision"] != "series_group_pending_enumeration"]
    material_rows = []
    for m in sample_materials:
        row = copy.deepcopy(m["record"])
        row["notes"] = updated_notes(row["notes"])
        material_rows.append(row)
    # Keep unresolved existing records in the data; do not silently shrink their denominator.
    assert len(records) == 617 and len(exclusions) == 19 and len(material_rows) == 112
    keys = Counter(tuple(r[f] for f in ["paper_id", "material_mention", "property", "value",
                   "current_density_mA_g", "c_rate", "cycle_number", "temperature_C", "voltage_low_V", "voltage_high_V"]) for r in records)
    assert max(keys.values()) == 1, "Duplicate sample/value/conditions"
    for name in ["measurements.csv", "materials.csv", "papers.csv", "annotation_guideline.md"]:
        save("base_snapshot/" + name, (gold / name).read_bytes().decode("utf-8"))
    save_csv("measurements.csv", records, HEADER)
    save_csv("materials.csv", material_rows, list(material_rows[0]))
    save("papers.csv", (gold / "papers.csv").read_bytes().decode("utf-8"))
    save("measurement_lineage.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in lineage))
    save_csv("cohort_dispositions.csv", dispositions, list(dispositions[0]))
    save("excluded_or_replaced.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in exclusions))
    save_json("exclusion_decisions.json", {"entry_id": ENTRY, "decisions": [r["final_ai_decision"] for r in exclusions],
              "review_method": "ai_assisted", "gold_frozen": False})
    save_csv("candidate_dispositions.csv", candidate_dispositions, list(candidate_dispositions[0]))
    save_json("material_inventory.json", {"source": str((MATERIAL / "effective_inventory.json").relative_to(ROOT)),
              "inventory": materials, "integration_status": "working_version_only", "gold_frozen": False})
    save("material_issues.csv", (MATERIAL / "effective_issue_queue.csv").read_text())
    bind(MATERIAL / "effective_issue_queue.csv")
    for name, expected in binding.items():
        assert sha(ROOT / name) == expected, name
    save_json("input_binding.json", binding)
    manifest = {
        "schema": "gold_ai_review_working_version_v1", "entry_id": ENTRY, "version": VERSION,
        "created_at": datetime.now().astimezone().isoformat(), "review_method": "ai_assisted",
        "status": "integrated_working_data_not_frozen", "active_default_gold_changed": False,
        "applied_to_this_working_version": True, "gold_frozen": False, "formal_evaluation_authorized_by_this_manifest": False,
        "human_review_completed": False, "scientific_final_approval": False, "whole_paper_recall_certified": False,
        "base_existing_records": 572, "base_existing_records_retained": 553,
        "base_existing_exclusions_or_replacements_ai_adjudicated": 19, "new_candidates_integrated": 64,
        "new_candidates_merged_into_existing": 1, "new_candidates_unresolved_preserved": 14,
        "working_measurement_records": len(records), "working_material_records": len(material_rows),
        "unexpanded_material_series_groups": 2, "material_issues_open_or_partial": 12,
        "existing_unresolved_records_retained": sum(r["source_review_status"].startswith("unresolved") for r in lineage),
        "by_split": dict(Counter(r["split"] for r in lineage)),
        "p084_formula_followup_retained_ids": [r["record_id"] for r in lineage if r["integrated_record"]["paper_id"] == "P084"],
        "remaining_work": ["Resolve 100 existing and 14 candidate source/sample issues without guessing",
                           "Finalize retained measurement/material proposals; 19 exclusions/replacements already AI-adjudicated",
                           "Complete whole-paper missing-measurement review and material series/source issues",
                           "Freeze a disclosed version and rebind R2/R5 references before formal experiments"],
        "new_model_calls": 0, "gpu_training": False,
    }
    save_json("manifest.json", manifest)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
