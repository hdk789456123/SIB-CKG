"""Enforce the frozen explicit-null refusal rule on actual component traces.

Text2Cypher's native status also calls exhausted non-object JSON attempts
unanswerable. Preserve that native status/output, but do not credit malformed
responses as valid null-Cypher refusals. No API, query, prompt or reference edits.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

from scripts.eval_text2cypher_dev import (
    DEV,
    OUT,
    aggregate,
    load_scoring_inputs,
    score_result,
    write,
)


def explicit_null_refusal(case):
    responses = [c["response_text"] for c in case.get("API_calls", []) if "response_text" in c]
    if not responses:
        return False
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", responses[-1].strip(), flags=re.IGNORECASE)
    try:
        payload = json.loads(raw)
    except (ValueError, RecursionError):
        return False
    return isinstance(payload, dict) and "cypher" in payload and payload["cypher"] is None


def schema_issues(case):
    issues = []
    for i, call in enumerate(case.get("API_calls", []), 1):
        if "response_text" not in call:
            continue
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", call["response_text"].strip(), flags=re.IGNORECASE)
        try:
            payload = json.loads(raw)
            issue = None if isinstance(payload, dict) and "cypher" in payload and (
                payload["cypher"] is None or isinstance(payload["cypher"], str)) else "response_not_cypher_object"
        except (ValueError, RecursionError):
            issue = "invalid_JSON_response"
        if issue:
            issues.append({"question_API_call": i, "error": issue})
    return issues


def corrected_cases(cases, items=None, aliases=None, source_records=None):
    corrected = json.loads(json.dumps(cases))
    changes = []
    for case in corrected:
        original_score = dict(case["score"])
        if items is not None:
            case["score"] = score_result(items[case["id"]], case, aliases, source_records)
        case["response_schema_issues"] = schema_issues(case)
        if case["category"] == "unanswerable" and case["status"] == "unanswerable":
            valid = explicit_null_refusal(case)
            if not valid and case["score"]["correct"]:
                case["native_status_score_before_explicit_null_check"] = original_score
                case["score"] = {"correct": False, "reason": "native_unanswerable_from_nonobject_or_invalid_payload"}
            case["explicit_null_cypher_observed"] = valid
        if original_score != case["score"]:
            changes.append({"id": case["id"], "before": original_score, "after": case["score"]})
    return corrected, changes


def render(report):
    lines = ["# Text2Cypher真实dev执行（AI-R4-001）", "",
             "review_method=AI辅助审核；quality_certified=false；plan_acceptance_claimed=false。",
             "真实生产chat_primary=qwen4-max；真实只读bolt://127.0.0.1:7687、v2.4图；冻结dev29逐题一次，无模板回退。",
             "可执行率=status=ok/29（成功查询0行也计ok）；结果正确率排除机理3题，分母26。",
             "材料、属性、单位、容差内值和题面条件须在同一返回行满足，额外不相关行不作oracle挑选。",
             "不可答须真实返回显式null cypher或成功查询0行；非对象/非法JSON被组件叫作unanswerable时仍计错。", "",
             "|类别|总题数|ok|可执行率|正确/适用|结果正确率|", "|---|---:|---:|---:|---:|---:|"]
    for name, group in [("overall", report["metrics"]["overall"]), *report["metrics"]["by_category"].items()]:
        rate = f"{group['executable_rate']:.4f}" if group["executable_rate"] is not None else "N/A"
        accuracy = f"{group['result_accuracy']:.4f}" if group["result_accuracy"] is not None else "N/A"
        lines.append(f"|{name}|{group['total']}|{group['ok']}|{rate}|"
                     f"{group['correct']}/{group['correctness_denominator']}|{accuracy}|")
    lines += ["", "|题号|原生status|attempts|返回行|correct|评分依据|", "|---|---|---:|---:|---|---|"]
    for case in report["cases"]:
        lines.append(f"|{case['id']}|{case['status']}|{case['attempts']}|{case['row_count']}|"
                     f"{case['score']['correct']}|{case['score']['reason']}|")
    lines += ["", "预算与真实用量摘要：`" + json.dumps(report["budget"], ensure_ascii=False) + "`。", "",
              "历史750元是保守规划预留，不是实测余额；本批50元停止门与全局800元门逐请求检查。平台历史及本批账单均unknown，不能证明实际累计账单未越线。",
              "usage/逐请求保留真实token、finish_reason、延迟和公开价估算；questions/保留原始状态、草稿、错误和Neo4j读取；没有题级重试。",
              "原始执行摘要见native_component_summary.json；评分修正显式null判据与Material:id/原生_key身份映射，不改status/attempts/rows/模型输出，差异见scoring_correction.json。",
              "材料匹配仅使用图中既有label/formula/mentions别名。A017的NVP(γ=0)不在别名表中，按当前契约计错；不临时拆括号或以答案补别名。", "",
              *report["limitations"], "", f"stop_reason={report['stop_reason']}; 未运行={report['unrun_ids']}。", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=OUT)
    args = parser.parse_args(argv)
    out = args.out_dir
    raw_path = out / "native_component_summary.json"
    path = out / "text2cypher_dev_execution.json"
    if (out / "scoring_correction.json").exists():
        raise FileExistsError("explicit-null correction already frozen")
    if not raw_path.exists():
        shutil.copyfile(path, raw_path)
    report = json.loads(raw_path.read_text())
    aliases, records = load_scoring_inputs()
    # Neo4j rows return _key (mat:...), whereas JSONL IDs include Material:.
    # Keep both exact identities; never invent/expand a material nickname.
    aliases.update({key.removeprefix("Material:"): value for key, value in list(aliases.items())})
    items = {r["id"]: r for r in [json.loads(line) for line in DEV.read_text().splitlines()]}
    cases, changes = corrected_cases(report["cases"], items, aliases, records)
    report.update(cases=cases, metrics=aggregate(cases),
                  schema_invalid_API_responses=sum(len(c["response_schema_issues"]) for c in cases),
                  explicit_null_score_corrections=sum(c["id"].startswith("D") for c in changes),
                  material_identity_score_corrections=sum(not c["id"].startswith("D") for c in changes),
                  scoring_implementation="scripts/score_text2cypher_execution.py")
    write(path, report)
    (out / "text2cypher_dev_execution.md").write_text(render(report))
    write(out / "scoring_correction.json", {
        "reason": "enforce pre-call rule: explicit null or successful empty query; correct JSONL Material:id to Neo4j _key mapping for existing aliases",
        "changes": changes, "native_questions_or_status_changes": 0, "model_API_calls": 0, "database_queries": 0,
        "native_summary_sha256": hashlib.sha256(raw_path.read_bytes()).hexdigest(),
        "scored_summary_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "scorer_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "question_files_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((out / "questions").glob("*.json"))}})
    group, budget = report["metrics"]["overall"], report["budget"]
    print(f"Text2Cypher scored: executed={report['executed_questions']}/29; ok={group['ok']}/29; "
          f"correct={group['correct']}/{group['correctness_denominator']}; invalid_null_corrections={report['explicit_null_score_corrections']}; "
          f"material_id_corrections={report['material_identity_score_corrections']}; "
          f"API_calls={budget['actual_API_requests']}; unknown_usage={budget['unknown_usage_calls']}; "
          f"public_rate_CNY={budget['known_public_rate_subtotal_CNY']:.7f}; vendor_invoice=unknown")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
