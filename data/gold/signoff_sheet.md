# 金标准冻结前复核表（13 行）

| # | 篇目 | 草稿行 | 样品 | 属性 | 值 | 条件 | 决定 |
|---|---|---:|---|---|---:|---|---|
| 1 | P0141 | 23 | LCT-667 | specific_capacity | 98.31 | 1C，200圈，2.0–4.5 V | 保留 |
| 2 | P0162 | 2 | P2-NaNMT | specific_capacity | 138.3 | 2.2–4.3 V | 修改 |
| 3 | P0162 | 3 | P2-NaNMT | specific_capacity | 135.9 | 2.2–4.3 V | 修改 |
| 4 | P0162 | 4 | O3-NaNFM | specific_capacity | 172 | 2.2–4.3 V | 修改 |
| 5 | P0162 | 5 | O3-NaNFM | specific_capacity | 163.4 | 2.2–4.3 V | 修改 |
| 6 | P0204 | 18 | NM | capacity_retention | 47.3 | 1C，300圈，2.5–4.25 V | 保留 |
| 7 | P058 | 19 | γ=0.75 | specific_capacity | 90 | 1C，1圈，2.75–4.2 V | 修改 |
| 8 | P058 | 20 | γ=0.75 | specific_capacity | 75 | 1C，50圈，2.75–4.2 V | 修改 |
| 9 | P058 | 21 | γ=1 | specific_capacity | 90 | 1C，1圈，2.75–4.2 V | 修改 |
| 10 | P058 | 22 | γ=1 | specific_capacity | 45 | 1C，50圈，2.75–4.2 V | 修改 |
| 11 | P083 | 16 | Co0.7Ni0.3HCF | capacity_retention | 83.4 | 0.1C，80圈，2.0–4.2 V，−30 °C | 修改 |
| 12 | P096 | 6 | NFCN-1 | initial_coulombic_efficiency | 79.8 | 1圈 | 保留 |
| 13 | P099 | 10 | H-FeHCF | specific_capacity | 126.9 | 0.1C，1圈，2.0–4.0 V | 保留 |

## 逐行依据

### 1. P0141 · LCT-667 · specific_capacity = 98.31 mAh/g

- 条件：1C，200圈，2.0–4.5 V
- 原文：LCT-667 still has a reversible capacity of 98.31 mAh/g and a capacity retention rate of 79.56% after 200 cycles at 1 C
- 待确认：1 C/200 圈的测试是否与同段 0.5 C/100 圈使用同一 2.0–4.5 V 窗口？
- 裁决：保留。保留；窗口属同段继承，若 PDF 中 1C/200 圈确用同一窗口则保留，否则清空窗口
- 依据：PDF第5页正文确认 98.31 mAh/g 与 79.56% 对应 LCT-667 的 200 cycles at 1 C。2.0–4.5 V 在同一段前文说明 LCT-667 半电池的首100圈测试，按§2.1同段继承；保留并注明继承。
- 标注人：hdk

### 2. P0162 · P2-NaNMT · specific_capacity = 138.3 mAh/g
- 条件：2.2–4.3 V
- 原文：In contrast, the capacity of P2-NaNMT and O3-NaNFM decayed rapidly, from 138.3 dropping to 135.9 mAh g−1 and from 172 to 163.4 mAh g−1, respectively.
- 待确认：原文是否明确这是前四圈的**首圈**容量？
- 裁决：修改。修改：cycle_number 置空。正文“rapidly, from … dropping to …”给出容量衰减起止值，没有说明对应第1圈或第4圈；前四圈曲线描述的是 Com-NaNMFT，不能用于推断 P2/O3 两个样品的圈数。
- 依据：PDF第4页确认样品名为 P2-NaNMT 和 O3-NaNFM，辅助文本将 O3-NaNFM 误解析为 O3-NaNMT。四个容量值与样品顺序清楚；cycle_number 未明确，按标注规范留空。2.2–4.3 V 在同段测试条件中明确。
- 标注人：hdk

### 3. P0162 · P2-NaNMT · specific_capacity = 135.9 mAh/g
- 条件：2.2–4.3 V
- 原文：In contrast, the capacity of P2-NaNMT and O3-NaNFM decayed rapidly, from 138.3 dropping to 135.9 mAh g−1 and from 172 to 163.4 mAh g−1, respectively.
- 待确认：原文是否明确这是前四圈的**第四圈**容量？
- 裁决：修改。修改：cycle_number 置空。正文“rapidly, from … dropping to …”给出容量衰减起止值，没有说明对应第1圈或第4圈；前四圈曲线描述的是 Com-NaNMFT，不能用于推断 P2/O3 两个样品的圈数。
- 依据：PDF第4页确认样品名为 P2-NaNMT 和 O3-NaNFM，辅助文本将 O3-NaNFM 误解析为 O3-NaNMT。四个容量值与样品顺序清楚；cycle_number 未明确，按标注规范留空。2.2–4.3 V 在同段测试条件中明确。
- 标注人：hdk

