# AI 预填（仅作对照，不参与一致率）

这些 CSV 由一个**独立上下文**只读取 `annotation_guideline.md` 与对应 `sheets_v2/<paper>.md`
生成，没有读取 `data/gold/drafts/`。它们的作用是让作者/第二位标注人在完成独立标注后，
快速对照差异，而不是替代独立标注。

## 使用纪律

1. 第二位标注人先使用 `data/gold/reannotation/<paper>_reannotation.csv` **空白模板**独立填写；
2. 交回后，作者再打开本目录的预填做对照，差异逐条讨论；
3. `annotation_agreement.py` 只读空白模板填写后的文件，不读本目录；
4. 论文中如需提及，写“AI 预填仅用于对照/加速核对”，不要写成人工独立标注。

## 文件

- `<paper>_prefill.csv`：17 列，`annotator=AI-prefill`，`notes` 标注了 ¶/表/图来源与继承关系。
- 预填可能有遗漏或错配；它不是金标准，也不进入 `measurements.csv`。
