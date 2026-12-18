"""One actual Text2Cypher component run over the frozen 29-item dev split.

Production backend/settings, native JSON/repair policy, real read-only Neo4j.
No template tool, test split, external judge, or answer is supplied to the model.
Scoring and budget policy are saved before the first call; rerunning existing
question traces is forbidden. Unknown usage and vendor invoices remain unknown.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import logging
import math
import os
import sys
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "outputs/eval/r4"
DEV = ROOT / "data/benchmark/v2/dev.jsonl"
GRAPH = ROOT / "data/kg/v2.4-material-hygiene"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path = Path(path)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(path)


def equal_number(actual, expected, tolerance=0):
    return (type(actual) in (int, float) and type(expected) in (int, float)
            and math.isfinite(actual) and math.isfinite(expected)
            and abs(actual - expected) <= abs(expected) * tolerance + 1e-9)


def norm(value):
    from backend.infrastructure.tools.record_lookup import norm as normalize
    return normalize(str(value or ""))


def row_matches(row, reference, aliases=None):
    """Conjoin sample, property, unit, value and every stated condition in one row."""
    material = norm(reference["material"])
    names = {norm(row.get("material")), norm(row.get("formula"))}
    if aliases is not None:
        names.update(aliases.get(row.get("material_id"), set()))
    if material not in names or row.get("property") != reference["property"]:
        return False
    if row.get("unit") != reference["unit"] or not equal_number(
        row.get("value"), reference["value"], reference.get("tolerance", .02)
    ):
        return False
    conditions = reference.get("conditions", {})
    if any(not equal_number(row.get(key), value) for key, value in conditions.items() if value is not None):
        return False
    # Earlier A007 acceptance explicitly rejects an unspecified aged-cycle answer.
    return "cycle_number" in conditions or row.get("cycle_number") is None


def paper_set(rows):
    return {r["paper_id"] for r in rows if isinstance(r.get("paper_id"), str) and r["paper_id"]}


def score_result(item, result, aliases=None, source_records=None):
    """Post-hoc deterministic score; transport/guard errors never count as refusal.

    Multiple unrelated rows invalidate an answer instead of accepting an oracle
    selection from a long list. Comparison questions accept exactly two matching
    source rows and their implied difference, or an explicit difference with
    supporting expected paper(s). Mechanism has no correctness denominator.
    """
    category, rows, status = item["category"], result.get("rows", []), result["status"]
    if category == "mechanism":
        return {"correct": None, "reason": "mechanism_not_applicable"}
    if category == "unanswerable":
        correct = status == "unanswerable" or (status == "ok" and not rows)
        return {"correct": correct, "reason": "null_cypher_or_empty_success" if correct else "no_valid_refusal"}
    if status != "ok" or not rows:
        return {"correct": False, "reason": "execution_failed_or_empty"}
    expected_papers = set(item.get("expected_papers", []))
    if expected_papers and paper_set(rows) != expected_papers:
        return {"correct": False, "reason": "publication_set_mismatch_or_missing"}
    if category == "numeric":
        reference = {**item["expected_record"], "tolerance": item["tolerance"]}
        matches = [row_matches(row, reference, aliases) for row in rows]
        return {"correct": all(matches), "reason": "all_rows_match_record" if all(matches) else "record_mismatch",
                "matching_rows": sum(matches)}
    if category == "aggregate" and item.get("expected_value") is not None:
        target, tol = item["expected_value"], item["tolerance"]
        references = [(source_records or {}).get(identity) for identity in item.get("source_record_ids", [])]
        paired = False
        if len(rows) == len(references) == 2 and all(references):
            paired = any(all(row_matches(rows[i], references[order[i]], aliases) for i in range(2))
                         for order in [(0, 1), (1, 0)])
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
            # Bind the requested quantity/conditions, not just a guessed paper ID.
            references = [(source_records or {}).get(identity) for identity in item.get("source_record_ids", [])]
            correct = correct and bool(references) and all(references) and all(
                any(row_matches(row, ref, aliases) for ref in references) for row in rows)
        return {"correct": bool(correct), "reason": "source_bound_set_match" if correct else "items_or_source_binding_mismatch"}
    return {"correct": False, "reason": "unsupported_scoring_category"}


def usage_cost(call, next_ceiling=0.0):
    inputs, outputs = call.get("input_tokens"), call.get("output_tokens")
    known = type(inputs) is int and type(outputs) is int
    return {"public_rate_estimate_CNY": (inputs * 10 + outputs * 30) / 1e6 if known else None,
            "unknown_usage_reserve_CNY": 0.0 if known else next_ceiling,
            "vendor_invoice_CNY": None}


def budget_summary(calls):
    started = [c for c in calls if c.get("status") != "blocked_before_invoke"]
    known = sum(c["cost"]["public_rate_estimate_CNY"] or 0 for c in started)
    reserve = sum(c["cost"]["unknown_usage_reserve_CNY"] for c in started)
    return {"actual_API_requests": len(started),
            "known_public_rate_subtotal_CNY": known,
            "unknown_usage_calls": sum(c.get("input_tokens") is None or c.get("output_tokens") is None for c in started),
            "unknown_usage_reserve_CNY": reserve,
            "batch_planning_total_CNY": known + reserve,
            "batch_public_rate_total_CNY": known if not any(
                c.get("input_tokens") is None or c.get("output_tokens") is None for c in started) else None,
            "historical_vendor_invoice_CNY": None, "vendor_invoice_CNY": None,
            "historical_planning_reservation_CNY": 750,
            "global_cap_CNY": 800, "batch_stop_CNY": 50,
            "global_planning_total_CNY": 750 + known + reserve}


def aggregate(cases):
    def group(rows):
        n = len(rows)
        eligible = [r for r in rows if r["score"]["correct"] is not None]
        correct = sum(r["score"]["correct"] for r in eligible)
        ok = sum(r["status"] == "ok" for r in rows)
        return {"total": n, "ok": ok, "executable_rate": ok / n if n else None,
                "correct": correct, "correctness_denominator": len(eligible),
                "result_accuracy": correct / len(eligible) if eligible else None,
                "status_counts": dict(Counter(r["status"] for r in rows))}
    return {"overall": group(cases), "by_category": {
        category: group([r for r in cases if r["category"] == category])
        for category in ["numeric", "aggregate", "multihop", "unanswerable", "mechanism"]}}


def load_scoring_inputs():
    nodes = [json.loads(line) for line in (GRAPH / "nodes.jsonl").read_text().splitlines()]
    aliases = {}
    for node in nodes:
        if node["_label"] == "Material":
            aliases[node["id"]] = {norm(v) for v in [node.get("label"), node.get("formula"),
                                                      node.get("canonical"), *(node.get("mentions") or [])] if v}
    records = {}
    provenance_path = ROOT / "data/gold/versions/r0-final-20261215-v1/measurement_provenance.jsonl"
    identities = {r["data_record_index_1_based"]: r["record_id"] for r in
                  [json.loads(line) for line in provenance_path.read_text().splitlines()]}
    with (ROOT / "data/gold/measurements.csv").open(encoding="utf-8-sig", newline="") as stream:
        for index, row in enumerate(csv.DictReader(stream), 1):
            identity = identities[index]
            conditions = {}
            for name in ["c_rate", "current_density_mA_g", "voltage_low_V", "voltage_high_V", "cycle_number", "temperature_C"]:
                if row.get(name):
                    conditions[name] = float(row[name])
            records[identity] = {"material": row.get("material_mention", row.get("material", "")),
                                 "property": row["property"], "value": float(row["value"]),
                                 "unit": row["unit"], "conditions": conditions, "tolerance": .02}
    return aliases, records


async def execute(out):
    from backend.config.settings import AppSettings
    from backend.config.v2_features import V2FeatureSettings
    from backend.infrastructure.ai.model_usage import UsagePersistenceError, capture_model_usage
    from backend.infrastructure.graph.kg_store import Neo4jGraphStore
    from backend.infrastructure.ingestion.llm_extraction.client import OpenAICompatibleBackend
    from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
    from backend.infrastructure.tools.text2cypher import SYSTEM_PROMPT, Text2Cypher

    if (out / "text2cypher_execution_freeze.json").exists():
        raise FileExistsError("this dev component execution has already been frozen; do not rerun")
    out.mkdir(parents=True, exist_ok=True)
    items = [json.loads(line) for line in DEV.read_text().splitlines()]
    if len(items) != 29 or any(r["split"] != "dev" or r["verified"] != 1 for r in items):
        raise ValueError("only frozen verified dev29 is authorized")
    settings, features = AppSettings(), V2FeatureSettings()
    llm = ExtractionSettings(_env_file=None, base_url=settings.openai_base_url,
                             api_key=settings.openai_api_key, model=settings.chat_primary_model)
    if llm.model != settings.chat_primary_model or llm.model != "qwen4-max":
        raise ValueError("resolved production model differs from frozen planning rate")
    secrets = [settings.openai_api_key, features.neo4j_password]

    def sanitized(value):
        text = str(value)
        for secret in secrets:
            if secret:
                text = text.replace(secret, "[REDACTED]")
        return text

    aliases, records = load_scoring_inputs()
    freeze = {"date": "2026-12-18", "scope": "Text2Cypher_component_only_real_model_real_Neo4j_dev_only",
              "model": llm.model, "max_output_tokens": llm.max_output_tokens,
              "disable_thinking": llm.disable_thinking, "temperature": llm.temperature,
              "neo4j_uri": "bolt://127.0.0.1:7687", "dev_sha256": sha(DEV),
              "script_sha256": sha(__file__), "prompt_sha256": hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest(),
              "graph_nodes_sha256": sha(GRAPH / "nodes.jsonl"), "graph_edges_sha256": sha(GRAPH / "edges.jsonl"),
              "scoring_source_sha256": sha(ROOT / "data/gold/measurements.csv"),
              "scoring_provenance_sha256": sha(ROOT / "data/gold/versions/r0-final-20261215-v1/measurement_provenance.jsonl"),
              "production_component_sha256": sha(ROOT / "backend/infrastructure/tools/text2cypher.py"),
              "item_ids": [r["id"] for r in items], "template_fallback": False,
              "max_repairs": 1, "native_call_json_policy_unchanged": True,
              "row_validator": None, "attempt_semantics": "native logical attempts; API requests logged individually including native retries",
              "quality_certified": False, "plan_acceptance_claimed": False,
              "review_method": "AI辅助审核", "review_entry": "AI-R4-001",
              "budget_policy": {"global_cap_CNY": 800, "historical_planning_reservation_CNY": 750,
                  "batch_stop_CNY": 50, "historical_invoice": None,
                  "historical_reservation_is_not_spend": True,
                  "explanation": "750 is a conservative planning envelope for ALL earlier work, including R5 unknown reserves; not a measured balance or invoice. Each new request is gated against the remaining50 at frozen public rates. Actual global billing cannot be certified without invoice.",
                  "input_CNY_per_million": 10, "output_CNY_per_million": 30,
                  "price_source": "outputs/eval/r5/batch2-20261216/prices.json",
                  "price_source_sha256": sha(ROOT / "outputs/eval/r5/batch2-20261216/prices.json"),
                  "invoice_unknown_not_zero": True},
              "scoring_policy": "single-row-conjunction/all-returned-rows; exact paper set; 2% relative values; exact stated conditions; unspecified cycle requires null; source pairs for differences; unanswerable requires actual null or successful empty read; mechanism NA"}
    write(out / "text2cypher_execution_freeze.json", freeze)
    cases, calls = [], []
    current = {"item": None, "ceiling": 0.0}

    def sink(position, call):
        call.update(item_id=current["item"], cost=usage_cost(call, current["ceiling"]))
        if position > len(calls):
            calls.append(call)
        else:
            calls[position - 1] = call
        write(out / "usage" / f"call-{position:04d}.json", call)
        write(out / "budget_live.json", budget_summary(calls))

    class ObservedBackend(OpenAICompatibleBackend):
        async def complete(self, messages):
            # UTF-8 byte count +1024 is a conservative input-token ceiling for
            # byte-BPE plus protocol wrappers; include growing repair messages.
            ceiling = (sum(len(m["content"].encode("utf-8")) for m in messages) + 1024) * 10 / 1e6
            ceiling += llm.max_output_tokens * 30 / 1e6
            current["ceiling"] = ceiling
            if budget_summary(calls)["global_planning_total_CNY"] + ceiling > 800:
                raise UsagePersistenceError("global_planning_budget_stop_before_API")
            started = time.perf_counter()
            event = {"item_id": current["item"], "started_unix": time.time(),
                     "input_token_ceiling_method": "UTF8_bytes_plus1024", "request_ceiling_CNY": ceiling}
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
            started = time.perf_counter()
            event = {"cypher": cypher}
            try:
                rows = self.reader.read(cypher, parameters, timeout_s=timeout_s)
                event["returned_rows"] = len(rows)
                return rows
            except Exception as error:
                event["error"] = sanitized(error)
                raise
            finally:
                event["latency_seconds"] = time.perf_counter() - started
                reads.append(event)

    for directory in [out / "usage", out / "questions"]:
        directory.mkdir(exist_ok=True)
    reader = Neo4jGraphStore("bolt://127.0.0.1:7687", features.neo4j_user, features.neo4j_password)
    stop_reason = None
    try:
        counts = {
            "nodes": reader.read("MATCH (n) RETURN count(n) AS n")[0]["n"],
            "edges": reader.read("MATCH ()-[r]->() RETURN count(r) AS n")[0]["n"],
            "measurements": reader.read("MATCH (n:Measurement) RETURN count(n) AS n")[0]["n"],
        }
        write(out / "component_neo4j_preflight.json", {"status": "connected", **counts, "model_API_calls": 0})
        if counts != {"nodes": 51091, "edges": 106626, "measurements": 34942}:
            raise ValueError("live graph counts differ from authorized v2.4")
        backend = ObservedBackend(llm, usage_component="text2cypher", request_scoped_client=True)
        component = Text2Cypher(backend, ObservedReader(reader))
        with capture_model_usage(sink=sink):
            for item in items:
                current["item"] = item["id"]
                question_calls, reads = [], []
                started, before = time.perf_counter(), len(calls)
                try:
                    # Only the frozen question text reaches the component.
                    result = asdict(await component.run(item["question"]))
                except Exception as error:
                    result = {"question": item["question"], "cypher": None, "rows": [], "status": "error",
                              "attempts": None, "errors": [f"{type(error).__name__}: {sanitized(error)}"],
                              "attempts_unknown_reason": "native run raised before returning result"}
                    if isinstance(error, UsagePersistenceError):
                        stop_reason = "usage_persistence_or_budget_gate"
                result["errors"] = [sanitized(v) for v in result["errors"]]
                case = {"id": item["id"], "category": item["category"], **result,
                        "row_count": len(result["rows"]), "latency_seconds": time.perf_counter() - started,
                        "API_calls": question_calls, "neo4j_reads": reads,
                        "usage_positions": list(range(before + 1, len(calls) + 1)),
                        "score": score_result(item, result, aliases, records)}
                write(out / "questions" / f"{item['id']}.json", case)
                cases.append(case)
                print(f"{item['id']}: status={case['status']}; attempts={case['attempts']}; "
                      f"rows={case['row_count']}; correct={case['score']['correct']}; API_calls={len(question_calls)}", flush=True)
                if stop_reason:
                    break
    except Exception as error:
        stop_reason = f"{type(error).__name__}: {sanitized(error)}"
        write(out / "component_failure.json", {"error": stop_reason})
    finally:
        reader.close()
    report = {"review_method": "AI辅助审核", "review_entry": "AI-R4-001",
              "quality_certified": False, "plan_acceptance_claimed": False,
              "protocol": "outputs/eval/r4/text2cypher_execution_freeze.json",
              "expected_questions": 29, "executed_questions": len(cases),
              "unrun_ids": [r["id"] for r in items if r["id"] not in {c["id"] for c in cases}],
              "stop_reason": stop_reason, "metrics": aggregate(cases), "budget": budget_summary(calls),
              "cases": cases, "template_fallback_calls": 0, "R5_test_executions": 0,
              "limitations": ["同一已用于开发的dev29；非盲评、非正式R5系统重跑。",
                              "status=ok为查询实际执行成功，含0行，不等于答对。",
                              "实际生产组件保留原有JSON/修复重试；无题级重跑或挑选。",
                              "历史与本批平台账单未知；费用为冻结公开单价估算及显式未知预留。",
                              "评分为AI辅助确定性核对；机理3题不进入结果正确率分母。",
                              "结果正确率要求材料/属性/值/单位/条件和来源，非只看数值或纸面Cypher。"]}
    write(out / "text2cypher_dev_execution.json", report)
    lines = ["# Text2Cypher真实dev执行（AI-R4-001）", "",
             "AI辅助审核；quality_certified=false；plan_acceptance_claimed=false。",
             "真实生产chat_primary模型qwen4-max与bolt://127.0.0.1:7687的v2.4；只调用Text2Cypher.run，不含模板回退。",
             "可执行率=status=ok/总题数（成功执行0行也算可执行）；结果正确率排除机理类3题。", "",
             "|类别|总题数|ok|可执行率|正确/适用|结果正确率|", "|---|---:|---:|---:|---:|---:|"]
    for name, group in [("overall", report["metrics"]["overall"]), *report["metrics"]["by_category"].items()]:
        lines.append(f"|{name}|{group['total']}|{group['ok']}|{group['executable_rate']}|"
                     f"{group['correct']}/{group['correctness_denominator']}|{group['result_accuracy']}|")
    lines += ["", "预算与用量：`" + json.dumps(report["budget"], ensure_ascii=False) + "`。", "",
              *report["limitations"], "", f"stop_reason={stop_reason}; 未运行={report['unrun_ids']}。", "",
              "逐题status、attempts、全部模型草稿、Cypher、errors、行与延迟见questions/；逐请求真实用量见usage/。", ""]
    (out / "text2cypher_dev_execution.md").write_text("\n".join(lines))
    overall = report["metrics"]["overall"]
    print(f"Text2Cypher: executed={len(cases)}/29; ok={overall['ok']}/{overall['total']}; "
          f"correct={overall['correct']}/{overall['correctness_denominator']}; "
          f"API_calls={report['budget']['actual_API_requests']}; "
          f"unknown_usage={report['budget']['unknown_usage_calls']}; "
          f"public_rate_CNY={report['budget']['known_public_rate_subtotal_CNY']:.7f}", flush=True)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=OUT)
    args = parser.parse_args(argv)
    logging.getLogger("neo4j.notifications").setLevel(logging.ERROR)
    return asyncio.run(execute(args.out_dir))


if __name__ == "__main__":
    sys.exit(main())