### 4. P0162 · O3-NaNFM · specific_capacity = 172 mAh/g
- 条件：2.2–4.3 V
- 原文：In contrast, the capacity of P2-NaNMT and O3-NaNFM decayed rapidly, from 138.3 dropping to 135.9 mAh g−1 and from 172 to 163.4 mAh g−1, respectively.
- 待确认：原文是否明确这是前四圈的**首圈**容量？
- 裁决：修改。修改：cycle_number 置空。正文“rapidly, from … dropping to …”给出容量衰减起止值，没有说明对应第1圈或第4圈；前四圈曲线描述的是 Com-NaNMFT，不能用于推断 P2/O3 两个样品的圈数。
- 依据：PDF第4页确认样品名为 P2-NaNMT 和 O3-NaNFM，辅助文本将 O3-NaNFM 误解析为 O3-NaNMT。四个容量值与样品顺序清楚；cycle_number 未明确，按标注规范留空。2.2–4.3 V 在同段测试条件中明确。
- 标注人：hdk

### 5. P0162 · O3-NaNFM · specific_capacity = 163.4 mAh/g
- 条件：2.2–4.3 V
- 原文：In contrast, the capacity of P2-NaNMT and O3-NaNFM decayed rapidly, from 138.3 dropping to 135.9 mAh g−1 and from 172 to 163.4 mAh g−1, respectively.
- 待确认：原文是否明确这是前四圈的**第四圈**容量？
- 裁决：修改。修改：cycle_number 置空。正文“rapidly, from … dropping to …”给出容量衰减起止值，没有说明对应第1圈或第4圈；前四圈曲线描述的是 Com-NaNMFT，不能用于推断 P2/O3 两个样品的圈数。
- 依据：PDF第4页确认样品名为 P2-NaNMT 和 O3-NaNFM，辅助文本将 O3-NaNFM 误解析为 O3-NaNMT。四个容量值与样品顺序清楚；cycle_number 未明确，按标注规范留空。2.2–4.3 V 在同段测试条件中明确。
- 标注人：hdk

### 6. P0204 · NM · capacity_retention = 47.3 %
- 条件：1C，300圈，2.5–4.25 V
- 原文：the NCMT exhibits outstanding cycling performance, retaining 75.7% of its capacity after 300 cycles at 1 C, a significant enhancement over the NM (47.3%)
- 待确认：47.3% 是否确为 NM 在 1 C/300 圈的保持率，而非同篇 5C 的 47.3 mAh/g？
- 裁决：保留。保留；引文明确是 NM 的 47.3%，与 5C 的 47.3 mAh/g 无关
- 依据：PDF第4页正文将 47.3% 明确写作 NM 的保持率，并与 NCMT 的 75.7% 在 after 300 cycles at 1 C 条件下比较；与同篇 5C 下 47.3 mAh/g 的比容量不是同一记录。2.5–4.25 V 由同段循环测试条件继承。
- 标注人：hdk

### 7. P058 · γ=0.75 · specific_capacity = 90 mAh/g
- 条件：1C，1圈，2.75–4.2 V
- 原文：the capacities of γ=0.75 and 1 cathodes rapidly decay from 90 to 75 and 45 mAh/g at 1C rate at the end of 50 cycles
- 待确认：'decay from 90 to 75 and 45' 是否应拆成 γ=0.75 90→75、γ=1 90→45？
- 裁决：修改。修改电压字段顺序；保留样品与容量对应。正文明确列出 γ=0.75、γ=1 从 90 mAh/g 衰减至 75、45 mAh/g，图5c曲线也显示 γ=1 末端更低。
- 依据：PDF第4页原文明确给出 4.2–2.75 V；字段按下限/上限规则改为 2.75/4.2 V。正文按 γ=0.75、γ=1 顺序对应 75、45 mAh/g；图5c曲线趋势支持这一配对。起始90为衰减起点，末值对应50 cycles。
- 标注人：hdk

### 8. P058 · γ=0.75 · specific_capacity = 75 mAh/g
- 条件：1C，50圈，2.75–4.2 V
- 原文：the capacities of γ=0.75 and 1 cathodes rapidly decay from 90 to 75 and 45 mAh/g at 1C rate at the end of 50 cycles
- 待确认：'decay from 90 to 75 and 45' 是否应拆成 γ=0.75 90→75、γ=1 90→45？
- 裁决：修改。修改电压字段顺序；保留样品与容量对应。正文明确列出 γ=0.75、γ=1 从 90 mAh/g 衰减至 75、45 mAh/g，图5c曲线也显示 γ=1 末端更低。
- 依据：PDF第4页原文明确给出 4.2–2.75 V；字段按下限/上限规则改为 2.75/4.2 V。正文按 γ=0.75、γ=1 顺序对应 75、45 mAh/g；图5c曲线趋势支持这一配对。起始90为衰减起点，末值对应50 cycles。
- 标注人：hdk

