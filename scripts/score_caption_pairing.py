"""Summarize the frozen, individually viewed AI caption-pairing decisions.

This consumes visual decisions and does not infer labels from captions or model
predictions. It never edits the gold CSV or invokes a model.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from scripts.score_figure_types import wilson

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "outputs/eval/r2b"
POLICY = ("逐张查看image_path原图并与解析器caption对照。父图图注包含当前面板即正确，"
          "无需当前裁图同时包含父图全部面板；图注格式/OCR小错不单独算错配。"
          "图注仅描述其它面板、不同测量/体系/图号且未对应本图内容则错误；正文提及其它图不自动算对应。"
          "结论是AI辅助审核，不是独立人工标注；Wilson区间未校正同论文图像相关性。")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def review_rows(labels, decisions):
    mapping = {}
    for sample_id, decision, reason in decisions:
        if sample_id in mapping or decision not in {"正确", "错误"} or not reason.strip():
            raise ValueError("duplicate, undecided or reasonless visual decision")
        mapping[sample_id] = (decision, reason)
    identities = [r["sample_id"] for r in labels]
    if len(identities) != len(set(identities)) or set(identities) != set(mapping):
        raise ValueError("visual decisions must cover exactly the candidate images")
    rows = [{**row, "image_caption_pairing_correct": mapping[row["sample_id"]][0],
             "pairing_reason": mapping[row["sample_id"]][1], "review_method": "AI辅助审核",
             "review_entry": "AI-R2B-002"} for row in labels]
    correct = sum(r["image_caption_pairing_correct"] == "正确" for r in rows)
    n = len(rows)
    report = {"n": n, "correct": correct, "incorrect": n - correct,
              "accuracy": correct / n if n else None, "wilson95": wilson(correct, n),
              "review_method": "AI辅助审核", "review_entry": "AI-R2B-002",
              "quality_certified": False, "plan_acceptance_claimed": False,
              "policy": POLICY, "external_model_API_calls": 0,
              "by_family": {}, "errors": [r for r in rows if r["image_caption_pairing_correct"] == "错误"]}
    for family, count in sorted(Counter(r["family"] for r in rows).items()):
        hit = sum(r["family"] == family and r["image_caption_pairing_correct"] == "正确" for r in rows)
        report["by_family"][family] = {"n": count, "correct": hit, "accuracy": hit / count,
                                        "wilson95": wilson(hit, count)}
    return rows, report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    out = args.out_dir
    target = out / "caption_pairing_ai_review.csv"
    if target.exists():
        raise FileExistsError("visual caption labels are frozen; do not overwrite")
    source = ROOT / "data/gold/figure_types.csv"
    decisions = out / "batch5-20261218/visual_caption_decisions.json"
    freeze = json.loads((out / "batch5-20261218/retrieval_freeze.json").read_text())
    if sha(source) != freeze["source_csv_sha256"]:
        raise ValueError("candidate source changed")
    with source.open(encoding="utf-8-sig", newline="") as stream:
        labels = list(csv.DictReader(stream))
    if len(labels) != 100:
        raise ValueError("exactly100 original images required")
    for row in labels:
        if sha(row["image_path"]) != row["image_sha256"]:
            raise ValueError("original image changed")
    rows, report = review_rows(labels, json.loads(decisions.read_text()))
    with target.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    report["freeze"] = {"source_sha256": sha(source), "decisions_sha256": sha(decisions),
                        "csv_sha256": sha(target), "reviewed_original_images": 100, "labels_frozen": True}
    (out / "caption_pairing_ai_review.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    low, high = report["wilson95"]
    lines = ["# 图注配对AI辅助审核（AI-R2B-002）", "",
             "review_method=AI辅助审核；quality_certified=false；plan_acceptance_claimed=false。", "", POLICY, "",
             f"逐张原图100/100；正确{report['correct']}/100={report['accuracy']:.4f}；"
             f"Wilson95% [{low:.4f}, {high:.4f}]；错误{report['incorrect']}。", "",
             "|错误图|判据|", "|---|---|"]
    lines += [f"|{r['sample_id']}|{r['pairing_reason']}|" for r in report["errors"]]
    lines += ["", "标签冻结后不依据任何模型预测修改；外部模型API=0；原始gold保持不动。", "",
              "CSV保留原样本身份、caption、image_path及逐图理由，冻结SHA见同名JSON。", ""]
    (out / "caption_pairing_ai_review.md").write_text("\n".join(lines))
    print(f"caption_pairing: reviewed=100; correct={report['correct']}/100; accuracy={report['accuracy']:.4f}; "
          f"Wilson95=[{low:.6f},{high:.6f}]; incorrect={report['incorrect']}; API_calls=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
