"""Read-only AI-R4-002 verification; no model, DB query, encoder or test run.

It replays actual saved responses through the component and saved DB outcomes
only to prove status/attempts/row consistency, never as new evaluation evidence.
"""
from __future__ import annotations

import asyncio
import csv
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
sys.path.insert(0, str(ROOT))

from backend.infrastructure.tools.text2cypher import SYSTEM_PROMPT, Text2Cypher  # noqa: E402
from scripts.eval_text2cypher_dev import DEV, sha  # noqa: E402
from scripts.eval_text2cypher_dev_fix import (  # noqa: E402
    CODE,
    STATES,
    comparison_rows,
    render_report,
    summarize,
)
from scripts.score_text2cypher_execution_fix import (  # noqa: E402
    OLD,
    SCORING_POLICY,
    load_fixed_inputs,
    score_result,
)


def read(path):
    return json.loads(Path(path).read_text())


def csv_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def json_safe_row(row):
    return {k: str(v) if v is not None else "" for k, v in row.items()}


async def replay_case(case):
    """Check control flow against archived responses, without new computation evidence."""
    responses, reads = list(case["API_calls"]), list(case["neo4j_reads"])

    class ArchivedBackend:
        async def complete(self, messages):
            assert responses, "component requested an unrecorded model call"
            response = responses.pop(0)
            assert messages == response["messages"], "saved request differs from component input"
            assert "error" not in response, "transport failure needs an explicit archived exception adapter"
            return response["response_text"], {"finish_reason": response["finish_reason"]}

    class ArchivedReader:
        def read(self, cypher, parameters=None, *, timeout_s=10.0):
            assert reads, "component requested an unrecorded DB read"
            archived = reads.pop(0)
            assert cypher == archived["cypher"] and parameters == archived["parameters"]
            # The original repair prompt includes exception class/message. On a
            # saved query error, reconstruct exactly the same exception type name.
            if "error" in archived:
                matching = next(e for e in case["errors"] if e.endswith(archived["error"][:300]))
                name = matching.split(":", 1)[0]
                exception = type(name, (Exception,), {})
                raise exception(archived["error"])
            assert archived["returned_rows"] == len(case["rows"])
            return case["rows"]

    result = await Text2Cypher(ArchivedBackend(), ArchivedReader(), max_repairs=1).run(case["question"])
    assert not responses and not reads
    assert result.status == case["status"] and result.attempts == case["attempts"]
    assert result.rows == case["rows"] and result.cypher == case["cypher"] and result.errors == case["errors"]


