"""Append batch3/4 catch-up and batch5 metrics without rewriting historical rows."""
from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/eval/r2b/batch5-20261218"
COMMAND = "python scripts/append_batch5_ledger.py"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(name):
    return json.loads((ROOT / name).read_text())


def csv_rows(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def build_rows():
    rows, provenance = [], []

    def add(metric, value, unit, source, pointer, entry, status="measured-ai-assisted-not-certified"):
        if isinstance(value, bool):
            value = str(value).lower()
        elif value is None:
            value = "unknown"
        row = {"metric": metric + "_20261218", "value": str(value), "unit": unit,
               "source_command": COMMAND, "source_file": source, "date": "2026-12-18",
               "used_in": f"批次5补记；{pointer}；AI辅助审核+{entry}；quality_certified=false",
               "status": status}
        rows.append(row)
        provenance.append({"metric": row["metric"], "source_file": source, "source_sha256": sha(ROOT / source),
                           "source_pointer": pointer, "value": value})

    def numeric_tree(prefix, value, source, pointer, entry):
        if isinstance(value, dict):
            for key, child in value.items():
                numeric_tree(prefix + "_" + key, child, source, pointer + "/" + key, entry)
        elif isinstance(value, list):
            for i, child in enumerate(value):
                if type(child) in (int, float) or child is None:
                    numeric_tree(prefix + "_" + str(i), child, source, pointer + "/" + str(i), entry)
        elif type(value) in (int, float, bool) or value is None:
            unit = "CNY" if "CNY" in prefix else "ratio" if any(s in prefix for s in ["accuracy", "coverage", "wilson", "rate", "recall"]) else "count_or_flag"
            status = "unknown-not-zero" if value is None else "measured-ai-assisted-not-certified"
            if "reserve" in prefix or "reservation" in prefix or "planning" in prefix:
                status = "planning-reserve-not-spend-not-vendor-invoice"
            if "public_rate" in prefix and value is not None:
                status = "observed-token-public-rate-estimate-not-vendor-invoice"
            add(prefix, value, unit, source, pointer, entry, status)

    source = "outputs/eval/r2b/figure_type_ai_review.json"
    figure = read(source)
    for key in ["n", "correct", "present", "missing", "accuracy", "coverage", "present_only_accuracy", "wilson95", "by_family"]:
        numeric_tree("batch3_r2b_figure_type_" + key, figure[key], source, "/" + key, "AI-R2B-001")
    source = "outputs/eval/r2/error_review.csv"
    errors = csv_rows(source)
    verdicts = Counter(r["verdict"] for r in errors)
    for verdict, suffix in [("确认错误", "confirmed"), ("匹配口径误报", "matching_false_alarm"),
                            ("金标问题", "gold_issue"), ("证据不足", "insufficient_evidence")]:
        add("batch3_r2_error_review_" + suffix, verdicts[verdict], "rows", source,
            f"count(verdict={verdict})", "AI-R2-001")
    add("batch3_r2_error_review_rows", len(errors), "rows", source, "row_count", "AI-R2-001")
    source = "outputs/eval/r2/error_review_summary.csv"
    for i, row in enumerate(csv_rows(source)):
        add(f"batch3_r2_error_stratum_{i:02d}", row["count"], "rows", source,
            f"row[{i}]:{row['category']}×{row['verdict']}×{row['root_cause']}", "AI-R2-001")
    source = "outputs/eval/r3b/regex_vs_llm_holdout.json"
    r3b = read(source)
    for key in ["holdout_rows", "sensitivity_holdout_rows", "ambiguous_rows_in_table", "holdout_papers", "comparison_estimable"]:
        numeric_tree("batch4_r3b_" + key, r3b[key], source, "/" + key, "AI-R3B-001")
    for i, group in enumerate(r3b["coverage"]):
        prefix = "batch4_r3b_" + "_".join(group[k] for k in ["scope", "task", "source"])
        numeric_tree(prefix, group, source, f"/coverage/{i}", "AI-R3B-001")
    numeric_tree("batch4_r3b_training", r3b["training"], source, "/training", "AI-R3B-001")
    source = "outputs/eval/r3b/shap_mechanism_review.csv"
    shap = csv_rows(source)
    judgments = Counter(r["judgment"] for r in shap)
    add("batch4_shap_reviewed", len(shap), "features", source, "row_count", "AI-R3B-001")
    for judgment, suffix in [("保留原值并写理由", "retained"), ("排除并写理由", "excluded_interpretations")]:
        add("batch4_shap_" + suffix, judgments[judgment], "features", source,
            f"count(judgment={judgment})", "AI-R3B-001")
    source = "outputs/eval/r3b/shap_mechanism_checks.json"
    for task, group in read(source)["tasks"].items():
        for key in ["population_rows", "sample_rows", "actual_seed", "max_additivity_error", "max_mean_abs_importance_error"]:
            numeric_tree(f"batch4_shap_{task}_{key}", group[key], source, f"/tasks/{task}/{key}", "AI-R3B-001")
    source = "outputs/eval/r4b/holdout_hit_at_k.json"
    r4b = read(source)
    for key in ["recommendation_ready", "cutoff", "material_observations", "observations_by_time", "claim_status",
                "verified_pre_cutoff_candidates", "explicit_pre_cutoff_controls", "verified_heldout_targets",
                "rankable_targets", "hit_at_3", "hit_at_5"]:
        numeric_tree("batch4_r4b_" + key, r4b[key], source, "/" + key, "AI-R4B-001")
    for key, papers in r4b["papers_by_time"].items():
        add("batch4_r4b_papers_" + key, len(papers), "papers", source, "/papers_by_time/" + key + ":length", "AI-R4B-001")
    source = "outputs/eval/r4b/case_studies.json"
    cases = read(source)
    # Preserve null Hit rates instead of reporting 0% when there is no valid target.
    if isinstance(cases, dict) and isinstance(cases.get("cases"), list):
        add("batch4_r4b_case_studies", len(cases["cases"]), "cases", source, "/cases:length", "AI-R4B-001")
    elif isinstance(cases, list):
        add("batch4_r4b_case_studies", len(cases), "cases", source, ":length", "AI-R4B-001")
    source = "outputs/eval/r2b/batch5-20261218/retrieval_comparison.json"
    retrieval = read(source)
    for name, result in retrieval["methods"].items():
        for key in ["queries", "macro_recall_at_5", "ranked_queries"]:
            numeric_tree(f"batch5_r2b_{name}_{key}", result[key], source, f"/methods/{name}/{key}", "AI-R2B-002")
        for i, case in enumerate(result["cases"]):
            for key in ["relevant", "hits", "recall_at_5"]:
                numeric_tree(f"batch5_r2b_{name}_{case['query_id']}_{key}", case[key], source,
                             f"/methods/{name}/cases/{i}/{key}", "AI-R2B-002")
    source = "outputs/eval/r2b/caption_pairing_ai_review.json"
    pairing = read(source)
    for key in ["n", "correct", "incorrect", "accuracy", "wilson95", "by_family", "external_model_API_calls"]:
        numeric_tree("batch5_r2b_caption_pairing_" + key, pairing[key], source, "/" + key, "AI-R2B-002")
    source = "outputs/eval/r4/text2cypher_dev_execution.json"
    component = read(source)
    numeric_tree("batch5_r4_text2cypher", component["metrics"], source, "/metrics", "AI-R4-001")
    numeric_tree("batch5_r4_text2cypher_budget", component["budget"], source, "/budget", "AI-R4-001")
    for i, case in enumerate(component["cases"]):
        for key in ["row_count", "attempts", "latency_seconds"]:
            numeric_tree(f"batch5_r4_{case['id']}_{key}", case[key], source, f"/cases/{i}/{key}", "AI-R4-001")
    main_metrics = {"batch3_r2b_figure_type_accuracy_20261218", "batch4_r3b_comparison_estimable_20261218",
                    "batch4_r4b_recommendation_ready_20261218", "batch5_r4_text2cypher_overall_executable_rate_20261218"}
    main = [r for r in rows if r["metric"] in main_metrics]
    if len(main) != 4 or len({r["metric"] for r in rows}) != len(rows):
        raise ValueError("ledger metric identity collision")
    return main, [r for r in rows if r["metric"] not in main_metrics], provenance


def main():
    guard = read("outputs/eval/r2b/batch5-20261218/batch5_guard.json")
    additions, details, provenance = build_rows()
    targets = [("outputs/thesis/numbers.csv", additions), ("outputs/thesis/numbers_detail.csv", details)]
    for name, rows in targets:
        if sha(ROOT / name) != guard["prior_ledger_sha256"][name]:
            raise ValueError("ledger changed since batch5 start: " + name)
        old = csv_rows(name)
        if old != guard["prior_ledger_rows"][name]:
            raise ValueError("historical ledger row changed")
        existing = {r["metric"] for r in old}
        if existing.intersection(r["metric"] for r in rows):
            raise ValueError("duplicate appended metric")
    for name, rows in targets:
        old_bytes = (ROOT / name).read_bytes()
        if not old_bytes.endswith(b"\n"):
            raise ValueError("append requires existing newline; do not rewrite history")
        fields = list(guard["prior_ledger_rows"][name][0])
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n")
        writer.writerows(rows)
        new_bytes = old_bytes + buffer.getvalue().encode("utf-8")
        if name.endswith("/numbers.csv") and len(new_bytes.splitlines()) > 150:
            raise ValueError("main ledger physical line limit exceeded")
        (ROOT / name).write_bytes(new_bytes)
    report = {"historical_rows_changed": 0, "historical_order_changed": 0,
              "main_added": len(additions), "detail_added": len(details),
              "main_data_rows": len(csv_rows("outputs/thesis/numbers.csv")),
              "main_physical_lines": len((ROOT / "outputs/thesis/numbers.csv").read_bytes().splitlines()),
              "new_rows": provenance}
    (OUT / "ledger_append_provenance.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(f"ledger: main_added={len(additions)}; detail_added={len(details)}; "
          f"main_data_rows={report['main_data_rows']}; main_physical_lines={report['main_physical_lines']}; historical_rows_changed=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
