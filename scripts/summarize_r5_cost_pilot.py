"""Summarize actual pilot usage and explicitly provisional S4-based extrapolations."""

import csv
import io
import json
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
    per_call, per_question = [], []
    known_cost = 0
    for position, item in enumerate(items, 1):
        trace = json.loads((run / f"traces/{position:04d}.json").read_text())
        inputs, outputs, total, known, costs = 0, 0, 0, True, []
        for path in sorted((run / f"model_usage/q{position:04d}").glob("*.json")):
            call = json.loads(path.read_text())
            rate = prices.get(call["model"])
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
                             "source_usage_file": str(path.relative_to(ROOT))})
        per_question.append({"item_id": item["id"], "category": item["category"], "status": trace["status"],
                             "model_calls": len(trace["model_calls"]), "input_tokens": inputs if known else None,
                             "output_tokens": outputs if known else None, "total_tokens": total if known else None,
                             "public_list_estimate_CNY": sum(costs) if known else None, "latency_seconds": trace["elapsed_seconds"],
                             "vendor_invoice_CNY": None})
    write_csv(PILOT / "per_call.csv", per_call)
    write_csv(PILOT / "per_question.csv", per_question)
    fully_known = all(r["total_tokens"] is not None and r["public_list_estimate_CNY"] is not None for r in per_question)
    test = [json.loads(line) for line in (ROOT / "data/benchmark/v2/test.jsonl").read_text().splitlines()]
    category_counts = Counter(item["category"] for item in test)
    forecast = []
    weighted_cost, weighted_tokens = 0.0, 0.0
    for category, n in category_counts.items():
        sample = [r for r in per_question if r["category"] == category]
        mean_token = statistics.mean(r["total_tokens"] for r in sample) if fully_known else None
        mean_cost = statistics.mean(r["public_list_estimate_CNY"] for r in sample) if fully_known else None
        forecast.append({"category": category, "pilot_questions": len(sample), "test_questions": n, "mean_tokens": mean_token,
                         "mean_public_list_estimate_CNY": mean_cost, "projected_S4_95_CNY": mean_cost * n if mean_cost is not None else None})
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
    print(f"pilot_public_list_estimate_CNY={summary['public_list_estimated_cost_CNY']}; vendor_invoice=unknown")
    print(f"S4_test95_weighted_estimate_CNY={summary['S4_test95_category_weighted_estimate_CNY']}; all13_S4_proxy_CNY={summary['all13_test95_S4_proxy_estimate_CNY']}; with_50pct_reserve_CNY={summary['all13_S4_proxy_with_50_percent_reserve_CNY']}")


if __name__ == "__main__":
    main()
