"""Offline paired QA comparison with complete source and scoring contract checks."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.infrastructure.eval.figures import _rename_new_directory
from backend.infrastructure.eval.qa_runner import compare, load_benchmark, load_results, summarize


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def compare_files(benchmark: Path, results_a: Path, results_b: Path, out_dir: Path, *, qualitative_mechanism: bool = False) -> dict:
    if out_dir.exists() or out_dir.is_symlink():
        raise FileExistsError("comparison output directory already exists")
    paths = {"benchmark": benchmark, "results_a": results_a, "results_b": results_b}
    hashes = {name: _sha(path) for name, path in paths.items()}
    items = load_benchmark(benchmark)
    a, b = load_results(results_a), load_results(results_b)
    categories = {"mechanism"} if qualitative_mechanism else frozenset()
    summary_a = summarize(items, a, qualitative_categories=categories)
    summary_b = summarize(items, b, qualitative_categories=categories)
    comparison = compare(a, b, qualitative_categories=categories)
    report = {
        "schema": "qa_bound_comparison_v1", "paired_n": comparison["paired_n"],
        "executed_paired_n": len(items), "mechanism_qualitative_only": qualitative_mechanism,
        "input_paths": {name: str(path.resolve()) for name, path in paths.items()},
        "input_sha256": hashes, "benchmark_content_sha256": summary_a["benchmark_content_sha256"],
        "benchmark_contract_sha256": summary_a["benchmark_contract_sha256"],
        "comparison": comparison, "quality_certified": False, "human_judge_calibrated": False,
        "score_scope": "deterministic_scoring_including_legacy_keyword_proxies",
        "api_calls": 0, "gpu_training": False,
    }
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}-", dir=out_dir.parent))
    try:
        _json(staging / "summary_a.json", summary_a)
        _json(staging / "summary_b.json", summary_b)
        with (staging / "paired_results.csv").open("w", encoding="utf-8-sig", newline="") as f:
            columns = ["item_id", "category", "a_correct", "b_correct", "a_error", "b_error",
                       "a_latency_s", "b_latency_s", "a_known_tokens", "b_known_tokens"]
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            for left, right in zip(a, b, strict=True):
                writer.writerow({"item_id": left.item_id, "category": left.category,
                    "a_correct": left.correct, "b_correct": right.correct,
                    "a_error": left.error, "b_error": right.error,
                    "a_latency_s": left.latency_s, "b_latency_s": right.latency_s,
                    "a_known_tokens": left.cost_tokens, "b_known_tokens": right.cost_tokens})
        (staging / "REPORT.md").write_text(
            "# Bound QA comparison\n\n"
            f"Compared {comparison['paired_n']} quantitative pairs from {len(items)} complete, aligned questions: {a[0].system_name} vs {b[0].system_name}.\n\n"
            f"Accuracy difference (A minus B): {comparison['accuracy_diff_a_minus_b']}; "
            f"95% paired bootstrap interval: {comparison['diff_ci95']}; "
            f"two-sided exact McNemar p: {comparison['p_value']}.\n\n"
            "All saved answers and citations were replayed through the bound deterministic scorer. "
            "Missing questions, changed references and altered scores were rejected. "
            "These numbers do not establish human approval, semantic rubric quality or judge calibration. "
            "Unknown token usage remains null and no monetary cost is inferred.\n", encoding="utf-8")
        report["artifacts_sha256"] = {p.name: _sha(p) for p in staging.iterdir() if p.is_file()}
        _json(staging / "manifest.json", report)
        if {name: _sha(path) for name, path in paths.items()} != hashes:
            raise ValueError("comparison input changed during validation")
        _rename_new_directory(staging, out_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", type=Path, required=True)
    parser.add_argument("--results-a", type=Path, required=True)
    parser.add_argument("--results-b", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--qualitative-mechanism", action="store_true")
    args = parser.parse_args(argv)
    def guard(event, arguments):
        if event in {"socket.connect", "socket.getaddrinfo"}:
            raise RuntimeError("paired QA comparison is offline-only")
    sys.addaudithook(guard)
    try:
        report = compare_files(args.benchmark, args.results_a, args.results_b, args.out_dir, qualitative_mechanism=args.qualitative_mechanism)
    except (ValueError, OSError, TypeError) as error:
        parser.exit(2, f"QA comparison rejected: {error}\n")
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
