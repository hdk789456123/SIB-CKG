"""Summarize actual pilot usage and explicitly provisional S4-based extrapolations."""

import csv
import hashlib
import io
import json
import re
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.infrastructure.eval.usage_io import reconcile_usage_directory  # noqa: E402

BASE = ROOT / "outputs/eval/r5/batch2-20261215"
PILOT = BASE / "cost_pilot_10"


def write_csv(path, rows):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    path.write_text(out.getvalue(), encoding="utf-8-sig")


def quantile(values, fraction):
    values = sorted(values)
    pos = (len(values) - 1) * fraction
    low, high = int(pos), min(int(pos) + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (pos - low)


def main():
    run = PILOT / "run"
    manifest = json.loads((run / "run_manifest.json").read_text())
    assert manifest["status"] in {"completed", "completed_with_operational_errors"}, manifest["status"]
    items = [json.loads(line) for line in (PILOT / "benchmark.jsonl").read_text().splitlines()]
    assert len(items) == 10 and all(item["split"] == "dev" for item in items)
    prices = json.loads((PILOT / "prices.json").read_text())["models"]
    usage = reconcile_usage_directory(run / "model_usage")
    paths = sorted((run / "model_usage").glob("*/*.json"))
    failed_lengths = [p for p in paths if json.loads(p.read_text()).get("error_type") == "LengthFinishReasonError"]
    log_path = PILOT / "runtime.log"
    raw_log = log_path.read_text() if log_path.exists() else ""
    # Sequential runtime logs preserve SDK exception usage that the legacy
    # observer lost. Recover only when the full one-to-one inventory matches.
    observed = list(re.finditer(r"LengthFinishReasonError: .*?CompletionUsage\(completion_tokens=(\d+), prompt_tokens=(\d+), total_tokens=(\d+)", raw_log))
    recovered = {}
    if len(observed) == len(failed_lengths):
        for path, match in zip(failed_lengths, observed, strict=True):
            output, input_, total_ = match.groups()
            assert int(output) + int(input_) == int(total_)
            recovered[str(path)] = {"input_tokens": int(input_), "output_tokens": int(output), "total_tokens": int(total_),
                                    "runtime_log_line": raw_log.count("\n", 0, match.start()) + 1}
    (PILOT / "exception_usage_recovery.json").write_text(json.dumps({"method": "one-to-one ordered failed LengthFinishReasonError calls and SDK exception usage lines; original ledger is unchanged", "runtime_log": str(log_path.relative_to(ROOT)), "runtime_log_sha256": hashlib.sha256(raw_log.encode()).hexdigest(), "recoveries": recovered}, indent=2) + "\n")
    per_call, per_question = [], []
    known_cost = 0
    for position, item in enumerate(items, 1):
        trace = json.loads((run / f"traces/{position:04d}.json").read_text())
        inputs, outputs, total, known, costs, unknown_n, unknown_upper = 0, 0, 0, True, [], 0, 0.0
        for path in sorted((run / f"model_usage/q{position:04d}").glob("*.json")):
            call = json.loads(path.read_text())
            recovery = recovered.get(str(path))
            if recovery:
                call = {**call, **recovery}
            rate = prices.get(call["model"])
            assert rate is not None, f"no verified price for model {call['model']}"
            cost = None
            in_rate, out_rate = None, None
            if rate is not None and call["input_tokens"] is not None and call["output_tokens"] is not None:
                if "busy_input" in rate:
                    hour = datetime.fromtimestamp(call["finished_unix"], ZoneInfo("Asia/Shanghai")).hour
                    band = "idle" if hour >= 22 or hour < 8 else "busy"
                    in_rate, out_rate = rate[f"{band}_input"], rate[f"{band}_output"]
                else:
                    in_rate, out_rate = rate["input"], rate["output"]
                cost = (call["input_tokens"] * in_rate + call["output_tokens"] * out_rate) / 1_000_000
                costs.append(cost)
                known_cost += cost
            else:
                known = False
                unknown_n += 1
                if rate is not None:
                    # Input may be at most the public 1M-token context; configured
                    # output cap is 8192. This is a model-call ceiling, not an
                    # assertion about hidden provider activity or the final bill.
                    ri = rate.get("input", rate.get("busy_input"))
                    ro = rate.get("output", rate.get("busy_output"))
                    unknown_upper += ri + 8192 * ro / 1_000_000
            if any(call[k] is None for k in ["input_tokens", "output_tokens", "total_tokens"]):
                known = False
            else:
                inputs += call["input_tokens"]
                outputs += call["output_tokens"]
                total += call["total_tokens"]
            per_call.append({"item_id": item["id"], "category": item["category"], "model": call["model"], "component": call["component"],
                             "status": call["status"], "input_tokens": call["input_tokens"], "output_tokens": call["output_tokens"],
                             "total_tokens": call["total_tokens"], "input_rate_CNY_per_million": in_rate, "output_rate_CNY_per_million": out_rate,
                             "public_list_estimate_CNY": cost, "vendor_invoice_CNY": None,
                             "usage_recovered_from_sdk_exception": recovery is not None,
                             "source_usage_file": str(path.relative_to(ROOT))})
        per_question.append({"item_id": item["id"], "category": item["category"], "status": trace["status"],
                             "model_calls": len(trace["model_calls"]), "input_tokens": inputs if known else None,
                             "output_tokens": outputs if known else None, "total_tokens": total if known else None,
                             "public_list_estimate_CNY": sum(costs) if known else None, "latency_seconds": trace["elapsed_seconds"],
                             "known_input_tokens": inputs, "known_output_tokens": outputs, "known_total_tokens": total,
                             "known_public_list_subtotal_CNY": sum(costs), "unknown_usage_calls": unknown_n,
                             "public_rate_ceiling_with_unknown_calls_CNY": sum(costs) + unknown_upper,
                             "vendor_invoice_CNY": None})
    # An explicitly hypothetical budget scenario, kept separate from observed
    # usage: missing calls take the mean of observed calls of the same model
    # and component. Connection failures are not a random sample, so this is
    # neither an unbiased estimate nor an invoice/upper bound.
    scenario_complete = True
    for call in per_call:
        peers = [r for r in per_call if r["model"] == call["model"]
                 and r["component"] == call["component"]
                 and r["public_list_estimate_CNY"] is not None]
        call["scenario_reference_calls"] = len(peers)
        for observed_key, scenario_key in (
            ("total_tokens", "scenario_tokens"),
            ("public_list_estimate_CNY", "scenario_CNY"),
        ):
            value = call[observed_key]
            if value is None and peers:
                value = statistics.mean(r[observed_key] for r in peers)
            call[scenario_key] = value
            scenario_complete &= value is not None
    for question in per_question:
        calls = [r for r in per_call if r["item_id"] == question["item_id"]]
        question["scenario_tokens"] = sum(r["scenario_tokens"] for r in calls) if scenario_complete else None
        question["scenario_CNY"] = sum(r["scenario_CNY"] for r in calls) if scenario_complete else None
    write_csv(PILOT / "per_call.csv", per_call)
    write_csv(PILOT / "per_question.csv", per_question)
    fully_known = all(r["total_tokens"] is not None and r["public_list_estimate_CNY"] is not None for r in per_question)
    test = [json.loads(line) for line in (ROOT / "data/benchmark/v2/test.jsonl").read_text().splitlines()]
    category_counts = Counter(item["category"] for item in test)
    forecast = []
    weighted_cost, weighted_tokens, weighted_lower, weighted_upper = 0.0, 0.0, 0.0, 0.0
    scenario_weighted = 0.0
    for category, n in category_counts.items():
        sample = [r for r in per_question if r["category"] == category]
        mean_token = statistics.mean(r["total_tokens"] for r in sample) if fully_known else None
        mean_cost = statistics.mean(r["public_list_estimate_CNY"] for r in sample) if fully_known else None
        lower = statistics.mean(r["known_public_list_subtotal_CNY"] for r in sample)
        upper = statistics.mean(r["public_rate_ceiling_with_unknown_calls_CNY"] for r in sample)
        forecast.append({"category": category, "pilot_questions": len(sample), "test_questions": n, "mean_tokens": mean_token,
                         "mean_public_list_estimate_CNY": mean_cost, "projected_S4_95_CNY": mean_cost * n if mean_cost is not None else None,
                         "S4_known_subtotal_projection_CNY": lower * n, "S4_unknown_call_ceiling_projection_CNY": upper * n})
        weighted_lower += lower * n
        weighted_upper += upper * n
        if scenario_complete:
            scenario_weighted += statistics.mean(r["scenario_CNY"] for r in sample) * n
        if fully_known:
            weighted_cost += mean_cost * n
            weighted_tokens += mean_token * n
    write_csv(PILOT / "forecast_by_category.csv", forecast)
    summary = {"pilot_questions": 10, "system": "S4", "split": "dev", "usage": usage,
               "known_public_list_cost_subtotal_CNY": known_cost,
               "public_list_estimated_cost_CNY": known_cost if fully_known else None,
               "vendor_invoice_CNY": None, "historical_vendor_total_CNY": None,
               "mean_input_tokens": statistics.mean(r["input_tokens"] for r in per_question) if fully_known else None,
               "mean_output_tokens": statistics.mean(r["output_tokens"] for r in per_question) if fully_known else None,
               "mean_total_tokens": statistics.mean(r["total_tokens"] for r in per_question) if fully_known else None,
               "known_mean_total_tokens_lower_bound": statistics.mean(r["known_total_tokens"] for r in per_question),
               "known_mean_input_tokens_lower_bound": statistics.mean(r["known_input_tokens"] for r in per_question),
               "known_mean_output_tokens_lower_bound": statistics.mean(r["known_output_tokens"] for r in per_question),
               "known_total_tokens_after_exception_recovery": sum(r["known_total_tokens"] for r in per_question),
               "exception_usage_recovered_calls": len(recovered),
               "unknown_usage_after_recovery_calls": sum(r["unknown_usage_calls"] for r in per_question),
               "S4_test95_known_subtotal_projection_CNY": weighted_lower,
               "S4_test95_unknown_call_ceiling_projection_CNY": weighted_upper,
               "all13_S4_known_subtotal_projection_CNY": weighted_lower * 13,
               "all13_S4_unknown_call_ceiling_projection_CNY": weighted_upper * 13,
               "scenario_pilot_CNY": sum(r["scenario_CNY"] for r in per_question) if scenario_complete else None,
               "scenario_mean_tokens": statistics.mean(r["scenario_tokens"] for r in per_question) if scenario_complete else None,
               "scenario_S4_test95_CNY": scenario_weighted if scenario_complete else None,
               "scenario_all13_S4_proxy_CNY": scenario_weighted * 13 if scenario_complete else None,
               "scenario_all13_with_50pct_reserve_CNY": scenario_weighted * 13 * 1.5 if scenario_complete else None,
               "scenario_assumption": "Unknown calls imputed with observed same-model same-component means; nonrandom failures make this hypothetical, not measured usage, an upper bound, or a healthy-run estimate. Original unknown cells stay null.",
               "mean_cost_CNY": known_cost / 10 if fully_known else None,
               "latency_p50_seconds": quantile([r["latency_seconds"] for r in per_question], 0.5),
               "latency_p95_seconds": quantile([r["latency_seconds"] for r in per_question], 0.95),
               "operational_errors": sum(r["status"] != "completed" for r in per_question),
               "S4_test95_category_weighted_tokens": weighted_tokens if fully_known else None,
               "S4_test95_category_weighted_estimate_CNY": weighted_cost if fully_known else None,
               "all13_test95_S4_proxy_estimate_CNY": weighted_cost * 13 if fully_known else None,
               "all13_S4_proxy_with_50_percent_reserve_CNY": weighted_cost * 13 * 1.5 if fully_known else None,
               "forecast_method": "Two S4 dev items per category, weighted by frozen test category counts; multiply by 13 as a planning proxy, not measured cost of other systems or a guaranteed upper bound. 50% reserve is a planning assumption, not a confidence interval.",
               "full_run_authorized": False, "retry_policy": "No failed pilot item is rerun."}
    (PILOT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(f"pilot_questions=10; model_calls={usage['invocations']}; known_usage={usage['known_usage_n']}; unknown_usage={usage['unknown_usage_n']}; operational_errors={summary['operational_errors']}")
    print(f"mean_input_tokens={summary['mean_input_tokens']}; mean_output_tokens={summary['mean_output_tokens']}; mean_total_tokens={summary['mean_total_tokens']}")
    print(f"known_mean_tokens_lower_bound={summary['known_mean_total_tokens_lower_bound']}; recovered_calls={len(recovered)}; still_unknown_calls={summary['unknown_usage_after_recovery_calls']}")
    print(f"pilot_public_list_estimate_CNY={summary['public_list_estimated_cost_CNY']}; vendor_invoice=unknown")
    print(f"S4_test95_weighted_estimate_CNY={summary['S4_test95_category_weighted_estimate_CNY']}; all13_S4_proxy_CNY={summary['all13_test95_S4_proxy_estimate_CNY']}; with_50pct_reserve_CNY={summary['all13_S4_proxy_with_50_percent_reserve_CNY']}")
    print(f"all13_known_subtotal_projection_CNY={weighted_lower * 13}; all13_unknown_call_ceiling_projection_CNY={weighted_upper * 13}; healthy_run_forecast=not_certified")
    print(f"hypothetical_mean_tokens={summary['scenario_mean_tokens']}; hypothetical_all13_CNY={summary['scenario_all13_S4_proxy_CNY']}; hypothetical_with_50pct_reserve_CNY={summary['scenario_all13_with_50pct_reserve_CNY']}")


if __name__ == "__main__":
    main()
