# 金标准标注规范 v1.0（钠离子电池正极文献 · 性能测量抽取）

> 适用：`data/gold/measurements.csv`、`data/gold/materials.csv`
> 版本：v1.1（2026-12-11）。已按试标 P0147 / P056 / P089 三篇的结果修订，改动见文末"修订记录"。
> 用途：评测正则基线、LLM 抽取器、LoRA 抽取模型（计划 v2 R0 / R2 / R7）。**论文第三章"评测协议"直接引用本规范。**

---

## 1. 标注范围

**标注**：论文作者**本人实验测得**、并在**正文、表格或图注**中以**数字形式写出**的电化学性能值。

**不标注**：

| 情况 | 原因 |
|---|---|
| 引用他人工作的数值（"Compared with ref. [23], 120 mAh/g…"、对比表中的文献值） | 不是本文测量 |
| 理论容量、DFT / 计算值（"theoretical capacity of 117 mAh/g"） | 不是实验测量 |
| 只能从图上读出、文字中没有写出的数值 | 抽取器读不到图（R2b 单独评测） |
| 充电容量（charge capacity） | 统一只标放电容量（可逆容量） |
| 区间值（"120–135 mAh/g"、"10⁻¹¹ to 10⁻⁹ cm²/s"） | 不可比；在 notes 里记一笔即可 |
| 补充材料（Supporting Information）中的数值 | 语料不含补充材料 |

## 2. 测量字段（`measurements.csv`，一行一个测量值）

| 列 | 必填 | 说明 |
|---|---|---|
| `paper_id` | ✅ | 如 `P061` |
| `material_mention` | ✅ | 原文中对该样品的称呼，照抄（如 `NMCP`、`NFM-Ti0.05`、`Na4MnCr(PO4)3`） |
| `formula` | 尽量 | 该样品的化学式；原文用缩写时，填原文**定义过的**化学式；原文没给就留空 |
| `property` | ✅ | 见 §3 的 6 个取值之一 |
| `value` | ✅ | 纯数字，使用 §3 规定的单位换算后的值 |
| `unit` | ✅ | 规定单位：`mAh/g`、`%`、`V`、`Wh/kg`、`cm2/s` |
| `value_raw` | 建议 | 原文写法，如 `0.13 Ah/g` |
| `current_density_mA_g` | 条件 | 电流密度，统一换算为 mA/g（`1 A/g` → `1000`） |
| `c_rate` | 条件 | 倍率，写小数：`C/20` → `0.05`，`0.1C` → `0.1`，`5C` → `5` |
| `voltage_low_V` / `voltage_high_V` | 条件 | 电压窗口下限 / 上限（`1.5–4.5 V` → `1.5` / `4.5`） |
| `cycle_number` | 条件 | 该数值对应第几圈（整数），见 §4 |
| `temperature_C` | 条件 | 测试温度（°C）；文中未提及、默认室温时**留空** |
| `modality` | ✅ | 数值出自：`text`（正文）/ `table`（表格）/ `caption`（图注） |
| `evidence_quote` | ✅ | 从 `sheets/<paper_id>.md` **逐字复制**包含该数值的最短完整片段（≤ 300 字符） |
| `annotator` | ✅ | 标注人缩写 |
| `notes` | 选填 | 存疑之处、区间值、与 PDF 不一致之处等 |

**条件只标原文写明的。** 不要推算：原文写了 `C/20 (1C = 110 mAh/g)`，就只填 `c_rate=0.05`，**不要**自己换算出 `current_density_mA_g=5.5`。原文同时写了倍率和电流密度，两个都填。

### 2.1 条件继承（v1.1 新增）

**可以继承的条件**：电压窗口、1C 的定义（`1C = 150 mA/g`）、测试温度。它们必须满足两个条件之一：

1. 在**同一段**内明确写出（如"at 65 °C and 1C … after 200 cycles"之后紧跟的保持率）；
2. 在**实验方法段**作为全局条件明确写出（如"the galvanostatic charge-discharge test … at 30 °C with a voltage range of 2.0-4.0 V"）。

**继承时必须写进 `notes`**，格式 `inherited from ¶N`；同一篇内多处测试温度不同（如室温与 -20 °C）时不得跨段继承。

**不可继承**：圈数、倍率、电流密度。这三项必须来自**与该数值同句**的表述——因为同一段常并列多组测试条件，跨句继承会把 A 测试的倍率安到 B 测试的数值上。

**依据**：试标 P0147 的 65 °C 段、P089 的 `¶22` 全局温度与窗口，按旧规则留空会丢掉真实条件；而 P056 的 0.1C 与 1C/5C 分属不同测试，跨句继承会出错。

