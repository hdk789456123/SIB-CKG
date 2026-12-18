"""Score frozen original-image AI labels; this is not the human-review contract.

Missing predictions count as incorrect in the full denominator. No model or
evaluation runner is imported. The reference column keeps its legacy human_type
name, but annotator, disclosure and quality flags always identify AI review.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[1]
REVIEW_METHOD = "AI辅助审核"
REVIEW_ENTRY = "AI-R2B-001"
FIGURE_TYPES = frozenset((
    "xrd", "gcd", "cv", "eis", "rate", "cycling", "sem", "tem", "xps", "xas",
    "schematic", "dsc_tga", "other",
))
DEFAULT_PREDICTIONS = (
    ROOT / "outputs/figures/20261213-r2b-qwen-figure-v1-sample100-completion/figures.jsonl"
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wilson(correct: int, total: int) -> list[float] | None:
    if total == 0:
        return None
    z = NormalDist().inv_cdf(0.975)
    p = correct / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total**2)) / denominator
    return [max(0.0, center - half), min(1.0, center + half)]


def metrics(cases: list[dict]) -> dict:
    n = len(cases)
    present = sum(case["prediction_present"] for case in cases)
    correct = sum(case["correct"] for case in cases)
    return {
        "n": n, "correct": correct, "present": present, "missing": n - present,
        "accuracy": correct / n if n else None,
        "coverage": present / n if n else None,
        "present_only_accuracy": correct / present if present else None,
        "wilson95": wilson(correct, n),
        "present_only_wilson95": wilson(correct, present),
    }


def score_rows(labels: list[dict], predictions: list[dict]) -> dict:
    """Reject duplicate identities and ambiguous/undisclosed reference labels."""
    if not labels:
        raise ValueError("empty AI reference")
    reference = {}
    ids = set()
    for row in labels:
        identity = row["image_sha256"]
        sample_id = row["sample_id"]
        if not identity or identity in reference or not sample_id or sample_id in ids:
            raise ValueError("duplicate or empty reference identity")
        if row.get("human_type") not in FIGURE_TYPES:
            raise ValueError("unlabelled or invalid reference type: " + sample_id)
        if row.get("annotator") != REVIEW_METHOD or REVIEW_ENTRY not in row.get("notes", ""):
            raise ValueError("AI review disclosure missing: " + sample_id)
        if not row.get("family"):
            raise ValueError("reference family missing: " + sample_id)
        reference[identity] = row
        ids.add(sample_id)

    predicted = {}
    for row in predictions:
        identity = row["image_sha256"]
        if identity in predicted:
            raise ValueError("duplicate prediction identity")
        if identity not in reference:
            raise ValueError("prediction outside frozen reference")
        if row.get("paper_id") != reference[identity]["paper_id"]:
            raise ValueError("prediction paper/image binding differs")
        description = row.get("description")
        label = description.get("figure_type") if isinstance(description, dict) else None
        if label not in FIGURE_TYPES:
            raise ValueError("invalid predicted type")
        predicted[identity] = label

    cases = []
    for identity, row in reference.items():
        label = predicted.get(identity)
        cases.append({
            "sample_id": row["sample_id"], "image_sha256": identity,
            "family": row["family"], "reference_type": row["human_type"],
            "predicted_type": label, "prediction_present": identity in predicted,
            "correct": label == row["human_type"],
        })
    return {
        "quality_certified": False, "plan_acceptance_claimed": False,
        "review_method": REVIEW_METHOD, "review_entry": REVIEW_ENTRY,
        "reference_scope": "frozen_original_image_AI_review",
        "metric_interpretation": "与AI辅助原图标签的一致率；不是人工标注精度或质量认证。",
        "missing_prediction_policy": "incorrect_in_full_denominator",
        **metrics(cases),
        "missing_sample_ids": [c["sample_id"] for c in cases if not c["prediction_present"]],
        "by_family": {family: metrics([c for c in cases if c["family"] == family])
                      for family in sorted({c["family"] for c in cases})},
        "reference_label_counts": dict(sorted(Counter(r["human_type"] for r in labels).items())),
        "cases": cases,
    }


def markdown(report: dict) -> str:
    ci = report["wilson95"]
    lines = [
        "# 图类型AI辅助审核结果（AI-R2B-001）", "",
        "review_method=AI辅助审核；quality_certified=false；plan_acceptance_claimed=false。",
        "逐张查看100个image_path原图后冻结标签；本表为模型预测与AI参考标签的一致率，不是人工标注认证。",
        "Wilson区间是固定分层样本的描述性区间，未校正同论文图像相关性。",
        f"准确率：{report['correct']}/{report['n']} = {report['accuracy']:.4f}；"
        f"Wilson95% [{ci[0]:.4f}, {ci[1]:.4f}]。",
        f"覆盖率：{report['present']}/{report['n']} = {report['coverage']:.4f}；"
        f"present-only：{report['correct']}/{report['present']} = {report['present_only_accuracy']:.4f}。",
        "缺预测按未命中计：" + ", ".join(report["missing_sample_ids"]) + "。", "",
        "| family | n | present | correct | accuracy | present-only | Wilson95% |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for family, group in report["by_family"].items():
        low, high = group["wilson95"]
        present_rate = group["present_only_accuracy"]
        present_text = f"{present_rate:.4f}" if present_rate is not None else "unknown"
        lines.append(f"| {family} | {group['n']} | {group['present']} | {group['correct']} | "
                     f"{group['accuracy']:.4f} | {present_text} | [{low:.4f}, {high:.4f}] |")
    lines += ["", report["classification_policy"], "", report["pre_review_prediction_exposure"], "",
              "标签冻结后不依据预测修改；混合面板、other边界及单一AI判断带来参考偏差。",
              "原表、标签及预测SHA与逐图结果保存在同名JSON和figure_types_freeze.json。", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, default=ROOT / "data/gold/figure_types.csv")
    parser.add_argument("--predictions", type=Path, default=DEFAULT_PREDICTIONS)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "outputs/eval/r2b")
    args = parser.parse_args(argv)
    freeze = json.loads((args.out_dir / "figure_types_freeze.json").read_text())
    original = args.out_dir / "figure_types_original.csv"
    if sha256(args.labels) != freeze["labeled_csv_sha256"]:
        raise ValueError("frozen labels changed")
    if sha256(original) != freeze["original_csv_sha256"]:
        raise ValueError("prelabel snapshot changed")
    if sha256(args.out_dir / "visual_labels_before_scoring.json") != freeze["visual_decisions_sha256"]:
        raise ValueError("visual decisions changed")
    with args.labels.open(encoding="utf-8-sig", newline="") as handle:
        labels = list(csv.DictReader(handle))
    with original.open(encoding="utf-8-sig", newline="") as handle:
        before = list(csv.DictReader(handle))
    if len(labels) != len(before) or len(labels) != freeze["visually_viewed_original_images"]:
        raise ValueError("reference count differs from visual review")
    for old, new in zip(before, labels, strict=True):
        if {k: v for k, v in old.items() if k not in {"human_type", "annotator", "notes"}} != {
            k: v for k, v in new.items() if k not in {"human_type", "annotator", "notes"}
        }:
            raise ValueError("nonlabel reference field changed")
        if sha256(Path(new["image_path"])) != new["image_sha256"]:
            raise ValueError("original image changed")
    predictions = [json.loads(line) for line in args.predictions.read_text().splitlines() if line.strip()]
    report = score_rows(labels, predictions)
    report.update({
        "labels_file": str(args.labels.relative_to(ROOT)),
        "labels_sha256": sha256(args.labels),
        "predictions_file": str(args.predictions.relative_to(ROOT)),
        "predictions_sha256": sha256(args.predictions),
        "original_csv_sha256": sha256(original),
        "classification_policy": freeze["classification_policy"],
        "pre_review_prediction_exposure": freeze["pre_review_prediction_exposure"],
    })
    (args.out_dir / "figure_type_ai_review.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.out_dir / "figure_type_ai_review.md").write_text(markdown(report), encoding="utf-8")
    low, high = report["wilson95"]
    print(f"accuracy={report['correct']}/{report['n']}={report['accuracy']:.4f}; "
          f"coverage={report['present']}/{report['n']}={report['coverage']:.4f}; "
          f"present_only_accuracy={report['present_only_accuracy']:.6f}; "
          f"Wilson95=[{low:.4f},{high:.4f}]")
    for family, group in report["by_family"].items():
        print(f"family={family}; correct={group['correct']}/{group['n']}; accuracy={group['accuracy']:.4f}")
    print("quality_certified=false; plan_acceptance_claimed=false; review_method=AI辅助审核; review_entry=AI-R2B-001")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