### 9. P058 · γ=1 · specific_capacity = 90 mAh/g
- 条件：1C，1圈，2.75–4.2 V
- 原文：the capacities of γ=0.75 and 1 cathodes rapidly decay from 90 to 75 and 45 mAh/g at 1C rate at the end of 50 cycles
- 待确认：'decay from 90 to 75 and 45' 是否应拆成 γ=0.75 90→75、γ=1 90→45？
- 裁决：修改。修改电压字段顺序；保留样品与容量对应。正文明确列出 γ=0.75、γ=1 从 90 mAh/g 衰减至 75、45 mAh/g，图5c曲线也显示 γ=1 末端更低。
- 依据：PDF第4页原文明确给出 4.2–2.75 V；字段按下限/上限规则改为 2.75/4.2 V。正文按 γ=0.75、γ=1 顺序对应 75、45 mAh/g；图5c曲线趋势支持这一配对。起始90为衰减起点，末值对应50 cycles。
- 标注人：hdk

### 10. P058 · γ=1 · specific_capacity = 45 mAh/g
- 条件：1C，50圈，2.75–4.2 V
- 原文：the capacities of γ=0.75 and 1 cathodes rapidly decay from 90 to 75 and 45 mAh/g at 1C rate at the end of 50 cycles
- 待确认：'decay from 90 to 75 and 45' 是否应拆成 γ=0.75 90→75、γ=1 90→45？
- 裁决：修改。修改电压字段顺序；保留样品与容量对应。正文明确列出 γ=0.75、γ=1 从 90 mAh/g 衰减至 75、45 mAh/g，图5c曲线也显示 γ=1 末端更低。
- 依据：PDF第4页原文明确给出 4.2–2.75 V；字段按下限/上限规则改为 2.75/4.2 V。正文按 γ=0.75、γ=1 顺序对应 75、45 mAh/g；图5c曲线趋势支持这一配对。起始90为衰减起点，末值对应50 cycles。
- 标注人：hdk

### 11. P083 · Co0.7Ni0.3HCF · capacity_retention = 83.4 %
- 条件：0.1C，80圈，2.0–4.2 V，−30 °C
- 原文：it exhibits a high specific capacity of 109 mAh/g at 0.1 C and 83.4% capacity retention over 80 cycles
- 待确认：83.4% 是否也属于 0.1 C，还是仅 109 mAh/g 属于 0.1 C？
- 裁决：修改。修改：补填 c_rate=0.1。正文将 83.4% retention over 80 cycles at −30 °C 与 Figure 3B 对应，图中明确标注 Current density: 0.1 C = 15 mA g−1。
- 依据：PDF第7页正文与Figure 3B确认 83.4% 属于−30 °C、80圈测试；图中直接标明0.1 C（15 mA/g）。电压范围2.0–4.2 V见Figure 3图注。
- 标注人：hdk

### 12. P096 · NFCN-1 · initial_coulombic_efficiency = 79.8 %
- 条件：1圈
- 原文：Thus, the initial Coulombic efficiencies (ICE) are calculated to be 79.8%, 92.7%, 187.6%, and 204%, respectively.
- 待确认：respectively 顺序是否为 NFCN-1→79.8、NFCN-2→92.7、NFCN-3→187.6、NFCN-4→204？>100% 是否照标？
- 裁决：保留。保留；顺序有摘要与正文交叉证据，>100% 异常值照标
- 依据：PDF第5页确认四个ICE值及 respectively。前文按 NFCN-1、NFCN-2、NFCN-3、NFCN-4 顺序列出四种电极及其充电容量，样品顺序对应；原文亦明确说明 NFCN-3、NFCN-4 的 ICE 超过100%，异常值照原文保留。
- 标注人：hdk

### 13. P099 · H-FeHCF · specific_capacity = 126.9 mAh/g
- 条件：0.1C，1圈，2.0–4.0 V
- 原文：For the H-FeHCF cathode, the initial discharge capacity at 0.1 C is 126.9mAhg-1
- 待确认：H-FeHCF 首圈容量原文确为 126.9 吗？是否保留 H 行？
- 裁决：保留。保留原文值；不建议删 H 行，图 3D 仅作注
- 依据：PDF第6页明确写出 C-FeHCF 与 H-FeHCF 的首圈放电容量均为126.9 mAh/g（0.1 C）。即使同段又称 C-FeHCF 初始容量低于 H-FeHCF，标注仍按正文明确数值保留，并记录原文内部表述不一致。
- 标注人：hdk