## 3. 六个性能属性

| `property` | 单位 | 标注规则 |
|---|---|---|
| `specific_capacity` | mAh/g | 放电比容量。首圈 / 初始放电容量 → `cycle_number=1`；"after N cycles … X mAh/g" → `cycle_number=N`；倍率测试中各倍率下的容量**分别标**（各自填 `c_rate` 或 `current_density_mA_g`） |
| `capacity_retention` | % | 容量保持率。"N 圈后保持 X%" → `cycle_number=N`；原文没写圈数也要标，`cycle_number` 留空 |
| `average_voltage` | V | 平均（工作）放电电压；**不标**平台区间（如 "plateaus at 3.4 and 4.0 V"） |
| `initial_coulombic_efficiency` | % | 首圈库仑效率（ICE）。后续圈的库仑效率不标 |
| `energy_density` | Wh/kg | 以正极材料计的能量密度；全电池能量密度在 `notes` 写明 "full cell" |
| `diffusion_coefficient` | cm2/s | 单一数值才标（GITT / CV / EIS 均可），用科学计数法写，如 `2.5e-11` |

## 4. 圈数（`cycle_number`）规则

- "initial / first discharge capacity" → `1`
- "the 2nd cycle" → `2`
- "after 500 cycles"、"over 500 cycles"、"500 圈后" → `500`
- "retains 90% after 1000 cycles at 5C" → `capacity_retention=90`、`cycle_number=1000`、`c_rate=5`
- 倍率测试中"在 5C 下放电容量为 80 mAh/g"（没写圈数）→ `cycle_number` 留空

## 5. 材料（`materials.csv`，一行一个本文研究的样品）

| 列 | 说明 |
|---|---|
| `paper_id`、`mention` | 同上；**只列本文合成或测试的样品**，引用的材料不列 |
| `formula` | 化学式（原文定义的） |
| `family` | `layered_oxide` / `polyanion` / `pba` / `other` |
| `structure_type` | 如 `P2`、`O3`、`P2/O3`、`NASICON`、`monoclinic PBA`；不确定留空 |
| `dopants` | 掺杂 / 取代元素，用分号分隔，如 `Ti;Mg`；未掺杂的对照样品留空 |
| `synthesis_method` | 如 `solid-state`、`sol-gel`、`co-precipitation`、`hydrothermal`、`spray drying`、`ball milling` |
| `evidence_quote` | 逐字复制 |

**对照样品也要列**（如未掺杂的 pristine 样品），它们在性能预测（R3b）中是基准。

## 6. 去重与边界情况

1. **同一数值多处出现**（摘要、正文、结论都写了 "130 mAh/g"）→ **只标一次**，选条件写得最完整的那一处作为 `evidence_quote`。
2. **同一数值、不同条件**（如两个电压窗口下都是 120 mAh/g）→ 分别标。
3. **多个样品**：每个样品的每个数值分别标，`material_mention` 必须区分清楚。
4. **约数**（"~130 mAh/g"、"≈ 3.6 V"）→ 照标，`notes` 写 "approx"。
5. **"高达 / 超过"**（"over 99%"、"> 150 mAh/g"）→ 照标该数值，`notes` 写 "lower bound"。
6. **表格**：每个单元格中的性能值单独一行；条件通常在表头或首列，要一并填上。
7. **解析错误**：辅助表与 PDF 不一致时，**以 PDF 为准**填 `value`；`evidence_quote` 仍从辅助表复制，并在 `notes` 写 "parse error: PDF 为 X"。这类记录用于分析 MinerU 解析误差。

8. **`respectively` 并列数值的样品顺序**（v1.1 新增）：一句里给四个数必须逐个落到样品上。落位前先找**同篇的交叉证据**，例如后文单独复述其中一个样品与该数值（"Pristine NFM exhibits an initial capacity of 126.25 mAh/g"），或"the slight increase … for NFM@CLP1"这类比较句。**找不到交叉证据就停止标注该句**，在 `notes` 写 `order unverified`，不要靠排列顺序猜。交叉证据写进 `notes`。

9. **同一篇内数值前后不一致**（v1.1 新增）：摘要、引言、结论与结果段给出不同的值时，**以结果段（Results）为准**，只标结果段那一处；其余数值记入 `data/gold/drafts/conflicts.md` 与 `errata.csv`，**不**新增标注行——否则评测会把"抄了摘要的数"判成对、"读了正文的数"判成错。若冲突无法判断谁是结果段，标 `notes=conflict, unverified` 并提请修订规范。

