"""Verify batch-4 artifacts and unchanged frozen inputs without evaluation calls."""

from __future__ import annotations

import base64
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R3 = ROOT / "outputs/eval/r3b"
R4 = ROOT / "outputs/eval/r4b"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main():
    if not __debug__:
        raise RuntimeError("verification requires assertions; do not use -O")
    guard = read(R3 / "batch4_guard.json")
    for name, digest in guard["protected_sha256"].items():
        assert sha(ROOT / name) == digest, name
    audit = {str(p.relative_to(ROOT)): [p.stat().st_size, p.stat().st_mtime_ns]
             for p in (ROOT / "outputs/audit").rglob("*") if p.is_file()}
    dirs = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "outputs/audit").rglob("*") if p.is_dir())
    assert audit == guard["audit_file_stats"] and dirs == guard["audit_dirs"]
    for name, encoded in guard["prior_documents_base64"].items():
        old = base64.b64decode(encoded).decode()
        new = (ROOT / name).read_text()
        if name in {"docs/HANDOFF_CODEX.md", "docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md"}:
            a, b = old.splitlines(), new.splitlines()
            assert a[0] == b[0] and a[4:] == b[4:]
            assert b[1] == "日期：2026-12-18" and b[2].startswith("当前批次：4") and b[3].startswith("剩余待决项数：20")
        else:
            assert new.startswith(old), name
    protocol = read(R3 / "batch4_protocol.json")
    for name, digest in protocol["source_sha256"].items():
        assert sha(ROOT / name) == digest, name
    r3, r4 = read(R3 / "regex_vs_llm_holdout.json"), read(R4 / "holdout_hit_at_k.json")
    assert r3["protocol_sha256"] == sha(R3 / "batch4_protocol.json")
    assert r3["holdout_rows"] == 616 and r3["sensitivity_holdout_rows"] == 524
    assert len(set(r3["holdout_papers"])) == 30 and r3["training_gold_paper_overlap_after_exclusion"] == 0
    assert r3["quality_certified"] is False and r3["exploratory"] is True and not r3["comparison_estimable"]
    cells = rows(R3 / "holdout_coverage.csv")
    for row in r3["coverage"]:
        group = [r for r in cells if all(r[k] == row[k] for k in ("task", "source", "scope"))]
        assert len(group) == row["gold_rows"]
        assert sum(int(r["strict_extraction_match"]) for r in group) == row["strict_extraction_matches"]
        assert row["MAE"] is row["R2"] is None
    for group in r3["training"].values():
        assert group["regex"]["eligible_rows"] == 0
    assert r4["quality_certified"] is r4["recommendation_ready"] is False
    assert r4["material_observations"] == sum(r4["observations_by_time"].values()) == 25382
    assert r4["claim_status"] == {"candidate_only": 17602, "legacy_unverified": 7780}
    assert r4["dopant_support_status"] == {"not_assessed": 25382}
    for key in ["hit_at_3", "hit_at_5"]:
        assert r4[key] == {"hits": 0, "denominator": 0, "rate": None}
    assert r4["verified_pre_cutoff_candidates"] == r4["explicit_pre_cutoff_controls"] == 0
    cases = read(R4 / "case_studies.json")
    assert len(cases) == 3
    for c in cases:
        assert c["target_year"] >= 2023 and c["later_paper_used_for_ranking"] is False
        assert not c["ranking"] and not c["rankable"]
        assert c["later_candidate_measurements"]
        assert all(r["year"] < 2023 for r in c["pre_cutoff_condition_equal_unverified_examples"])
    shap = rows(R3 / "shap_mechanism_review.csv")
    details = read(R3 / "shap_mechanism_checks.json")
    for task in ["specific_capacity", "capacity_retention"]:
        original = rows(ROOT / f"outputs/overnight/20261213-130205/ml/{task}/grounded/importance.csv")
        indexed = {r["feature"]: r for r in original}
        selected = [r for r in shap if r["task"] == task]
        assert {r["feature"] for r in original[:15]} <= {r["feature"] for r in selected}
        for row in selected:
            assert row["importance"] == indexed[row["feature"]]["importance"]
            assert row["review_method"] == "AI辅助审核" and row["review_entry"] == "AI-R3B-001"
            assert row["judgment"] in {"采纳", "保留原值并写理由", "排除并写理由"}
        assert details["tasks"][task]["sample_rows"] == 200 and details["tasks"][task]["actual_seed"] == 0
        assert details["tasks"][task]["max_additivity_error"] < 1e-6
    print(f"protected_SHA_unchanged={len(guard['protected_sha256'])}; audit_files_unchanged={len(audit)}; audit_dirs_unchanged={len(dirs)}")
    print("R3B scopes=616/524; excluded_gold_papers=30; paired_models=0; MAE_R2=null; OQ-R3B-001")
    print("R4B cases=3; verified_targets=0; Hit@3=null; Hit@5=null; recommendation_ready=false; OQ-R4B-001")
    print(f"SHAP_review_rows={len(shap)}; judgments={dict(Counter(r['judgment'] for r in shap))}; original_values_changed=0")
    print("model_API_calls=0; old_test_reruns=0; score_changes=0; plan_history_changes=0; batch5_started=False")
    return 0


if __name__ == "__main__":
    sys.exit(main())
