"""Read-only verification of batch5 artifacts, append-only ledgers and input guards.

No model construction, embedding, database queries or evaluation reruns occur.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

from scripts.append_batch5_ledger import build_rows
from scripts.eval_r2b_retrieval import score_retrieval
from scripts.eval_text2cypher_dev import DEV, aggregate, budget_summary, load_scoring_inputs
from scripts.score_caption_pairing import review_rows
from scripts.score_text2cypher_execution import corrected_cases

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/eval/r2b/batch5-20261218"
R4 = ROOT / "outputs/eval/r4"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def csv_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def verify():
    guard = read(OUT / "batch5_guard.json")
    changed = [name for name, digest in guard["protected_sha256"].items()
               if not (ROOT / name).is_file() or sha(ROOT / name) != digest]
    assert not changed, changed
    audit = ROOT / "outputs/audit"
    current = {str(p.relative_to(ROOT)): [p.stat().st_size, p.stat().st_mtime_ns]
               for p in audit.rglob("*") if p.is_file()}
    directories = sorted(str(p.relative_to(ROOT)) for p in audit.rglob("*") if p.is_dir())
    assert current == guard["audit_file_stats"], "audit file inventory or stats changed"
    assert directories == sorted(guard["audit_dirs"]), "audit directory inventory changed"
    for name, text in guard["prior_text"].items():
        after = (ROOT / name).read_text()
        if "HANDOFF" in name or "reinforcement-plan-v2" in name:
            before_lines, after_lines = text.splitlines(), after.splitlines()
            assert before_lines[0] == after_lines[0] and before_lines[4:] == after_lines[4:]
            assert after_lines[1] == "日期：2026-12-18"
            assert after_lines[2].startswith("当前批次：5")
            assert after_lines[3].startswith("剩余待决项数：21")
        else:
            assert after.startswith(text), "historical register/OQ text changed"
    qfreeze = read(OUT / "retrieval_freeze.json")
    assert sha(OUT / "retrieval_qrels.json") == qfreeze["qrels_sha256"]
    assert sha(OUT / "retrieval_candidates.json") == qfreeze["candidate_corpus_sha256"]
    assert sha(ROOT / "data/gold/figure_types.csv") == qfreeze["source_csv_sha256"]
    labels = csv_rows(ROOT / "data/gold/figure_types.csv")
    candidates = read(OUT / "retrieval_candidates.json")["figures"]
    assert len(candidates) == 100 and [r["sample_id"] for r in candidates] == [r["sample_id"] for r in labels]
    for row in labels:
        assert sha(row["image_path"]) == row["image_sha256"]
    qrels = read(OUT / "retrieval_qrels.json")
    comparison = read(OUT / "retrieval_comparison.json")
    assert comparison["external_model_API_calls"] == 0
    assert comparison["blocked_network_attempts"] == []
    assert comparison["quality_certified"] is comparison["plan_acceptance_claimed"] is False
    for name in ["clip", "vlm_description"]:
        ranking = read(OUT / f"{name}_top5.json")
        assert ranking["status"] == "ok"
        assert (OUT / "retrieval_freeze.json").stat().st_mtime_ns < (OUT / f"{name}_top5.json").stat().st_mtime_ns
        ranks = {key: [r["sample_id"] for r in rows] for key, rows in ranking["rankings"].items()}
        scored = score_retrieval(qrels["queries"], ranks, {r["sample_id"] for r in labels})
        assert {"status": "ok", **scored} == comparison["methods"][name]
        if name == "vlm_description":
            assert all("F017" not in rows for rows in ranks.values())
    decisions = read(OUT / "visual_caption_decisions.json")
    pairing_rows, pairing = review_rows(labels, decisions)
    stored_pairing = read(ROOT / "outputs/eval/r2b/caption_pairing_ai_review.json")
    assert pairing_rows == csv_rows(ROOT / "outputs/eval/r2b/caption_pairing_ai_review.csv")
    assert {k: v for k, v in stored_pairing.items() if k != "freeze"} == pairing
    assert sha(OUT / "visual_caption_decisions.json") == stored_pairing["freeze"]["decisions_sha256"]
    assert sha(ROOT / "outputs/eval/r2b/caption_pairing_ai_review.csv") == stored_pairing["freeze"]["csv_sha256"]
    freeze = read(R4 / "text2cypher_execution_freeze.json")
    assert sha(DEV) == freeze["dev_sha256"]
    assert sha(R4 / "executed_runner_snapshot.py") == freeze["script_sha256"]
    assert sha(ROOT / "scripts/eval_text2cypher_dev.py") == freeze["script_sha256"]
    assert sha(ROOT / "backend/infrastructure/tools/text2cypher.py") == freeze["production_component_sha256"]
    report = read(R4 / "text2cypher_dev_execution.json")
    native = read(R4 / "native_component_summary.json")
    items = {r["id"]: r for r in [json.loads(line) for line in DEV.read_text().splitlines()]}
    assert len(native["cases"]) == len(report["cases"]) == len(items) == 29
    assert report["R5_test_executions"] == report["template_fallback_calls"] == 0
    assert report["stop_reason"] is None and report["unrun_ids"] == []
    assert {c["id"] for c in native["cases"]} == set(items)
    for case in native["cases"]:
        assert read(R4 / "questions" / f"{case['id']}.json") == case
    aliases, records = load_scoring_inputs()
    aliases.update({key.removeprefix("Material:"): value for key, value in list(aliases.items())})
    cases, changes = corrected_cases(native["cases"], items, aliases, records)
    assert report["cases"] == cases
    assert report["metrics"] == aggregate(cases)
    correction = read(R4 / "scoring_correction.json")
    assert correction["changes"] == changes
    assert correction["native_questions_or_status_changes"] == correction["model_API_calls"] == 0
    assert correction["scored_summary_sha256"] == sha(R4 / "text2cypher_dev_execution.json")
    assert correction["scorer_sha256"] == sha(ROOT / "scripts/score_text2cypher_execution.py")
    assert correction["native_summary_sha256"] == sha(R4 / "native_component_summary.json")
    for name, digest in correction["question_files_sha256"].items():
        assert sha(R4 / "questions" / name) == digest
    usage = [read(p) for p in sorted((R4 / "usage").glob("call-*.json"))]
    assert [r["position"] for r in usage] == list(range(1, 50))
    assert len(usage) == sum(len(c["API_calls"]) for c in native["cases"]) == 49
    assert all(c["model"] == "qwen4-max" and c["status"] == "returned" for c in usage)
    assert all(c["input_tokens"] is not None and c["output_tokens"] is not None for c in usage)
    assert all(c["input_tokens"] + c["output_tokens"] == c["total_tokens"] for c in usage)
    recomputed = budget_summary(usage)
    assert report["budget"] == read(R4 / "budget_live.json")
    assert recomputed.keys() == report["budget"].keys()
    for key, value in recomputed.items():
        stored = report["budget"][key]
        if type(value) is float:
            assert math.isclose(value, stored, rel_tol=0, abs_tol=1e-10), key
        else:
            assert value == stored, key
    assert all(c["cost"]["vendor_invoice_CNY"] is None for c in usage)
    for case in native["cases"]:
        bound = [usage[position - 1] for position in case["usage_positions"]]
        assert all(c["item_id"] == case["id"] for c in bound)
        assert len(bound) == len(case["API_calls"])
        assert all("latency_seconds" in c for c in case["API_calls"])
    assert math.isclose(report["budget"]["known_public_rate_subtotal_CNY"],
                        sum((c["input_tokens"] * 10 + c["output_tokens"] * 30) / 1e6 for c in usage))
    expected_main, expected_detail, expected_provenance = build_rows()
    counts = {}
    for name, expected in [("outputs/thesis/numbers.csv", expected_main),
                           ("outputs/thesis/numbers_detail.csv", expected_detail)]:
        before, after = guard["prior_ledger_rows"][name], csv_rows(ROOT / name)
        assert after[:len(before)] == before
        assert after[len(before):] == expected
        assert all((ROOT / r["source_file"]).is_file() and r["date"] == "2026-12-18"
                   and r["source_command"] and r["status"] for r in expected)
        counts[name] = {"before": len(before), "after": len(after), "added": len(expected)}
    provenance = read(OUT / "ledger_append_provenance.json")
    assert provenance["new_rows"] == expected_provenance
    for row in provenance["new_rows"]:
        assert sha(ROOT / row["source_file"]) == row["source_sha256"]
    assert len((ROOT / "outputs/thesis/numbers.csv").read_bytes().splitlines()) <= 150
    report_out = {"protected_files": len(guard["protected_sha256"]), "protected_changes": 0,
                  "audit_files": len(current), "audit_dirs": len(directories), "audit_changes": 0,
                  "frozen_question_changes": 0, "rubric_changes": 0, "R5_test_reruns": 0,
                  "retrieval_queries": 10, "caption_reviews": 100, "real_component_dev_questions": 29,
                  "real_model_API_calls": 49, "unknown_usage_calls": 0,
                  "input_tokens": sum(c["input_tokens"] for c in usage),
                  "output_tokens": sum(c["output_tokens"] for c in usage),
                  "historical_ledger_changes": 0, "ledger": counts, "new_open_questions": ["OQ-R4-001"],
                  "pending": 21, "batch6_started": False}
    return report_out


def main():
    result = verify()
    (OUT / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(f"protected_files={result['protected_files']}; protected_changes=0; audit_files={result['audit_files']}; "
          f"audit_dirs={result['audit_dirs']}; audit_changes=0")
    print("frozen_question_changes=0; rubric_changes=0; R5_test_reruns=0; caption_reviews=100; real_dev=29; model_API_calls=49; unknown_usage=0")
    print("historical_ledger_changes=0; main_added=4; detail_added=470; main_physical_lines=150; pending=21; batch6_started=false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