10. **倍率测试中的库仑效率不标**（v1.1 新增）：只有**首圈**库仑效率进 `initial_coulombic_efficiency`。倍率段（"at 1C … corresponding to a CE of 93.9%"）给出的是该倍率下的稳定 CE，不是首圈，按 §3 跳过，可在 `notes` 留档。

11. **首圈容量未写明圈数**（v1.1 新增）："initial / first discharge capacity" 一律 `cycle_number=1`；仅写"reversible specific capacity of X at 0.1 C"而无圈数时，若同段上下文是首圈充放电曲线则填 `1` 并在 `notes` 写推断依据，否则留空。倍率测试中各倍率容量一律留空。

## 7. 评测时如何判定"抽对了"（与 `backend/infrastructure/eval/matching.py` 一致）

- 同一 `paper_id`、同一 `property`；
- 数值相对误差 ≤ 1%；
- **严格模式**还要求材料一致：两边化学式都能解析时，比较元素组成（容差 0.02，因此 `Na2/3` = `Na0.67`）；否则比较规范化后的 `material_mention`（相等或互相包含）；
- **宽松模式**忽略材料，用于诊断"数对了、样品张冠李戴"；
- 条件**不参与配对**，而是在配对成功的记录上逐字段计算准确率（两边都为空也算对，圈数必须完全相等）；
- 置信区间：以**文献为单位**做 bootstrap 重采样（1000 次）。

## 8. 流程与时间预算

| 步骤 | 内容 | 预计耗时 |
|---|---|---|
| 1 | 试标 3 篇 dev 文献（P0147 层状 / P056 聚阴离子 / P089 普鲁士蓝，三类各一篇） | 半天 |
| 2 | 汇总试标中的疑问，修订本规范 → v1.1 | 1 小时 |
| 3 | 标注其余 27 篇；可让 LLM 预填，再**逐条**对照 PDF 修正（论文中如实披露） | 每篇约 20～40 分钟 |
| 4 | 请第二位标注人（师兄或同学）独立复标 5 篇 test 文献，计算一致率 | 半天 |
| 5 | 冻结：`git tag gold-v1.0`，此后不再改动；发现错误只在 `errata.csv` 中记录 | — |

**dev / test 隔离**：只有 `papers.csv` 中 `split=dev` 的 5 篇可以用来调提示词、看错误样例；`test` 的 25 篇在 R2 消融实验之前**不能看抽取结果**。

## 9. 示例（P061，节选）

| material_mention | formula | property | value | unit | c_rate | voltage_low_V | voltage_high_V | cycle_number | modality | evidence_quote |
|---|---|---|---|---|---|---|---|---|---|---|
| NMCP | Na4MnCr(PO4)3 | specific_capacity | 130 | mAh/g | 0.05 | 1.5 | 4.5 | 1 | text | `NMCP delivers a large first charge capacity of 141 mAh/g and discharge capacity of 130 mAh/g` |
| NMCP | Na4MnCr(PO4)3 | specific_capacity | 90 | mAh/g |  | 1.5 | 4.5 | 20 | text | `the discharge capacity of NMCP fades to 90 mAh/g after 20 cycles` |
| NMCP | Na4MnCr(PO4)3 | capacity_retention | 88 | % |  |  | 4.35 | 20 | text | `decreasing the high-voltage cutoff to 4.35 V (88% retention after 20 cycles)` |
| NMCP | Na4MnCr(PO4)3 | average_voltage | 3.59 | V |  |  |  |  | text | `at the highest average voltage (3.59 V) among NASICON-type cathodes` |

（第 1 行 141 mAh/g 是充电容量，不标；第 2 行的 `c_rate` 原文在该句中未写，留空。是否从上下文继承条件，见修订记录中试标后的决定。）

## 修订记录

| 版本 | 日期 | 修改内容 | 原因 |
|---|---|---|---|
| v1.0 | 2026-11-07 | 初版 | — |
| v1.1 | 2026-12-11 | 新增 §2.1 条件继承；新增 §6.8 `respectively` 顺序交叉验证、§6.9 篇内数值冲突以结果段为准、§6.10 倍率测试 CE 不标、§6.11 首圈容量的圈数判定；§8 试标篇目改为 P0147/P056/P089 | 试标三篇（22 + 6 + 22 条）暴露的空缺：P0147 的 65 °C 段与全电池窗口、P089 的 10C/20C 摘要与结果段冲突、P056 的 0.1C 与 1C/5C 并列 |
