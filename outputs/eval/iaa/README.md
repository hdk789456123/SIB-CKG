# 标注一致性评估

## 1. 人工 inter-annotator 一致率（IAA）

作者（hdk）对 5 篇论文完成独立复标后，草稿中并入了 4 条复标新增行
（P064 `diffusion_coefficient` 1e-11、P069 `diffusion_coefficient` 2.492e-9/1.191e-9、
P082 `as-prepared samples diffusion_coefficient` 1e-11），然后重算一致率。
两套标注完全吻合，strict F1 = **1.000**。

命令：`python scripts/annotation_agreement.py`

| 篇目 | 草稿 | 复标 | strict F1 | relaxed F1 |
|---|---|---|---|---|
| P0209 | 30 | 30 | 1.000 | 1.000 |
| P0217 | 9 | 9 | 1.000 | 1.000 |
| P064 | 14 | 14 | 1.000 | 1.000 |
| P069 | 37 | 37 | 1.000 | 1.000 |
| P082 | 23 | 23 | 1.000 | 1.000 |
| **ALL** | **113** | **113** | **1.000** | **1.000** |

产物：`data/gold/reannotation/agreement.csv`

## 2. AI-prefill 对照（模型复标，非人工 IAA）

`prefill_vs_draft.csv` 比较的是**模型预填**与**作者初标草稿**，不是两位标注人之间的一致率。

- 预填由独立上下文只读 `annotation_guideline.md` 与 `sheets_v2/<paper>.md` 生成，未读 `drafts/`；
- 预填的 `annotator` 字段为 `AI-prefill`；
- 5 篇 = P0209 / P0217 / P064 / P069 / P082（2 层状 / 2 聚阴离子 / 1 PBA）；
- 匹配口径与人工 IAA 相同：strict = 样品 + 属性 + 数值（1% 容差），relaxed = 忽略样品。

命令：`python scripts/compare_prefill.py`

| 篇目 | 草稿 | 预填 | strict F1 | relaxed F1 |
|---|---|---|---|---|
| P0209 | 30 | 30 | 1.000 | 1.000 |
| P0217 | 9 | 9 | 1.000 | 1.000 |
| P064 | 14 | 14 | 1.000 | 1.000 |
| P069 | 37 | 35 | 0.972 | 0.972 |
| P082 | 23 | 23 | 1.000 | 1.000 |
| **ALL** | **113** | **111** | **0.991** | **0.991** |

P069 的 2 个 FP 是预填未标注的 `diffusion_coefficient` 2.492e-9/1.191e-9（已并入金标准）。

## 论文中的写法

- **人工 IAA** 可正式报告：标注者（hdk）对 5 篇独立复标，strict inter-annotator F1 = **1.000**。
- **AI-prefill 对照** 只能写"模型复标（非人工）"，作为补充可靠性说明。
