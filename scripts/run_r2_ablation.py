"""Run the R2 ablation A-D and write one thesis-ready table (plan v2, R2).

Groups (same model, same prompt):

* **A** regex baseline      – predictions exported by ``export_regex_baseline.py``
* **B** LLM, body text only – ``extract_llm.py --modalities text``
* **C** LLM + tables + captions – default routing
* **D** C + numeric grounding – score the same run's ``predictions_grounded.jsonl``

Each group is scored with ``eval_extraction.py`` (strict + relaxed, per-property,
per-family, combined-mention bucket) and summarised in ``ablation.csv``.

ADR-10: the test split is opened once. The script refuses to start a second run for the
same split/modalities unless ``--force`` is given, so an accidental rerun cannot silently
replace the recorded numbers.

Usage:
    python scripts/run_r2_ablation.py --split test --dry-run     # print the commands
    python scripts/run_r2_ablation.py --split test               # B, C, D + A, then the table
    python scripts/run_r2_ablation.py --split test --evaluate-only  # re-score existing runs
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUNS_DIR = PROJECT_ROOT / "outputs/runs"
def regex_predictions(split: str) -> Path:
    """Regex baseline for ``split``, falling back to the legacy all-corpus export.

    The legacy export only covers the old P001-P100 corpus, so a split written by
    ``export_regex_baseline_gold.py`` wins when it exists.
    """
    per_split = PROJECT_ROOT / f"outputs/eval/regex_baseline/{split}/predictions.jsonl"
    return per_split if per_split.exists() else REGEX_PRED

FIELDS = [
    "group", "description", "split", "run_id", "pred_path", "n_gold", "n_pred",
    "tp", "fp", "fn", "precision", "recall", "f1", "f1_ci_low", "f1_ci_high",
    "dedup_f1", "all_conditions_correct", "combined_hit_rate",
    "api_calls", "cache_hits", "prompt_tokens", "completion_tokens", "cost_cny", "duration_s",
]


def run(command: list[str], *, dry_run: bool) -> None:
    printable = " ".join(command)
    print(f"  $ {printable}")
    if dry_run:
        return
    subprocess.run(command, cwd=PROJECT_ROOT, check=True)


def latest_run(prefix: str) -> Path | None:
    candidates = sorted(
        path for path in RUNS_DIR.glob(f"*_{prefix}") if (path / "manifest.json").exists()
    )
    return candidates[-1] if candidates else None


def evaluate(pred: Path, split: str, out_dir: Path, *, dry_run: bool) -> dict[str, object] | None:
    run(
        [
            sys.executable, "scripts/eval_extraction.py",
            "--pred", str(pred.relative_to(PROJECT_ROOT)),
            "--split", split,
            "--out-dir", str(out_dir.relative_to(PROJECT_ROOT)),
        ],
        dry_run=dry_run,
    )
    if dry_run:
        return None
    return json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))


def manifest_of(run_dir: Path | None) -> dict[str, object]:
    if run_dir is None:
        return {}
    return json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))


def row(
    group: str,
    description: str,
    split: str,
    report: dict[str, object] | None,
    run_dir: Path | None,
    pred: Path,
) -> dict[str, object]:
    manifest = manifest_of(run_dir)
    if report is None:
        return {"group": group, "description": description, "split": split,
                "run_id": run_dir.name if run_dir else "", "pred_path": str(pred)}
    strict = report["strict"]  # type: ignore[index]
    micro = strict["micro"]  # type: ignore[index]
    ci = strict.get("bootstrap_95ci") or {}  # type: ignore[union-attr]
    dedup = report.get("dedup") or {}
    dedup_micro = (dedup.get("strict") or {}).get("micro", {}) if isinstance(dedup, dict) else {}
    combined = report.get("combined") or {}
    return {
        "group": group,
        "description": description,
        "split": split,
        "run_id": run_dir.name if run_dir else "",
        "pred_path": str(pred.relative_to(PROJECT_ROOT)),
        "n_gold": report.get("n_gold"),
        "n_pred": report.get("n_pred"),
        "tp": micro.get("tp"),
        "fp": micro.get("fp"),
        "fn": micro.get("fn"),
        "precision": micro.get("precision"),
        "recall": micro.get("recall"),
        "f1": micro.get("f1"),
        "f1_ci_low": ci.get("f1_ci_low"),
        "f1_ci_high": ci.get("f1_ci_high"),
        "dedup_f1": dedup_micro.get("f1"),
        "all_conditions_correct": strict.get("conditions", {}).get("all_conditions_correct"),  # type: ignore[union-attr]
        "combined_hit_rate": combined.get("hit_rate"),
        "api_calls": manifest.get("api_calls"),
        "cache_hits": manifest.get("cache_hits"),
        "prompt_tokens": manifest.get("prompt_tokens"),
        "completion_tokens": manifest.get("completion_tokens"),
        "cost_cny": manifest.get("cost_cny"),
        "duration_s": manifest.get("duration_s"),
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", default="test", choices=["dev", "test"])
    parser.add_argument("--prompt-version", default="extract_v2")
    parser.add_argument("--out", default="outputs/eval/r2")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--evaluate-only", action="store_true")
    parser.add_argument("--force", action="store_true", help="allow a second extraction run")
    args = parser.parse_args(argv[1:])

    out_dir = PROJECT_ROOT / args.out
    names = {"B": f"r2_{args.split}_B_text", "C": f"r2_{args.split}_C_routed"}
    runs = {key: latest_run(name) for key, name in names.items()}

    if not args.evaluate_only:
        for key, name in names.items():
            if runs[key] is not None and not args.force:
                print(f"已有 {key} 组运行 {runs[key].name}；ADR-10 规定 {args.split} 只跑一次，"
                      f"确需重跑加 --force")
                continue
            command = [
                sys.executable, "scripts/extract_llm.py",
                "--gold-split", args.split,
                "--prompt-version", args.prompt_version,
                "--run-name", name,
                "--concurrency", str(args.concurrency),
            ]
            if key == "B":
                command += ["--modalities", "text"]
            run(command, dry_run=args.dry_run)
            if not args.dry_run:
                runs[key] = latest_run(name)

    rows: list[dict[str, object]] = []
    groups = [
        ("A", "regex baseline", regex_predictions(args.split), None),
        ("B", "LLM, body text only", None, runs["B"]),
        ("C", "LLM + tables + captions", None, runs["C"]),
        ("D", "C + numeric grounding", None, runs["C"]),
    ]
    for key, description, fixed_pred, run_dir in groups:
        if key == "A":
            pred = fixed_pred
        elif run_dir is None:
            print(f"跳过 {key}：没有找到运行目录")
            continue
        elif key == "D":
            pred = run_dir / "predictions_grounded.jsonl"
        else:
            pred = run_dir / "predictions.jsonl"
        assert pred is not None
        if not pred.exists() and not args.dry_run:
            print(f"跳过 {key}：缺少 {pred}")
            continue
        report = evaluate(pred, args.split, out_dir / key, dry_run=args.dry_run)
        rows.append(row(key, description, args.split, report, run_dir, pred))

    if args.dry_run:
        return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    table = out_dir / "ablation.csv"
    with table.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"\n写入 {table.relative_to(PROJECT_ROOT)}")
    for entry in rows:
        print(
            f"  {entry['group']}  F1={entry.get('f1')}  P={entry.get('precision')}  "
            f"R={entry.get('recall')}  cost={entry.get('cost_cny')}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
