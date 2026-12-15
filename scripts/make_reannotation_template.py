"""Build blind re-annotation templates for the inter-annotator agreement (plan v2, R0).

R0 requires a second annotator on 5 papers. This script writes one empty CSV per paper
(header only, same 17 columns as ``data/gold/drafts/``) plus a README. The annotator fills
the rows from the paper text without seeing the first annotation.

Default sample: 2 layered oxide + 2 polyanion + 1 PBA, seed 20261107 (same seed as the
corpus sampling), so the subset follows the gold standard's stratification.

Usage:
    python scripts/make_reannotation_template.py
    python scripts/make_reannotation_template.py --papers P058,P089,P0147 --out data/gold/reannotation
"""

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GOLD_DIR = PROJECT_ROOT / "data/gold"
OUT_DIR = GOLD_DIR / "reannotation"

FIELDS = [
    "paper_id", "material_mention", "formula", "property", "value", "unit", "value_raw",
    "current_density_mA_g", "c_rate", "voltage_low_V", "voltage_high_V", "cycle_number",
    "temperature_C", "modality", "evidence_quote", "annotator", "notes",
]

DEFAULT_STRATA = {"layered_oxide": 2, "polyanion": 2, "pba": 1}

README = """# 复标模板（R0 复标一致率）

用途：请第二位标注人**独立**标注下列 5 篇，用于计算复标一致率。请不要查看
`data/gold/drafts/` 下的任何文件，也不要与第一位标注人讨论具体数值。

## 怎么填

- 每篇一个 CSV：`<paper_id>_reannotation.csv`，列与标注规范一致。
- 只填测量值行；没有数值的段落留空即可，不要为凑行数而填。
- 规范：`data/gold/annotation_guideline.md` v1.1（区间不标、条件继承、去重、合并写法等）。
- `evidence_quote` 请从论文正文/表格/图注复制原句；`modality` 填 `text` / `table` / `caption`。
- 拿不准的行正常填，并在 `notes` 里写“存疑：……”，不要跳过。

## 论文文本

见同目录 `papers.md`（每篇的 MinerU `full.md` 路径）。

## 交回后

```bash
python scripts/annotation_agreement.py --reannotation data/gold/reannotation
```

脚本会输出每篇与总体的 strict / relaxed 一致率（F1）。
"""


def load_papers() -> list[dict[str, str]]:
    with (GOLD_DIR / "papers.csv").open(encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def pick_papers(papers: list[dict[str, str]], seed: int) -> list[dict[str, str]]:
    rng = random.Random(seed)
    chosen: list[dict[str, str]] = []
    for family, count in DEFAULT_STRATA.items():
        pool = [row for row in papers if row["family"] == family]
        chosen.extend(rng.sample(pool, min(count, len(pool))))
    return sorted(chosen, key=lambda row: row["paper_id"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--papers", help="comma-separated ids; default is the stratified 5")
    parser.add_argument("--seed", type=int, default=20261107)
    parser.add_argument("--out", default=str(OUT_DIR))
    parser.add_argument("--force", action="store_true", help="overwrite existing templates")
    args = parser.parse_args(argv)

    papers = load_papers()
    if args.papers:
        wanted = {part.strip() for part in args.papers.split(",") if part.strip()}
        chosen = [row for row in papers if row["paper_id"] in wanted]
        missing = wanted - {row["paper_id"] for row in chosen}
        if missing:
            print(f"未知 paper_id：{', '.join(sorted(missing))}")
            return 1
    else:
        chosen = pick_papers(papers, args.seed)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    existing = [out_dir / f"{row['paper_id']}_reannotation.csv" for row in chosen]
    if any(path.exists() and path.stat().st_size > 0 for path in existing) and not args.force:
        print("模板已存在且非空，拒绝覆盖；确需重做加 --force")
        return 1

    for row, path in zip(chosen, existing):
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()

    lines = ["# 复标论文清单", "", "| paper_id | family | title | full.md |", "|---|---|---|---|"]
    lines += [
        f"| {row['paper_id']} | {row['family']} | {row['title']} | `{row['md_path']}` |"
        for row in chosen
    ]
    (out_dir / "papers.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_dir / "README.md").write_text(README, encoding="utf-8")

    shown = out_dir.relative_to(PROJECT_ROOT) if out_dir.is_relative_to(PROJECT_ROOT) else out_dir
    print(f"生成 {len(chosen)} 篇复标模板 -> {shown}")
    for row in chosen:
        print(f"  {row['paper_id']}  {row['family']}  {row['title'][:60]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
