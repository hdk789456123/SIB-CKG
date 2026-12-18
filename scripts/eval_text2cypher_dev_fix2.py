"""AI-R4-003: exactly one real dev29 component execution after the four fixes.

Freeze all code/prompts/scoring/budget inputs before the first API invocation.
C1 restores native internal JSON retries within at most two logical attempts. No R5
runner, template fallback, external judge, test input or old output is invoked.
"""
from __future__ import annotations

import asyncio
import csv
import json
import logging
import math
import sys
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.eval_text2cypher_dev import DEV, GRAPH, aggregate, sha, write  # noqa: E402
from scripts.score_text2cypher_execution_fix import (  # noqa: E402
    OLD,
    SCORING_POLICY,
    load_fixed_inputs,
    score_result,
)

OUT = ROOT / "outputs/eval/r4/fix2-20261218"
PREV = ROOT / "outputs/eval/r4/fix-20261218"
OLD_PROMPT_SHA = "339b69ea300d34fd3d90e2d478b15c43603aecd483e2410283f32c944f312f28"

DEV_SHA = "35ac088890c0f09c7670b1eda0e0c643cac9e0d6039b68318a3197a9637f67eb"
CODE = [
    "backend/infrastructure/tools/text2cypher.py",
    "backend/infrastructure/tools/graph_tool.py",
    "backend/infrastructure/graph/ontology.py",
    "backend/infrastructure/ingestion/llm_extraction/client.py",
    "scripts/eval_text2cypher_dev_fix2.py",
    "scripts/score_text2cypher_execution_fix.py",
    "tests/infrastructure/tools/test_r4_tools.py",
    "tests/workflows/test_graph_query_provenance.py",
    "backend/infrastructure/ai/model_usage.py",
]
STATES = ["ok", "unanswerable", "invalid_output", "rejected", "error"]


def budget_summary(calls):
    """Same global800/previous50 planning gate; invoice and unknown usage stay null."""
    started = [c for c in calls if c["status"] != "blocked_before_invoke"]
    known = math.fsum(c["cost"]["public_rate_estimate_CNY"] for c in started
                      if c["cost"]["public_rate_estimate_CNY"] is not None)
    unknown = [c for c in started if c["cost"]["public_rate_estimate_CNY"] is None]
    reserve = math.fsum(c["cost"]["unknown_usage_reserve_CNY"] for c in unknown)
    return {
        "actual_API_requests": len(started), "known_public_rate_subtotal_CNY": known,
        "unknown_usage_calls": len(unknown), "unknown_usage_reserve_CNY": reserve,
        "batch_public_rate_total_CNY": known if not unknown else None,
        "batch_planning_total_CNY": known + reserve, "vendor_invoice_CNY": None,
        "historical_vendor_invoice_CNY": None, "historical_planning_reservation_CNY": 750,
        "previous_AI_R4_001_public_rate_CNY": 1.68946,
        "previous_AI_R4_002_public_rate_CNY": 1.64760,
        "combined_R4_planning_CNY": 1.68946 + 1.64760 + known + reserve,
        "combined_R4_stop_CNY": 50, "global_cap_CNY": 800,
        "global_planning_total_CNY": 750 + 1.68946 + 1.64760 + known + reserve,
        "unknown_invoice_is_not_zero": True,
    }


def summarize(cases, calls):
    metrics = aggregate(cases)
    metrics["overall"]["status_counts"] = {s: sum(c["status"] == s for c in cases) for s in STATES}
    for category, group in metrics["by_category"].items():
        group["status_counts"] = {s: sum(c["category"] == category and c["status"] == s for c in cases) for s in STATES}
    metrics["nonempty_questions"] = sum(bool(c["rows"]) for c in cases)
    metrics["logical_attempts"] = sum(c["attempts"] or 0 for c in cases)
    return {"metrics": metrics, "budget": budget_summary(calls)}


def interpretation(metrics):
    overall = metrics["overall"]
    recovered = overall["ok"] >= 15 and overall["correct"] >= 8
    return {"configuration": "C1", "recovery_ok_minimum": 15, "recovery_correct_minimum": 8,
            "recovered": recovered,
            "judgment": "采纳：达到预注册恢复阈值，保留本轮dev指标" if recovered else "保留原值并写理由：未达预注册恢复阈值，登记OQ-R4-002",
            "causal_limit": "单轮同时恢复提示词与重试；支持或不支持组合假设，不能分别识别二者效应，也不能排除模型随机性；不认证泛化质量"}


