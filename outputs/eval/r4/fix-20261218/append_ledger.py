"""Append only AI-R4-002 detail metrics, preserving main ledger and all old rows."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
OUT = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build_rows():
    path = OUT / "text2cypher_dev_execution.json"
    report = json.loads(path.read_text())
    command = "/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/eval_text2cypher_dev_fix.py"
    rows, provenance = [], []

    def add(name, value, unit, source, pointer, status="measured-ai-assisted-not-certified"):
        if value is None:
            text = "unknown"
            status = "unknown-not-zero"
        elif isinstance(value, bool):
            text = str(value).lower()
        else:
            text = str(value)
        rows.append({"metric": "r4_fix_AI_R4_002_" + name + "_20261218", "value": text,
                     "unit": unit, "source_command": command, "source_file": str(source.relative_to(ROOT)),
                     "date": "2026-12-18", "used_in": "AI辅助审核+AI-R4-002；" + pointer + "; quality_certified=false",
                     "status": status})
        provenance.append({"metric": rows[-1]["metric"], "source_file": rows[-1]["source_file"],
                           "source_sha256": sha(source), "source_pointer": pointer, "value": value})

    for category, metrics in [("overall", report["metrics"]["overall"]),
                               *report["metrics"]["by_category"].items()]:
        for key in ["total", "ok", "executable_rate", "correct", "correctness_denominator", "result_accuracy"]:
            pointer = "/metrics/" + ("overall" if category == "overall" else "by_category/" + category) + "/" + key
            add(category + "_" + key, metrics[key], "ratio" if "rate" in key or "accuracy" in key else "questions", path, pointer)
        for state, count in metrics["status_counts"].items():
            add(category + "_status_" + state, count, "questions", path,
                "/metrics/" + ("overall" if category == "overall" else "by_category/" + category) + "/status_counts/" + state)
    for key in ["nonempty_questions", "logical_attempts"]:
        add(key, report["metrics"][key], "count", path, "/metrics/" + key)
    for key, value in report["budget"].items():
        status = "observed-token-public-rate-estimate-not-vendor-invoice" if "public_rate" in key else "measured-ai-assisted-not-certified"
        if any(term in key for term in ["reserve", "reservation", "planning"]):
            status = "planning-reserve-not-spend-not-vendor-invoice"
        if "cap" in key or "stop" in key:
            status = "user-authorized-existing-budget-gate"
        add("budget_" + key, value, "CNY" if key.endswith("CNY") else "count_or_flag", path, "/budget/" + key, status)
    usage_paths = sorted((OUT / "usage").glob("call-*.json"))
    totals_path = OUT / "usage_totals.json"
    totals = json.loads(totals_path.read_text())
    for token in ["input_tokens", "output_tokens", "total_tokens"]:
        values = [json.loads(p.read_text())[token] for p in usage_paths]
        total = sum(values) if all(type(v) is int for v in values) else None
        if totals[token] != total:
            raise ValueError("usage totals disagree with raw calls")
        add(token, total, "tokens", totals_path, "/" + token)
    old_path = OUT / "old_result_rescore.json"
    old = json.loads(old_path.read_text())
    add("old_rescore_changed", old["changed_count"], "questions", old_path, "/changed_count")
    add("old_rescored_correct", old["new_metrics"]["overall"]["correct"], "questions", old_path, "/new_metrics/overall/correct")
    for i, case in enumerate(report["cases"]):
        for key in ["attempts", "row_count", "latency_seconds"]:
            add(case["id"] + "_" + key, case[key], "seconds" if "seconds" in key else "count", path, f"/cases/{i}/{key}")
        add(case["id"] + "_correct", case["score"]["correct"], "boolean_or_NA", path, f"/cases/{i}/score/correct")
    if len({r["metric"] for r in rows}) != len(rows):
        raise ValueError("new metric name collision")
    return rows, provenance


def main():
    guard = json.loads((OUT / "fix_guard.json").read_text())
    detail = ROOT / "outputs/thesis/numbers_detail.csv"
    main_ledger = ROOT / "outputs/thesis/numbers.csv"
    if (OUT / "ledger_provenance.json").exists():
        raise FileExistsError("ledger append already recorded")
    if sha(detail) != guard["prior_detail_sha256"] or sha(main_ledger) != guard["protected_sha256"]["outputs/thesis/numbers.csv"]:
        raise ValueError("ledger changed before authorized append")
    rows, provenance = build_rows()
    before = detail.read_bytes()
    if not before.endswith(b"\n"):
        raise ValueError("historical ledger has no terminal newline")
    with detail.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields, old_rows = reader.fieldnames, list(reader)
    if old_rows != guard["prior_detail_rows"] or {r["metric"] for r in rows} & {r["metric"] for r in old_rows}:
        raise ValueError("historical row changed or metric already exists")
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=fields, lineterminator="\n")
    writer.writerows(rows)
    detail.write_bytes(before + text.getvalue().encode())
    data = {"main_changed": 0, "historical_detail_rows_changed": 0, "detail_added": len(rows),
            "before_detail_sha256": guard["prior_detail_sha256"], "after_detail_sha256": sha(detail),
            "rows": provenance}
    (OUT / "ledger_provenance.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(f"fix_ledger: main_changed=0; detail_added={len(rows)}; historical_detail_rows_changed=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