def verify():
    guard = read(OUT / "fix_guard.json")
    for name, expected in guard["protected_sha256"].items():
        assert sha(ROOT / name) == expected, "protected file changed: " + name
    old_r4 = {str(p.relative_to(ROOT)) for p in (ROOT / "outputs/eval/r4").rglob("*")
              if p.is_file() and OUT not in p.parents}
    assert old_r4 == {name for name in guard["protected_sha256"] if name.startswith("outputs/eval/r4/")}
    for prefix in ["data/gold", "data/benchmark", "data/kg", "outputs/eval/r5", "outputs/eval/r2b/batch5-20261218"]:
        current = {str(p.relative_to(ROOT)) for p in (ROOT / prefix).rglob("*") if p.is_file()}
        assert current == {name for name in guard["protected_sha256"] if name.startswith(prefix + "/")}, prefix
    current_audit = {str(p.relative_to(ROOT)): sha(p) for p in (ROOT / "outputs/audit").rglob("*") if p.is_file()}
    assert current_audit == guard["audit_sha256"], "audit content/inventory changed"
    current_dirs = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "outputs/audit").rglob("*") if p.is_dir())
    assert current_dirs == guard["audit_dirs"], "audit directories changed"
    freeze = read(OUT / "text2cypher_execution_freeze.json")
    assert freeze["fix_guard_sha256_before_API"] == sha(OUT / "fix_guard.json")
    assert freeze["dev_sha256"] == sha(DEV) == guard["dev_sha256"]
    assert freeze["prompt_sha256"] == hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest()
    assert (OUT / "SYSTEM_PROMPT.txt").read_text() == SYSTEM_PROMPT
    assert freeze["scoring_policy"] == SCORING_POLICY
    assert freeze["max_logical_attempts"] == 2 and freeze["call_json_max_retries"] == 0
    assert freeze["SDK_max_retries"] == 0 and freeze["template_fallback"] is False
    for name in CODE:
        assert freeze["code_sha256"][name] == sha(ROOT / name), "frozen code changed: " + name
    for name, entry in guard["mutable_code"].items():
        assert sha(ROOT / name) == entry["after_sha256"] and entry["before_sha256"] != entry["after_sha256"]
        assert entry["reason"]
    amendment = read(OUT / "postfreeze_test_guard.json")
    for name, entry in amendment.items():
        assert sha(ROOT / name) == entry["after_sha256"]
        assert entry["before_sha256"] != entry["after_sha256"] and entry["reason"]
    old_guard = read(ROOT / "outputs/eval/r2b/batch5-20261218/batch5_guard.json")
    actual_expected = {name for name, expected in old_guard["protected_sha256"].items()
                       if sha(ROOT / name) != expected}
    assert actual_expected == set(guard["expected_old_batch5_guard_mismatches"]) == {
        "backend/infrastructure/tools/text2cypher.py"}
    report = read(OUT / "text2cypher_dev_execution.json")
    assert report["freeze_sha256"] == sha(OUT / "text2cypher_execution_freeze.json")
    assert report["scoring_policy"] == SCORING_POLICY and report["executed_questions"] == 29
    assert report["stop_reason"] is None and report["unrun_ids"] == []
    assert report["R5_question_executions"] == report["test_executions"] == report["template_fallback_calls"] == 0
    assert report["quality_certified"] is report["plan_acceptance_claimed"] is False
    items = {r["id"]: r for r in [json.loads(line) for line in DEV.read_text().splitlines()]}
    cases = report["cases"]
    assert [c["id"] for c in cases] == freeze["item_ids"] == list(items)
    assert len(list((OUT / "questions").glob("*.json"))) == 29
    aliases, records = load_fixed_inputs()
    for case in cases:
        assert case == read(OUT / "questions" / (case["id"] + ".json"))
        assert case["question"] == items[case["id"]]["question"]
        assert 1 <= case["attempts"] <= 2 and len(case["API_calls"]) == case["attempts"]
        assert case["row_count"] == len(case["rows"]) and case["status"] in STATES
        assert case["score"] == score_result(items[case["id"]], case, aliases, records)
        assert case["review_method"] == "AI辅助审核" and case["review_entry"] == "AI-R4-002"
        asyncio.run(replay_case(case))
    old = read(OLD)
    rescore = read(OUT / "old_result_rescore.json")
    changed = []
    for case in old["cases"]:
        score = score_result(items[case["id"]], case, aliases, records)
        if score["correct"] != case["score"]["correct"]:
            changed.append(case["id"])
    assert changed == ["A017"] and rescore["changed_count"] == 1
    assert sha(OUT / "old_result_rescore.json") == freeze["old_rescore_sha256"]
    assert rescore["source_sha256"] == sha(OLD)
    usage = [read(p) for p in sorted((OUT / "usage").glob("call-*.json"))]
    assert [c["position"] for c in usage] == list(range(1, len(usage) + 1))
    assert len(usage) == sum(c["attempts"] for c in cases) <= 58
    assert min(c["started_unix"] for c in usage) > freeze["created_unix"]
    previous_planning = 751.68946
    for call in usage:
        assert previous_planning + call["request_ceiling_CNY"] <= 800
        assert call["cost"]["vendor_invoice_CNY"] is None and call["latency_seconds"] >= 0
        if call["input_tokens"] is not None and call["output_tokens"] is not None:
            assert call["total_tokens"] == call["input_tokens"] + call["output_tokens"]
            estimate = (call["input_tokens"] * 10 + call["output_tokens"] * 30) / 1e6
            assert math.isclose(estimate, call["cost"]["public_rate_estimate_CNY"], abs_tol=1e-12)
            assert estimate <= call["request_ceiling_CNY"]
            previous_planning += estimate
        else:
            assert call["cost"]["public_rate_estimate_CNY"] is None
            assert call["cost"]["unknown_usage_reserve_CNY"] == call["request_ceiling_CNY"]
            previous_planning += call["request_ceiling_CNY"]
    for case in cases:
        bound = [usage[position - 1] for position in case["usage_positions"]]
        assert len(bound) == case["attempts"] and all(c["item_id"] == case["id"] for c in bound)
        for call, request in zip(bound, case["API_calls"], strict=True):
            assert call["model"] == "qwen4-max"
            assert call["messages_sha256"] == hashlib.sha256(json.dumps(
                request["messages"], sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()
            assert call["request_ceiling_CNY"] == request["request_ceiling_CNY"]
    recomputed = summarize(cases, usage)
    assert report["metrics"] == recomputed["metrics"] and report["budget"] == recomputed["budget"]
    assert read(OUT / "budget_live.json") == report["budget"]
    assert report["metrics"]["overall"]["total"] == 29
    assert report["metrics"]["overall"]["correctness_denominator"] == 26
    assert report["metrics"]["by_category"]["mechanism"]["result_accuracy"] is None
    assert (OUT / "text2cypher_dev_execution.md").read_text() == render_report(report)
    assert csv_rows(OUT / "comparison_with_AI-R4-001.csv") == [json_safe_row(r) for r in comparison_rows(cases)]
    spec = importlib.util.spec_from_file_location("fix_ledger", OUT / "append_ledger.py")
    ledger = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ledger)
    expected_rows, provenance = ledger.build_rows()
    detail = csv_rows(ROOT / "outputs/thesis/numbers_detail.csv")
    before = guard["prior_detail_rows"]
    assert detail[:len(before)] == before and detail[len(before):] == expected_rows
    lp = read(OUT / "ledger_provenance.json")
    assert lp["rows"] == provenance and lp["detail_added"] == len(expected_rows)
    assert lp["after_detail_sha256"] == sha(ROOT / "outputs/thesis/numbers_detail.csv")
    for row in provenance:
        assert sha(ROOT / row["source_file"]) == row["source_sha256"]
    for name, before_doc in guard["prior_docs"].items():
        after = (ROOT / name).read_text()
        if "HANDOFF" in name or "reinforcement-plan-v2" in name:
            assert after.splitlines()[0] == before_doc.splitlines()[0]
            assert after.splitlines()[4:] == before_doc.splitlines()[4:]
            assert after.splitlines()[1] == "日期：2026-12-18"
            assert after.splitlines()[2].startswith("当前批次：5（修复）")
            assert after.splitlines()[3].startswith("剩余待决项数：20")
        elif "OPEN_QUESTIONS" in name:
            before_section = before_doc.split("## OQ-R4-001", 1)
            after_section = after.split("## OQ-R4-001", 1)
            assert before_section[0] == after_section[0]
            assert after_section[1].startswith(before_section[1])
            assert "AI-R4-002" in after_section[1] and "结案" in after_section[1]
        else:
            assert after.startswith(before_doc) and "## AI-R4-002" in after[len(before_doc):]
    return {"protected_files": len(guard["protected_sha256"]), "protected_changes": 0,
            "old_R4_files": len(old_r4), "old_R4_changes": 0, "audit_files": len(current_audit),
            "audit_changes": 0, "batch5_artifact_changes": 0, "dev_sha256": sha(DEV),
            "test_or_R5_executions": 0, "old_batch5_guard_expected_mismatches": sorted(actual_expected),
            "old_rescore_changed": changed, "executed_questions": 29, "max_attempts": max(c["attempts"] for c in cases),
            "API_requests": len(usage), "status_counts": dict(Counter(c["status"] for c in cases)),
            "report_recomputed_from_questions_and_usage": True, "detail_added": len(expected_rows),
            "main_ledger_changes": 0, "historical_detail_changes": 0, "pending": 20, "batch6_started": False}


def main():
    result = verify()
    (OUT / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(f"fix_guard: protected_files={result['protected_files']}; protected_changes=0; old_R4_files={result['old_R4_files']}; old_R4_changes=0; audit_changes=0; batch5_artifact_changes=0")
    print(f"fix_execution: dev=29; max_attempts={result['max_attempts']}; API_requests={result['API_requests']}; old_rescore_changed=A017; report_recomputed=true; test_or_R5_executions=0")
    print(f"fix_ledger: main_changed=0; detail_added={result['detail_added']}; historical_detail_changes=0; pending=20; batch6_started=false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
