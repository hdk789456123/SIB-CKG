# 复标模板（R0 复标一致率）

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
