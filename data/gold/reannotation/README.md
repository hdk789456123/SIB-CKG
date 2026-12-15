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

## 2026-12-11 状态

模板曾被 AI 预填内容覆盖（`annotator=AI-prefill`），不构成独立标注；已恢复为空白表头。
若要做真人工 IAA，请第二标注人只读 `sheets_v2/` 与规范，填写空白模板；
预填对照结果见 `outputs/eval/iaa/`，论文中只能写成“AI-prefill 对照（模型复标，非人工）”。

## 2026-12-12核查补记

前述空模板/AI预填恢复说明是历史状态；当前CSV已经填入复标记录。现有agreement.csv是修订后材料/属性/数值匹配F1，不含条件，不是留存的原始盲IAA。113个匹配对中62对所有条件一致，51条/70个条件字段待人工裁决，不能写成113行完全一致。原复标和agreement文件保持不变；差异清单见outputs/audit/20261212-183750_r0_signoff/condition_disagreements.csv。

## 2026-12-15 条件争议的AI辅助裁决

原51对/70字段已由AI逐项对照原文和v1.1规范裁决：17项保留、53项修正；10对标签保留gold的全电池/电解液体系区分。正式合并及5篇草稿已回写，原复标CSV和agreement.csv保留历史原样，不能把修订后相等称为独立人工IAA。入口 `outputs/audit/20261215-r0-ai-assisted-review/adjudication_v1/REPORT.md`；中央登记 `docs/thesis_planning/2026-12-15-ai-assisted-review-register.md` 的AI-R0-001。完整572条科学审核和gold冻结仍待做。