def render_report(report):
    lines = ["# Text2Cypher C1 dev29对照（AI-R4-003）", "",
             "AI辅助审核；quality_certified=false；plan_acceptance_claimed=false。",
             "预注册：恢复AI-R4-001原提示词和默认JSON重试，保留AI-R4-002契约、显式null与gold公式评分。",
             "仅一次dev29真实组件执行；qwen4-max、只读Neo4j v2.4；无模板回退、R5/test执行。",
             "一次call_json算一个逻辑attempt；内部非对象/非法JSON最多3次API（默认反馈），guard/DB错误可触发第二逻辑attempt。",
             "请求上限按授权设为本轮87次硬门。原生transport重试或第二逻辑attempt可能使单题超过3次，均逐次记录且受总量/预算门约束。",
             "可执行率=ok/29；结果正确率=correct/26；机理3题不适用。", "",
             "|类别|n|ok|unanswerable|invalid_output|rejected|error|可执行率|正确/适用|正确率|",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for category, group in [("overall", report["metrics"]["overall"]), *report["metrics"]["by_category"].items()]:
        states = "|".join(str(group["status_counts"][s]) for s in STATES)
        rate = f"{group['executable_rate']:.4f}" if group["executable_rate"] is not None else "N/A"
        accuracy = f"{group['result_accuracy']:.4f}" if group["result_accuracy"] is not None else "N/A"
        lines.append(f"|{category}|{group['total']}|{states}|{rate}|{group['correct']}/{group['correctness_denominator']}|{accuracy}|")
    lines += ["", "## 预注册判读", "", "```json", json.dumps(report["interpretation"], ensure_ascii=False, indent=2), "```",
              "", "AI-R4-001：ok18/29、原口径10/26、新口径11/26；AI-R4-002：ok7/29、correct3/26。",
              "三轮逐题与口径差异见comparison_with_AI-R4-001_and_002.csv。旧结果不重跑、不改分；本轮不择优、不在结果出现后改prompt。",
              "", "## 固定评分口径", "", *[f"- {key}: {value}" for key, value in report["scoring_policy"].items()],
              "", "## 用量与预算", "", "```json", json.dumps(report["budget"], ensure_ascii=False, indent=2), "```", "",
              "历史750元为规划预留，不是账单；另计前两轮R4公开价1.68946+1.64760元。R4累计50元及全局800元逐请求硬门。",
              "未知usage保留null并预留上限；vendor_invoice=unknown/null；公开价格估计不冒充账单。", "",
              "|id|status|attempts|API calls|rows|correct|reason|", "|---|---|---:|---:|---:|---|---|"]
    for case in report["cases"]:
        lines.append(f"|{case['id']}|{case['status']}|{case['attempts']}|{len(case['API_calls'])}|{case['row_count']}|{case['score']['correct']}|{case['score']['reason']}|")
    lines += ["", "局限：提示词开发使用同一dev；金标歧义、图谱缺失与严格评分保留。单轮对照不能证明独立因果或泛化性能。",
              "mentions数组提示本轮不加回，是否再次修改由用户另行授权。",
              f"停止原因={report['stop_reason']}；未运行题={report['unrun_ids']}。", "完成即停，不进入批次6。", ""]
    return "\n".join(lines)


def comparison_rows(cases):
    old = {c["id"]: c for c in json.loads(OLD.read_text())["cases"]}
    rescored = {c["id"]: c for c in json.loads((PREV / "old_result_rescore.json").read_text())["per_question"]}
    prev = {c["id"]: c for c in json.loads((PREV / "text2cypher_dev_execution.json").read_text())["cases"]}
    rows = []
    for case in cases:
        first, second, fixed = old[case["id"]], prev[case["id"]], rescored[case["id"]]
        reasons = []
        if first["score"]["correct"] != fixed["new_correct"]:
            reasons.append("001旧结果仅A017的gold公式评分修正；非本轮系统提升")
        for label, prior, prior_correct in [("001", first, fixed["new_correct"]), ("002", second, second["score"]["correct"])]:
            if prior["status"] != case["status"]:
                reasons.append(f"{label}→C1状态{prior['status']}→{case['status']}，本轮实际响应/重试结果")
            if prior_correct != case["score"]["correct"]:
                reasons.append(f"{label}→C1同口径正确性改变：{case['score']['reason']}")
        rows.append({"id": case["id"], "category": case["category"], "AI_R4_001_status": first["status"],
                     "AI_R4_001_original_correct": first["score"]["correct"], "AI_R4_001_new_policy_correct": fixed["new_correct"],
                     "AI_R4_002_status": second["status"], "AI_R4_002_correct": second["score"]["correct"],
                     "C1_status": case["status"], "C1_correct": case["score"]["correct"],
                     "C1_rows": case["row_count"], "C1_attempts": case["attempts"], "C1_API_calls": len(case["API_calls"]),
                     "change_reason": "；".join(reasons) or "保留原结论：三轮状态与正确性未变",
                     "C1_score_reason": case["score"]["reason"], "review_method": "AI辅助审核", "review_entry": "AI-R4-003"})
    return rows


async def execute():
    from backend.config.settings import AppSettings
    from backend.config.v2_features import V2FeatureSettings
    from backend.infrastructure.ai.model_usage import UsagePersistenceError, capture_model_usage
    from backend.infrastructure.graph.kg_store import Neo4jGraphStore
    from backend.infrastructure.ingestion.llm_extraction.client import OpenAICompatibleBackend
    from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
    from backend.infrastructure.tools.text2cypher import SYSTEM_PROMPT, Text2Cypher

    freeze_path = OUT / "text2cypher_execution_freeze.json"
    if freeze_path.exists() or (OUT / "questions").exists() or (OUT / "usage").exists():
        raise FileExistsError("one round only; execution has already been frozen/started")
    guard = json.loads((OUT / "fix2_guard.json").read_text())
    for name, value in guard["protected_sha256"].items():
        if sha(ROOT / name) != value:
            raise ValueError("protected input changed: " + name)
    if sha(DEV) != DEV_SHA:
        raise ValueError("dev SHA differs from explicit authorization")
    gate = json.loads((PREV / "old_result_rescore.json").read_text())
    if gate["changed_count"] != 1 or gate["changes"][0]["id"] != "A017" or gate["gate"] != "采纳":
        raise ValueError("old-result A017-only gate failed; no API authorized")
    items = [json.loads(line) for line in DEV.read_text().splitlines()]
    if len(items) != 29 or any(i["split"] != "dev" or i["verified"] != 1 for i in items):
        raise ValueError("only frozen dev29 is authorized")
    import hashlib
    if hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest() != OLD_PROMPT_SHA:
        raise ValueError("C1 prompt is not identical to AI-R4-001")
    settings, features = AppSettings(), V2FeatureSettings()
    llm = ExtractionSettings(_env_file=None, base_url=settings.openai_base_url,
                             api_key=settings.openai_api_key, model=settings.chat_primary_model)
    if llm.model != "qwen4-max" or llm.model != settings.chat_primary_model:
        raise ValueError("production model differs from frozen budget rate")
    aliases, records = load_fixed_inputs()
    code = {name: sha(ROOT / name) for name in CODE}
    if any(guard["mutable_code"][name].get("after_sha256") != sha(ROOT / name)
           for name in guard["mutable_code"]):
        raise ValueError("fix_guard code after-SHA is not recorded/current")
    secrets = [settings.openai_api_key, features.neo4j_password]

    def sanitized(value):
        text = str(value)
        for secret in secrets:
            if secret:
                text = text.replace(secret, "[REDACTED]")
        return text

    freeze = {
        "date": "2026-12-18", "review_method": "AI辅助审核", "review_entry": "AI-R4-003",
        "created_unix": time.time(), "item_ids": [i["id"] for i in items], "dev_sha256": sha(DEV),
        "test_sha256_read_only_guard": guard["test_sha256"], "R5_or_test_execution_authorized": False,
        "code_sha256": code, "component_sha256": code[CODE[0]],
        "runner_sha256": code["scripts/eval_text2cypher_dev_fix2.py"],
        "scorer_sha256": code["scripts/score_text2cypher_execution_fix.py"],
        "prompt_sha256": __import__("hashlib").sha256(SYSTEM_PROMPT.encode()).hexdigest(),
        "scoring_policy": SCORING_POLICY, "old_rescore_sha256": sha(PREV / "old_result_rescore.json"),
        "fix_guard_sha256_before_API": sha(OUT / "fix2_guard.json"),
        "model": llm.model, "temperature": llm.temperature, "disable_thinking": llm.disable_thinking,
        "max_output_tokens": llm.max_output_tokens, "max_logical_attempts": 2,
        "call_json_max_retries": 2, "call_json_retry_feedback": "Return one valid JSON object only.",
        "logical_attempt_policy": "one call_json invocation; invalid object returns immediately after internal retries; guard/DB repair unchanged",
        "max_total_API_requests": 87, "per_question_API_cap": None,
        "native_transport_policy": "call_json transport may retry up to five requests; second guard/DB attempt may add calls; global87 and budget gates always enforced",
        "hypothesis": "AI-R4-002 decline originates from prompt/retry changes rather than JSON contract fix",
        "recovery_threshold": {"ok_at_least": 15, "correct_at_least": 8, "executable_denominator": 29, "correctness_denominator": 26},
        "prompt_identical_to_AI_R4_001": True, "SDK_max_retries": 0, "template_fallback": False,
        "neo4j_uri": "bolt://127.0.0.1:7687", "graph": str(GRAPH.relative_to(ROOT)),
        "graph_sha256": {name: sha(GRAPH / name) for name in ["nodes.jsonl", "edges.jsonl"]},
        "gold_scoring_sha256": {name: sha(ROOT / name) for name in [
            "data/gold/measurements.csv", "data/gold/versions/r0-final-20261215-v1/measurements.csv",
            "data/gold/versions/r0-final-20261215-v1/measurement_provenance.jsonl"]},
        "budget_policy": {**budget_summary([]), "price_source": "outputs/eval/r5/batch2-20261216/prices.json",
                          "price_source_sha256": sha(ROOT / "outputs/eval/r5/batch2-20261216/prices.json"),
                          "input_CNY_per_million": 10, "output_CNY_per_million": 30,
                          "per_request_unknown_reserve": "UTF8 message bytes+1024 input token ceiling plus max_output_tokens; public frozen rate estimate, not invoice"},
        "quality_certified": False, "plan_acceptance_claimed": False,
    }
    # Atomic durable freeze precedes model construction and every API invocation.
    write(freeze_path, freeze)
    (OUT / "SYSTEM_PROMPT.txt").write_text(SYSTEM_PROMPT)
    for directory in [OUT / "questions", OUT / "usage"]:
        directory.mkdir()
    cases, calls = [], []
    current = {"item": None, "ceiling": None, "logical": 0, "last_prompt": None}
    question_calls, reads = [], []

    def sink(position, call):
        inputs, outputs = call.get("input_tokens"), call.get("output_tokens")
        known = type(inputs) is int and type(outputs) is int
        call.update(item_id=current["item"], request_ceiling_CNY=current["ceiling"], cost={
            "public_rate_estimate_CNY": (inputs * 10 + outputs * 30) / 1e6 if known else None,
            "unknown_usage_reserve_CNY": 0.0 if known else current["ceiling"],
            "vendor_invoice_CNY": None})
        call["latency_seconds"] = call.get("finished_unix", time.time()) - call["started_unix"]
        if position > len(calls):
            calls.append(call)
        else:
            calls[position - 1] = call
        write(OUT / "usage" / f"call-{position:04d}.json", call)
        write(OUT / "budget_live.json", budget_summary(calls))

    class ObservedBackend(OpenAICompatibleBackend):
        async def complete(self, messages):
            ceiling = (sum(len(m["content"].encode()) for m in messages) + 1024) * 10 / 1e6
            ceiling += llm.max_output_tokens * 30 / 1e6
            current["ceiling"] = ceiling
            if budget_summary(calls)["global_planning_total_CNY"] + ceiling > 800:
                raise UsagePersistenceError("budget_stop_before_API")
            if budget_summary(calls)["combined_R4_planning_CNY"] + ceiling > 50:
                raise UsagePersistenceError("R4_budget_stop_before_API")
            if len(calls) >= 87:
                raise UsagePersistenceError("authorized_87_request_limit")
            first_prompt = messages[1]["content"]
            if current["last_prompt"] != first_prompt:
                current["logical"] += 1
                current["last_prompt"] = first_prompt
            if current["logical"] > 2:
                raise UsagePersistenceError("two_logical_attempt_limit")
            started = time.perf_counter()
            event = {"item_id": current["item"], "logical_attempt": current["logical"], "API_index_within_question": len(question_calls) + 1,
                     "started_unix": time.time(), "request_ceiling_CNY": ceiling,
                     "messages": messages}
            try:
                content, usage = await super().complete(messages)
                event.update(response_text=content, finish_reason=usage.get("finish_reason"))
                return content, usage
            except Exception as error:
                event.update(error_type=type(error).__name__, error=sanitized(error))
                raise
            finally:
                event["latency_seconds"] = time.perf_counter() - started
                question_calls.append(event)

    class ObservedReader:
        def __init__(self, reader):
            self.reader = reader

        def read(self, cypher, parameters=None, *, timeout_s=10.0):
            start = time.perf_counter()
            event = {"cypher": cypher, "parameters": parameters}
            try:
                rows = self.reader.read(cypher, parameters, timeout_s=timeout_s)
                event["returned_rows"] = len(rows)
                return rows
            except Exception as error:
                event["error"] = sanitized(error)
                raise
            finally:
                event["latency_seconds"] = time.perf_counter() - start
                reads.append(event)

    reader = Neo4jGraphStore("bolt://127.0.0.1:7687", features.neo4j_user, features.neo4j_password)
    stop_reason = None
    try:
        counts = {"nodes": reader.read("MATCH (n) RETURN count(n) AS n")[0]["n"],
                  "edges": reader.read("MATCH ()-[r]->() RETURN count(r) AS n")[0]["n"],
                  "measurements": reader.read("MATCH (n:Measurement) RETURN count(n) AS n")[0]["n"]}
        write(OUT / "neo4j_preflight.json", {"status": "connected", "API_calls": 0, **counts})
        if counts != {"nodes": 51091, "edges": 106626, "measurements": 34942}:
            raise ValueError("live graph counts differ from authorized v2.4")
        component = Text2Cypher(ObservedBackend(llm, usage_component="text2cypher", request_scoped_client=True),
                                ObservedReader(reader), max_repairs=1)
        with capture_model_usage(sink=sink):
            for item in items:
                current["item"], question_calls, reads = item["id"], [], []
                current["logical"], current["last_prompt"] = 0, None
                start, before = time.perf_counter(), len(calls)
                try:
                    result = asdict(await component.run(item["question"]))
                except Exception as error:
                    result = {"question": item["question"], "cypher": None, "rows": [], "status": "error",
                              "attempts": current["logical"], "errors": [f"{type(error).__name__}: {sanitized(error)}"]}
                    if isinstance(error, UsagePersistenceError):
                        stop_reason = "budget_or_durable_usage_gate"
                result["errors"] = [sanitized(e) for e in result["errors"]]
                case = {"id": item["id"], "category": item["category"], **result,
                        "row_count": len(result["rows"]), "latency_seconds": time.perf_counter() - start,
                        "API_calls": question_calls, "neo4j_reads": reads,
                        "usage_positions": list(range(before + 1, len(calls) + 1)),
                        "review_method": "AI辅助审核", "review_entry": "AI-R4-003"}
                case["score"] = score_result(item, case, aliases, records)
                write(OUT / "questions" / f"{item['id']}.json", case)
                cases.append(case)
                print(f"{item['id']}: status={case['status']}; attempts={case['attempts']}; "
                      f"rows={case['row_count']}; correct={case['score']['correct']}; API_calls={len(question_calls)}", flush=True)
                if stop_reason:
                    break
    except Exception as error:
        stop_reason = f"{type(error).__name__}: {sanitized(error)}"
        write(OUT / "failure.json", {"error": stop_reason})
    finally:
        reader.close()
    if any(sha(ROOT / name) != digest for name, digest in code.items()):
        raise RuntimeError("frozen code changed during execution; preserve traces and stop")
    if sha(DEV) != DEV_SHA:
        raise RuntimeError("frozen dev changed during execution")
    report = {"date": "2026-12-18", "review_method": "AI辅助审核", "review_entry": "AI-R4-003",
              "quality_certified": False, "plan_acceptance_claimed": False, "scoring_policy": SCORING_POLICY,
              "freeze_sha256": sha(freeze_path), "expected_questions": 29, "executed_questions": len(cases),
              "stop_reason": stop_reason, "cases": cases, **summarize(cases, calls),
              "interpretation": interpretation(summarize(cases, calls)["metrics"]),
              "unrun_ids": [i["id"] for i in items if i["id"] not in {c["id"] for c in cases}],
              "R5_question_executions": 0, "test_executions": 0, "template_fallback_calls": 0}
    write(OUT / "text2cypher_dev_execution.json", report)
    (OUT / "text2cypher_dev_execution.md").write_text(render_report(report))
    rows = comparison_rows(cases)
    if rows:
        with (OUT / "comparison_with_AI-R4-001_and_002.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    group, budget = report["metrics"]["overall"], report["budget"]
    print(f"R4_C1: executed={len(cases)}/29; status_counts={json.dumps(group['status_counts'], separators=(',', ':'))}; "
          f"ok={group['ok']}/29; correct={group['correct']}/{group['correctness_denominator']}; "
          f"API_calls={budget['actual_API_requests']}; unknown_usage={budget['unknown_usage_calls']}; "
          f"public_rate_CNY={budget['known_public_rate_subtotal_CNY']:.7f}; vendor_invoice=unknown", flush=True)
    print(f"C1_preregistered: recovered={str(report['interpretation']['recovered']).lower()}; threshold_ok=15/29; threshold_correct=8/26; reruns=0", flush=True)
    return 0


def main():
    logging.getLogger("neo4j.notifications").setLevel(logging.ERROR)
    return asyncio.run(execute())


if __name__ == "__main__":
    raise SystemExit(main())
