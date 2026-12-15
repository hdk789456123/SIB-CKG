# R0科学问题（AI-R0-008）

## OQ-R5-001 — S4绑定图与已冻结题库的来源覆盖不一致（AI-R5-004）
结论：保留原值；本轮保留冻结来源图、gold和题库，不用gold答案修补评测输入；排除当前图谱验收为通过及正式放量。
依据：outputs/eval/r5/batch2-20261215/protocols/common.json绑定的graph_final/nodes.jsonl中，P058/γ=1/1C/2.75–4.2V只有45 mAh/g/50圈记录，没有A007所需90起始容量；90只在另一γ=0.25/100圈/窗口null的来源行。后者不得改名冒充。冻结R0的P058-G0321另有90起始容量，但直接拷入问答图会混入评测金标。
现场结果：scripts/check_r5_graph_lookup.py对真实Neo4j返回A007=1行（45.0），A013=0，B004=0，B013=0；A007已返回行的绑定核验为true，不等于目标90记录命中。完整输出及ID见outputs/eval/r5/batch2-20261215/graph_retest_10/graph_binding_smoke.json。
需决策：后续若解冻图输入，应对完整语料统一修复源抽取/条件继承、绑定新版本并重做各组同源对照；不能只补这4道题或把图缺行包装成模板已通过。当前正式评测未授权，按用户要求继续本轮同10题诊断。

## OQ-R5-002 — A013和P089的缺失图条件不能以查询参数填补（AI-R5-004）
结论：保留原值；条件未知保持null，排除把null当作匹配完整条件的命中。
依据：绑定图的P058/γ=0.5/98 mAh/g来源行电压上下限均null；P089的MnHCF及MnHCF@PEDOT-20各倍率行温度均null，部分窗口亦null。查询参数不是来源证据，不得投影成这些字段的值。A013另承接已冻结OQ-R0-061的样品/条件歧义，本轮不重开107项逐条裁决。
需决策：若要认证完整条件，必须在新的全语料来源图版本中给出独立源段落/页码继承证据，并保留含/排除既有歧义两套结果；当前图严格查询空结果如实保留。

2026-12-15用户决定：107项测量科学来源歧义按r0-final带病冻结，不再逐条收口；以下编号及既有三态处置保留用于披露与敏感性集合，不作为认证。论文必须同时报告含/排除该107-ID集合两套结果，不得只报有利的一套。实际冻结表命中92行，故测量分母616/524，另15条本已排除；12项材料来源问题继续如实披露。

本文件不设第四种操作状态；每条均已采纳、保留原值或排除。以下119项是来源作者/用户才可确定的科学问题，不阻塞本批交付，不据此认证正式报告。

## OQ-R0-001 — P0114-G0014
类别：来源/条件口径；结论：保留原值。
理由：作者来源存在不能唯一裁定的数值或条件/统计口径差异，不以算术、曲线目测或多数表决替代作者结论；保留冻结572表中NMMO的specific_capacity=150.5mAh/g及原有字段，不认证其科学唯一性。具体来源判断：本文NMMCO/NMMO半电池实验，PDF p4同句明确数值/倍率或循环终值；电压1.5–4.4V来自p3明确全局测试方法句，按段落功能解释§2.1，非凭图轴推断。同一样品5容量与6倍率数量不配，未独立证明150.5对应0.2C，清倍率且保留原值。这里是倍率对应不明，并非把NMMO样品身份本身判错。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S0167273826000020-main(科研通-ablesci.com).pdf；物理页2,3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-002 — P0131-G0025
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NNFM-CaTi的specific_capacity=108.73mAh/g及原有字段，不认证其科学唯一性。具体来源判断：108.73/104.13及74.63/74.02分别列表没有该测试数值的独立样品交叉原句；另一窗口107.63不能证明本列表数值归属，按§6.8保留原值。10C为同句，窗口可同段继承。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S2405829726005258-main(科研通-ablesci.com).pdf；物理页2,4,5,12；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-003 — P0131-G0026
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NNFM-Ti的specific_capacity=104.13mAh/g及原有字段，不认证其科学唯一性。具体来源判断：108.73/104.13及74.63/74.02分别列表没有该测试数值的独立样品交叉原句；另一窗口107.63不能证明本列表数值归属，按§6.8保留原值。10C为同句，窗口可同段继承。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S2405829726005258-main(科研通-ablesci.com).pdf；物理页2,4,5,12；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-004 — P0131-G0033
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NNFM-Ti的specific_capacity=98.24mAh/g及原有字段，不认证其科学唯一性。具体来源判断：98.24/80.23/67.74分别对应三样品的顺序没有独立交叉原句，§6.8未定；10C只在上一句，清空。窗口可同一连续段继承，不能把模型的order unverified注释当批准。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S2405829726005258-main(科研通-ablesci.com).pdf；物理页2,4,5,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-005 — P0131-G0034
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NNFM-Ca的specific_capacity=80.23mAh/g及原有字段，不认证其科学唯一性。具体来源判断：98.24/80.23/67.74分别对应三样品的顺序没有独立交叉原句，§6.8未定；10C只在上一句，清空。窗口可同一连续段继承，不能把模型的order unverified注释当批准。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S2405829726005258-main(科研通-ablesci.com).pdf；物理页2,4,5,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-006 — P0131-G0035
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NNFM的specific_capacity=67.74mAh/g及原有字段，不认证其科学唯一性。具体来源判断：98.24/80.23/67.74分别对应三样品的顺序没有独立交叉原句，§6.8未定；10C只在上一句，清空。窗口可同一连续段继承，不能把模型的order unverified注释当批准。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S2405829726005258-main(科研通-ablesci.com).pdf；物理页2,4,5,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-007 — P0131-G0041
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NNFM-CaSn的specific_capacity=141.6mAh/g及原有字段，不认证其科学唯一性。具体来源判断：CaSn/CaZr的141.60/137.54与163.33/159.09只见分别列表，没有另一个原文交叉数值归属；同句1C条件不存在，原0.1C/初始/对应窗口确有，但样品顺序仍按§6.8未定。模型把列表本身称交叉证据，拒绝。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S2405829726005258-main(科研通-ablesci.com).pdf；物理页2,4,5,12；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-008 — P0131-G0042
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NNFM-CaZr的specific_capacity=137.54mAh/g及原有字段，不认证其科学唯一性。具体来源判断：CaSn/CaZr的141.60/137.54与163.33/159.09只见分别列表，没有另一个原文交叉数值归属；同句1C条件不存在，原0.1C/初始/对应窗口确有，但样品顺序仍按§6.8未定。模型把列表本身称交叉证据，拒绝。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S2405829726005258-main(科研通-ablesci.com).pdf；物理页2,4,5,12；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-009 — P0131-G0043
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NNFM-CaSn的specific_capacity=163.33mAh/g及原有字段，不认证其科学唯一性。具体来源判断：CaSn/CaZr的141.60/137.54与163.33/159.09只见分别列表，没有另一个原文交叉数值归属；同句1C条件不存在，原0.1C/初始/对应窗口确有，但样品顺序仍按§6.8未定。模型把列表本身称交叉证据，拒绝。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S2405829726005258-main(科研通-ablesci.com).pdf；物理页2,4,5,12；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-010 — P0131-G0044
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NNFM-CaZr的specific_capacity=159.09mAh/g及原有字段，不认证其科学唯一性。具体来源判断：CaSn/CaZr的141.60/137.54与163.33/159.09只见分别列表，没有另一个原文交叉数值归属；同句1C条件不存在，原0.1C/初始/对应窗口确有，但样品顺序仍按§6.8未定。模型把列表本身称交叉证据，拒绝。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S2405829726005258-main(科研通-ablesci.com).pdf；物理页2,4,5,12；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-011 — P0141-G0055
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中LCT-397的specific_capacity=127.33mAh/g及原有字段，不认证其科学唯一性。具体来源判断：原数值/首圈属性在Results列表存在，但该样品与该数值没有独立交叉证据；Li/Cu趋势未提供对照样品明确组成，不能仅靠列表排列批准。ICE还存在引言best667与列表最高397的定性不一致，全部相关ICE归属未定。
依据：data/raw/papers/na_cathode_corpus/A High-Entropy Approach to Activate the Oxygen Redox Activity and Suppress the Phase Transition of P2-Type Layered Cathode for S(科研通-ablesci.com).pdf；物理页1,3,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-012 — P0141-G0057
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中LCT-937的specific_capacity=130.76mAh/g及原有字段，不认证其科学唯一性。具体来源判断：原数值/首圈属性在Results列表存在，但该样品与该数值没有独立交叉证据；Li/Cu趋势未提供对照样品明确组成，不能仅靠列表排列批准。ICE还存在引言best667与列表最高397的定性不一致，全部相关ICE归属未定。
依据：data/raw/papers/na_cathode_corpus/A High-Entropy Approach to Activate the Oxygen Redox Activity and Suppress the Phase Transition of P2-Type Layered Cathode for S(科研通-ablesci.com).pdf；物理页1,3,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-013 — P0141-G0058
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中LT的specific_capacity=130.62mAh/g及原有字段，不认证其科学唯一性。具体来源判断：原数值/首圈属性在Results列表存在，但该样品与该数值没有独立交叉证据；Li/Cu趋势未提供对照样品明确组成，不能仅靠列表排列批准。ICE还存在引言best667与列表最高397的定性不一致，全部相关ICE归属未定。
依据：data/raw/papers/na_cathode_corpus/A High-Entropy Approach to Activate the Oxygen Redox Activity and Suppress the Phase Transition of P2-Type Layered Cathode for S(科研通-ablesci.com).pdf；物理页1,3,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-014 — P0141-G0059
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NNMO的specific_capacity=150.06mAh/g及原有字段，不认证其科学唯一性。具体来源判断：原数值/首圈属性在Results列表存在，但该样品与该数值没有独立交叉证据；Li/Cu趋势未提供对照样品明确组成，不能仅靠列表排列批准。ICE还存在引言best667与列表最高397的定性不一致，全部相关ICE归属未定。
依据：data/raw/papers/na_cathode_corpus/A High-Entropy Approach to Activate the Oxygen Redox Activity and Suppress the Phase Transition of P2-Type Layered Cathode for S(科研通-ablesci.com).pdf；物理页1,3,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-015 — P0141-G0060
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中LCT-397的initial_coulombic_efficiency=99.12%及原有字段，不认证其科学唯一性。具体来源判断：原数值/首圈属性在Results列表存在，但该样品与该数值没有独立交叉证据；Li/Cu趋势未提供对照样品明确组成，不能仅靠列表排列批准。ICE还存在引言best667与列表最高397的定性不一致，全部相关ICE归属未定。
依据：data/raw/papers/na_cathode_corpus/A High-Entropy Approach to Activate the Oxygen Redox Activity and Suppress the Phase Transition of P2-Type Layered Cathode for S(科研通-ablesci.com).pdf；物理页1,3,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-016 — P0141-G0061
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中LCT-667的initial_coulombic_efficiency=94.21%及原有字段，不认证其科学唯一性。具体来源判断：原数值/首圈属性在Results列表存在，但该样品与该数值没有独立交叉证据；Li/Cu趋势未提供对照样品明确组成，不能仅靠列表排列批准。ICE还存在引言best667与列表最高397的定性不一致，全部相关ICE归属未定。
依据：data/raw/papers/na_cathode_corpus/A High-Entropy Approach to Activate the Oxygen Redox Activity and Suppress the Phase Transition of P2-Type Layered Cathode for S(科研通-ablesci.com).pdf；物理页1,3,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-017 — P0141-G0062
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中LCT-937的initial_coulombic_efficiency=92.61%及原有字段，不认证其科学唯一性。具体来源判断：原数值/首圈属性在Results列表存在，但该样品与该数值没有独立交叉证据；Li/Cu趋势未提供对照样品明确组成，不能仅靠列表排列批准。ICE还存在引言best667与列表最高397的定性不一致，全部相关ICE归属未定。
依据：data/raw/papers/na_cathode_corpus/A High-Entropy Approach to Activate the Oxygen Redox Activity and Suppress the Phase Transition of P2-Type Layered Cathode for S(科研通-ablesci.com).pdf；物理页1,3,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-018 — P0141-G0063
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中LT的initial_coulombic_efficiency=89.83%及原有字段，不认证其科学唯一性。具体来源判断：原数值/首圈属性在Results列表存在，但该样品与该数值没有独立交叉证据；Li/Cu趋势未提供对照样品明确组成，不能仅靠列表排列批准。ICE还存在引言best667与列表最高397的定性不一致，全部相关ICE归属未定。
依据：data/raw/papers/na_cathode_corpus/A High-Entropy Approach to Activate the Oxygen Redox Activity and Suppress the Phase Transition of P2-Type Layered Cathode for S(科研通-ablesci.com).pdf；物理页1,3,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-019 — P0141-G0064
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NNMO的initial_coulombic_efficiency=90.99%及原有字段，不认证其科学唯一性。具体来源判断：原数值/首圈属性在Results列表存在，但该样品与该数值没有独立交叉证据；Li/Cu趋势未提供对照样品明确组成，不能仅靠列表排列批准。ICE还存在引言best667与列表最高397的定性不一致，全部相关ICE归属未定。
依据：data/raw/papers/na_cathode_corpus/A High-Entropy Approach to Activate the Oxygen Redox Activity and Suppress the Phase Transition of P2-Type Layered Cathode for S(科研通-ablesci.com).pdf；物理页1,3,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-020 — P0147-G0090
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFM@CLP1的capacity_retention=72.17%及原有字段，不认证其科学唯一性。具体来源判断：72.17/72.36/68.48三样品列表没有样品独立复述，摘要72.36只写泛称NFM@CLP，不能单独认证CLP2。300圈和1C均在数值句外，清空；样品顺序保留原值。
依据：data/raw/papers/na_cathode_corpus/A Cross-Linked Polymer Coating Strategy to Enhance the Performance of NaNi0.33Fe0.33Mn0.33O2 Cathode for Sodium-Ion Batteries(科研通-ablesci.com).pdf；物理页1,3,4,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-021 — P0147-G0091
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFM@CLP2的capacity_retention=72.36%及原有字段，不认证其科学唯一性。具体来源判断：72.17/72.36/68.48三样品列表没有样品独立复述，摘要72.36只写泛称NFM@CLP，不能单独认证CLP2。300圈和1C均在数值句外，清空；样品顺序保留原值。
依据：data/raw/papers/na_cathode_corpus/A Cross-Linked Polymer Coating Strategy to Enhance the Performance of NaNi0.33Fe0.33Mn0.33O2 Cathode for Sodium-Ion Batteries(科研通-ablesci.com).pdf；物理页1,3,4,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-022 — P0147-G0092
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFM@CLP3的capacity_retention=68.48%及原有字段，不认证其科学唯一性。具体来源判断：72.17/72.36/68.48三样品列表没有样品独立复述，摘要72.36只写泛称NFM@CLP，不能单独认证CLP2。300圈和1C均在数值句外，清空；样品顺序保留原值。
依据：data/raw/papers/na_cathode_corpus/A Cross-Linked Polymer Coating Strategy to Enhance the Performance of NaNi0.33Fe0.33Mn0.33O2 Cathode for Sodium-Ion Batteries(科研通-ablesci.com).pdf；物理页1,3,4,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-023 — P0147-G0093
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFM的specific_capacity=106.64mAh/g及原有字段，不认证其科学唯一性。具体来源判断：65°C/1C/initial及四容量均同句，条件可保留；但该65°C组四个样品容量无独立归属复述。25°C组交叉证据不能跨温度证明本组，依§6.8未定。
依据：data/raw/papers/na_cathode_corpus/A Cross-Linked Polymer Coating Strategy to Enhance the Performance of NaNi0.33Fe0.33Mn0.33O2 Cathode for Sodium-Ion Batteries(科研通-ablesci.com).pdf；物理页1,3,4,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-024 — P0147-G0094
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFM@CLP1的specific_capacity=116.89mAh/g及原有字段，不认证其科学唯一性。具体来源判断：65°C/1C/initial及四容量均同句，条件可保留；但该65°C组四个样品容量无独立归属复述。25°C组交叉证据不能跨温度证明本组，依§6.8未定。
依据：data/raw/papers/na_cathode_corpus/A Cross-Linked Polymer Coating Strategy to Enhance the Performance of NaNi0.33Fe0.33Mn0.33O2 Cathode for Sodium-Ion Batteries(科研通-ablesci.com).pdf；物理页1,3,4,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-025 — P0147-G0095
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFM@CLP2的specific_capacity=111.23mAh/g及原有字段，不认证其科学唯一性。具体来源判断：65°C/1C/initial及四容量均同句，条件可保留；但该65°C组四个样品容量无独立归属复述。25°C组交叉证据不能跨温度证明本组，依§6.8未定。
依据：data/raw/papers/na_cathode_corpus/A Cross-Linked Polymer Coating Strategy to Enhance the Performance of NaNi0.33Fe0.33Mn0.33O2 Cathode for Sodium-Ion Batteries(科研通-ablesci.com).pdf；物理页1,3,4,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-026 — P0147-G0096
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFM@CLP3的specific_capacity=111.43mAh/g及原有字段，不认证其科学唯一性。具体来源判断：65°C/1C/initial及四容量均同句，条件可保留；但该65°C组四个样品容量无独立归属复述。25°C组交叉证据不能跨温度证明本组，依§6.8未定。
依据：data/raw/papers/na_cathode_corpus/A Cross-Linked Polymer Coating Strategy to Enhance the Performance of NaNi0.33Fe0.33Mn0.33O2 Cathode for Sodium-Ion Batteries(科研通-ablesci.com).pdf；物理页1,3,4,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-027 — P0162-G0108
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中P2-NaNMT的specific_capacity=138.3mAh/g及原有字段，不认证其科学唯一性。具体来源判断：两组衰减138.3→135.9与172→163.4正文存在，但P2/O3分别归属没有独立数字交叉证据，保留原值；firstfourcycles不提供每个数的具体圈数。原人工签字备注保留为历史，不代签或自动当来源交叉证据。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-028 — P0162-G0109
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中P2-NaNMT的specific_capacity=135.9mAh/g及原有字段，不认证其科学唯一性。具体来源判断：两组衰减138.3→135.9与172→163.4正文存在，但P2/O3分别归属没有独立数字交叉证据，保留原值；firstfourcycles不提供每个数的具体圈数。原人工签字备注保留为历史，不代签或自动当来源交叉证据。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-029 — P0162-G0110
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中O3-NaNFM的specific_capacity=172mAh/g及原有字段，不认证其科学唯一性。具体来源判断：两组衰减138.3→135.9与172→163.4正文存在，但P2/O3分别归属没有独立数字交叉证据，保留原值；firstfourcycles不提供每个数的具体圈数。原人工签字备注保留为历史，不代签或自动当来源交叉证据。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-030 — P0162-G0111
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中O3-NaNFM的specific_capacity=163.4mAh/g及原有字段，不认证其科学唯一性。具体来源判断：两组衰减138.3→135.9与172→163.4正文存在，但P2/O3分别归属没有独立数字交叉证据，保留原值；firstfourcycles不提供每个数的具体圈数。原人工签字备注保留为历史，不代签或自动当来源交叉证据。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-031 — P0162-G0114
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中P2-NaNMT的capacity_retention=66.4%及原有字段，不认证其科学唯一性。具体来源判断：P2/O3两样品分别列表缺少独立数值归属交叉证据，§6.8未定；已有同句倍率与圈数按原句保留，61.8/69.8和79.3/18.7不从前句借100/500圈。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-032 — P0162-G0115
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中O3-NaNFM的capacity_retention=64.9%及原有字段，不认证其科学唯一性。具体来源判断：P2/O3两样品分别列表缺少独立数值归属交叉证据，§6.8未定；已有同句倍率与圈数按原句保留，61.8/69.8和79.3/18.7不从前句借100/500圈。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-033 — P0162-G0119
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中P2-NaNMT的capacity_retention=61.8%及原有字段，不认证其科学唯一性。具体来源判断：P2/O3两样品分别列表缺少独立数值归属交叉证据，§6.8未定；已有同句倍率与圈数按原句保留，61.8/69.8和79.3/18.7不从前句借100/500圈。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-034 — P0162-G0120
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中O3-NaNFM的capacity_retention=69.8%及原有字段，不认证其科学唯一性。具体来源判断：P2/O3两样品分别列表缺少独立数值归属交叉证据，§6.8未定；已有同句倍率与圈数按原句保留，61.8/69.8和79.3/18.7不从前句借100/500圈。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-035 — P0162-G0121
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中P2-NaNMT的capacity_retention=79.3%及原有字段，不认证其科学唯一性。具体来源判断：P2/O3两样品分别列表缺少独立数值归属交叉证据，§6.8未定；已有同句倍率与圈数按原句保留，61.8/69.8和79.3/18.7不从前句借100/500圈。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-036 — P0162-G0122
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中O3-NaNFM的capacity_retention=18.7%及原有字段，不认证其科学唯一性。具体来源判断：P2/O3两样品分别列表缺少独立数值归属交叉证据，§6.8未定；已有同句倍率与圈数按原句保留，61.8/69.8和79.3/18.7不从前句借100/500圈。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-037 — P0162-G0124
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中P2-NaNMT的specific_capacity=69.4mAh/g及原有字段，不认证其科学唯一性。具体来源判断：P2/O3两样品分别列表缺少独立数值归属交叉证据，§6.8未定；已有同句倍率与圈数按原句保留，61.8/69.8和79.3/18.7不从前句借100/500圈。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-038 — P0162-G0125
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中O3-NaNFM的specific_capacity=21.3mAh/g及原有字段，不认证其科学唯一性。具体来源判断：P2/O3两样品分别列表缺少独立数值归属交叉证据，§6.8未定；已有同句倍率与圈数按原句保留，61.8/69.8和79.3/18.7不从前句借100/500圈。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-039 — P0162-G0127
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中P2-NaNMT的specific_capacity=78.8mAh/g及原有字段，不认证其科学唯一性。具体来源判断：78.8/79.8两样品对应仍缺独立交叉原句，未定；完整比较句10C及2100mA/g共同测试条件明示，电流提议补入但不批准样品归属。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-040 — P0162-G0128
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中O3-NaNFM的specific_capacity=79.8mAh/g及原有字段，不认证其科学唯一性。具体来源判断：78.8/79.8两样品对应仍缺独立交叉原句，未定；完整比较句10C及2100mA/g共同测试条件明示，电流提议补入但不批准样品归属。
依据：data/raw/papers/na_cathode_corpus/A Rational Biphasic Tailoring Strategy Enabling High‐Performance Layered Cathodes for Sodium‐Ion Batteries(科研通-ablesci.com).pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-041 — P0171-G0136
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NMT的specific_capacity=117.3mAh/g及原有字段，不认证其科学唯一性。具体来源判断：本工作Sb掺杂样品，按Methods明确GCD窗口补齐；原文写出的数值保留，条件只按同句或无冲突完整复述。主文引用SI图不把主文数字排除。117.3的respectively样品顺序缺少独立原文交叉数值证据，按§6.8保留原值。
依据：data/raw/papers/na_cathode_corpus/A distinctive strategy of Sb doped quaternary oxide cathodes materials toward energy storage of electric equipment for sodium-io(科研通-ablesci.com).pdf；物理页2,3,6,8,9；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-042 — P0171-G0142
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NMTSb0.01的capacity_retention=33.3%及原有字段，不认证其科学唯一性。具体来源判断：本工作Sb掺杂样品，按Methods明确GCD窗口补齐；原文写出的数值保留，条件只按同句或无冲突完整复述。主文引用SI图不把主文数字排除。两样品顺序无独立交叉原句，SI不可见，按§6.8未批准。
依据：data/raw/papers/na_cathode_corpus/A distinctive strategy of Sb doped quaternary oxide cathodes materials toward energy storage of electric equipment for sodium-io(科研通-ablesci.com).pdf；物理页2,3,6,8,9；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-043 — P0171-G0143
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NMTSb0.02的capacity_retention=45.5%及原有字段，不认证其科学唯一性。具体来源判断：本工作Sb掺杂样品，按Methods明确GCD窗口补齐；原文写出的数值保留，条件只按同句或无冲突完整复述。主文引用SI图不把主文数字排除。两样品顺序无独立交叉原句，SI不可见，按§6.8未批准。
依据：data/raw/papers/na_cathode_corpus/A distinctive strategy of Sb doped quaternary oxide cathodes materials toward energy storage of electric equipment for sodium-io(科研通-ablesci.com).pdf；物理页2,3,6,8,9；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-044 — P0180-G0148
类别：来源/条件口径；结论：保留原值。
理由：作者来源存在不能唯一裁定的数值或条件/统计口径差异，不以算术、曲线目测或多数表决替代作者结论；保留冻结572表中MNI2/hard carbon的specific_capacity=73.5mAh/g及原有字段，不认证其科学唯一性。具体来源判断：Results直接区分半电池95.4放电/109.6充电、87%保持率及全电池99/73.5容量；全电池73.5尽管原文称retention，单位mAh/g且明确容量语境，specific_capacity正确。73.5对应正文0.5C但Figure3h标0.2C，两者冲突需保留原值，不能冒称倍率已经认证。
依据：data/raw/papers/na_cathode_corpus/A comprehensive modification enables the high rate capability of P2-Na0.75Mn0.67Ni0.33O2 for sodium-ion cathode materials(科研通-ablesci.com).pdf；物理页2,4,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-045 — P0209-G0179
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFML的specific_capacity=135.9mAh/g及原有字段，不认证其科学唯一性。具体来源判断：首圈容量/ICE四样品结果句与前一句的0.1C曲线条件分句，按§2.1不继承倍率；Results/Methods同段2.0–4.0V及25°C可用，cycle=1。样品顺序结合正文固定命名顺序及摘要NFM140.6、NFMLZ133.8两个端点复述核对。1C=140mA/g仅定义，不另换算current_density。; NFM与NFMLZ端点分别由摘要交叉确认，但NFML与NFMZ的中间容量/ICE值没有独立逐样品复述；只靠四项列表顺序不足以给这两行确认样品归属，按§6.8保留原值。
依据：data/raw/papers/na_cathode_corpus/A synergistic Li_Zr co-doping_ An effective lattice modulation strategy for stable O3-type sodium-ion battery cathodes(科研通-ablesci.com).pdf；物理页10,17；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-046 — P0209-G0180
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFMZ的specific_capacity=133.3mAh/g及原有字段，不认证其科学唯一性。具体来源判断：首圈容量/ICE四样品结果句与前一句的0.1C曲线条件分句，按§2.1不继承倍率；Results/Methods同段2.0–4.0V及25°C可用，cycle=1。样品顺序结合正文固定命名顺序及摘要NFM140.6、NFMLZ133.8两个端点复述核对。1C=140mA/g仅定义，不另换算current_density。; NFM与NFMLZ端点分别由摘要交叉确认，但NFML与NFMZ的中间容量/ICE值没有独立逐样品复述；只靠四项列表顺序不足以给这两行确认样品归属，按§6.8保留原值。
依据：data/raw/papers/na_cathode_corpus/A synergistic Li_Zr co-doping_ An effective lattice modulation strategy for stable O3-type sodium-ion battery cathodes(科研通-ablesci.com).pdf；物理页10,17；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-047 — P0209-G0183
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFML的initial_coulombic_efficiency=94.37%及原有字段，不认证其科学唯一性。具体来源判断：首圈容量/ICE四样品结果句与前一句的0.1C曲线条件分句，按§2.1不继承倍率；Results/Methods同段2.0–4.0V及25°C可用，cycle=1。样品顺序结合正文固定命名顺序及摘要NFM140.6、NFMLZ133.8两个端点复述核对。1C=140mA/g仅定义，不另换算current_density。; NFM与NFMLZ端点分别由摘要交叉确认，但NFML与NFMZ的中间容量/ICE值没有独立逐样品复述；只靠四项列表顺序不足以给这两行确认样品归属，按§6.8保留原值。
依据：data/raw/papers/na_cathode_corpus/A synergistic Li_Zr co-doping_ An effective lattice modulation strategy for stable O3-type sodium-ion battery cathodes(科研通-ablesci.com).pdf；物理页10,17；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-048 — P0209-G0184
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFMZ的initial_coulombic_efficiency=95.76%及原有字段，不认证其科学唯一性。具体来源判断：首圈容量/ICE四样品结果句与前一句的0.1C曲线条件分句，按§2.1不继承倍率；Results/Methods同段2.0–4.0V及25°C可用，cycle=1。样品顺序结合正文固定命名顺序及摘要NFM140.6、NFMLZ133.8两个端点复述核对。1C=140mA/g仅定义，不另换算current_density。; NFM与NFMLZ端点分别由摘要交叉确认，但NFML与NFMZ的中间容量/ICE值没有独立逐样品复述；只靠四项列表顺序不足以给这两行确认样品归属，按§6.8保留原值。
依据：data/raw/papers/na_cathode_corpus/A synergistic Li_Zr co-doping_ An effective lattice modulation strategy for stable O3-type sodium-ion battery cathodes(科研通-ablesci.com).pdf；物理页10,17；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-049 — P0209-G0187
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFML的specific_capacity=74.5mAh/g及原有字段，不认证其科学唯一性。具体来源判断：四样品300圈容量与retention列表在同一Results句中，1C/300圈明确；2.0–4.0V/25°C由同段方法与Results协议继承。样品顺序与同文固定样品列举对应，NFM49.9与NFMLZ87.3另有摘要/结论独立复述核对端点。; NFM与NFMLZ端点有独立数值复述；NFML与NFMZ中间容量/保持率没有单独的样品—数值交叉句，保留原值并登记配对问题，不靠列表顺序批准。
依据：data/raw/papers/na_cathode_corpus/A synergistic Li_Zr co-doping_ An effective lattice modulation strategy for stable O3-type sodium-ion battery cathodes(科研通-ablesci.com).pdf；物理页10,18；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-050 — P0209-G0188
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFMZ的specific_capacity=82.8mAh/g及原有字段，不认证其科学唯一性。具体来源判断：四样品300圈容量与retention列表在同一Results句中，1C/300圈明确；2.0–4.0V/25°C由同段方法与Results协议继承。样品顺序与同文固定样品列举对应，NFM49.9与NFMLZ87.3另有摘要/结论独立复述核对端点。; NFM与NFMLZ端点有独立数值复述；NFML与NFMZ中间容量/保持率没有单独的样品—数值交叉句，保留原值并登记配对问题，不靠列表顺序批准。
依据：data/raw/papers/na_cathode_corpus/A synergistic Li_Zr co-doping_ An effective lattice modulation strategy for stable O3-type sodium-ion battery cathodes(科研通-ablesci.com).pdf；物理页10,18；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-051 — P0209-G0191
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFML的capacity_retention=62.3%及原有字段，不认证其科学唯一性。具体来源判断：四样品300圈容量与retention列表在同一Results句中，1C/300圈明确；2.0–4.0V/25°C由同段方法与Results协议继承。样品顺序与同文固定样品列举对应，NFM49.9与NFMLZ87.3另有摘要/结论独立复述核对端点。; NFM与NFMLZ端点有独立数值复述；NFML与NFMZ中间容量/保持率没有单独的样品—数值交叉句，保留原值并登记配对问题，不靠列表顺序批准。
依据：data/raw/papers/na_cathode_corpus/A synergistic Li_Zr co-doping_ An effective lattice modulation strategy for stable O3-type sodium-ion battery cathodes(科研通-ablesci.com).pdf；物理页10,18；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-052 — P0209-G0192
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFMZ的capacity_retention=69.2%及原有字段，不认证其科学唯一性。具体来源判断：四样品300圈容量与retention列表在同一Results句中，1C/300圈明确；2.0–4.0V/25°C由同段方法与Results协议继承。样品顺序与同文固定样品列举对应，NFM49.9与NFMLZ87.3另有摘要/结论独立复述核对端点。; NFM与NFMLZ端点有独立数值复述；NFML与NFMZ中间容量/保持率没有单独的样品—数值交叉句，保留原值并登记配对问题，不靠列表顺序批准。
依据：data/raw/papers/na_cathode_corpus/A synergistic Li_Zr co-doping_ An effective lattice modulation strategy for stable O3-type sodium-ion battery cathodes(科研通-ablesci.com).pdf；物理页10,18；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-053 — P053-G0257
类别：来源/条件口径；结论：保留原值。
理由：作者来源存在不能唯一裁定的数值或条件/统计口径差异，不以算术、曲线目测或多数表决替代作者结论；保留冻结572表中NMCP/rGO的capacity_retention=63.9%及原有字段，不认证其科学唯一性。具体来源判断：摘要直接写63.8%，结论直接写63.9%。Results给出200圈后的41.0 mAh/g但没有明示保持率百分数，不能把容量除法或结论自行当作Results复述来应用§6.9；保留作者结论数值，整条标为来源冲突未定。
依据：data/raw/legacy_supplement/P053_Synthesis_and_Characterizations_of_Na4MnCr_PO4_3_rGO_as_NASICON-Type_Cathode_Mat.pdf；物理页1,4,8,9,11；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-054 — P053-G0263
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NMCP的diffusion_coefficient=7e-15cm2/s及原有字段，不认证其科学唯一性。具体来源判断：CV段直接给出窗口1.4–4.3 V并报告两个扩散系数。虽原句使用respectively列出pristine NMCP与NMCP/rGO及两个数值，全文没有另一个独立的样品—绝对数值交叉复述；EIS的十倍比较属于另一方法，不能认证CV数值身份。依§6.8保留样品顺序未定，电流密度/倍率/圈数不适用于该扩散测量。
依据：data/raw/legacy_supplement/P053_Synthesis_and_Characterizations_of_Na4MnCr_PO4_3_rGO_as_NASICON-Type_Cathode_Mat.pdf；物理页4,7,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-055 — P053-G0264
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NMCP/rGO的diffusion_coefficient=3e-13cm2/s及原有字段，不认证其科学唯一性。具体来源判断：CV段直接给出窗口1.4–4.3 V并报告两个扩散系数。虽原句使用respectively列出pristine NMCP与NMCP/rGO及两个数值，全文没有另一个独立的样品—绝对数值交叉复述；EIS的十倍比较属于另一方法，不能认证CV数值身份。依§6.8保留样品顺序未定，电流密度/倍率/圈数不适用于该扩散测量。
依据：data/raw/legacy_supplement/P053_Synthesis_and_Characterizations_of_Na4MnCr_PO4_3_rGO_as_NASICON-Type_Cathode_Mat.pdf；物理页4,7,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-056 — P054-G0281
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NMFPPNb-1的capacity_retention=75.9%及原有字段，不认证其科学唯一性。具体来源判断：原Results给出的75.9/82.3/77.1%样品列表按§6.8要求需要独立交叉证据。摘要/引言仅将82.3%明确关联到NMFPPNb-2，没有独立数值确认NMFPPNb-1=75.9%，故保留原值并登记配对问题；NB1名义组成按Methods明确公式补全。1000圈在同句，5 C仅在前句，故不带入。
依据：data/raw/legacy_supplement/P054_Multivalent_Cation_Incorporated_into_Manganese_Iron_Based_NASICON_Cathodes_for_H.pdf；物理页2,5,7,11；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-057 — P054-G0283
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NMFPPNb-3的capacity_retention=77.1%及原有字段，不认证其科学唯一性。具体来源判断：Results给出的75.9/82.3/77.1%是NMFPPNb-1/2/3顺序列表，但独立交叉句只确认NB2=82.3%，没有确认NMFPPNb-3=77.1%；按§6.8保留归属未定。NB3名义组成由Methods直接定义。1000圈在同句，5 C仅在前句，故不带入。
依据：data/raw/legacy_supplement/P054_Multivalent_Cation_Incorporated_into_Manganese_Iron_Based_NASICON_Cathodes_for_H.pdf；物理页2,5,7,11；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-058 — P058-G0303
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中γ=0.25的average_voltage=3.42V及原有字段，不认证其科学唯一性。具体来源判断：y=0.25/0.5的平均工作电压3.42/3.5 V出自一个按样品和数值顺序并列的句子，但文中没有独立重复这些平均电压以验证两个端点的样品映射。依据§6.8保留两行归属未定；句前C/10不跨句继承。
依据：data/raw/legacy_supplement/P058_Structural_and_Electrochemical_Sodium_De_intercalation_Properties_of_Carbon_Coat.pdf；物理页3；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-059 — P058-G0304
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中γ=0.5的average_voltage=3.5V及原有字段，不认证其科学唯一性。具体来源判断：y=0.25/0.5平均电压列表的第二个值3.5 V没有独立数值交叉复述，按§6.8保留原值并登记配对问题；句前C/10不继承。窗口按本节标题填写。
依据：data/raw/legacy_supplement/P058_Structural_and_Electrochemical_Sodium_De_intercalation_Properties_of_Carbon_Coat.pdf；物理页2,3；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-060 — P058-G0308
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中γ=0.25的specific_capacity=90mAh/g及原有字段，不认证其科学唯一性。具体来源判断：90/98 mAh/g由y=0.25/0.5顺序列表给出，但缺少对同一低压窗口容量的独立样品—数值复述。PDF p4的y=1/82%复述不涉及此配对，不能认证列表端点。按§6.8标为归属未定；1 C只在前句，且100圈只明确修饰前述保持率而非这两个容量，故两个条件都留空。
依据：data/raw/legacy_supplement/P058_Structural_and_Electrochemical_Sodium_De_intercalation_Properties_of_Carbon_Coat.pdf；物理页3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-061 — P058-G0309
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中γ=0.5的specific_capacity=98mAh/g及原有字段，不认证其科学唯一性。具体来源判断：y=0.5对应98 mAh/g只由90/98并列顺序支持，没有独立交叉确认，按§6.8保留原值。前句1 C及保持率子句中的100圈均不借给这两个容量值。
依据：data/raw/legacy_supplement/P058_Structural_and_Electrochemical_Sodium_De_intercalation_Properties_of_Carbon_Coat.pdf；物理页2,3,4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-062 — P058-G0320
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中γ=0.75的specific_capacity=75mAh/g及原有字段，不认证其科学唯一性。具体来源判断：75/45 mAh/g作为两个Mn-rich样品在1C、50圈后的终点容量写在同一有序列表中，但没有独立的绝对容量复述分别确认y=0.75与y=1映射；其他研究条件不能验证这两个端点。依§6.8标样品顺序未定，圈数和倍率本身在同句明确。
依据：data/raw/legacy_supplement/P058_Structural_and_Electrochemical_Sodium_De_intercalation_Properties_of_Carbon_Coat.pdf；物理页4,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-063 — P058-G0322
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中γ=1的specific_capacity=45mAh/g及原有字段，不认证其科学唯一性。具体来源判断：75/45 mAh/g作为两个Mn-rich样品在1C、50圈后的终点容量写在同一有序列表中，但没有独立的绝对容量复述分别确认y=0.75与y=1映射；其他研究条件不能验证这两个端点。依§6.8标样品顺序未定，圈数和倍率本身在同句明确。
依据：data/raw/legacy_supplement/P058_Structural_and_Electrochemical_Sodium_De_intercalation_Properties_of_Carbon_Coat.pdf；物理页4,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-064 — P069-G0361
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-50的specific_capacity=106.5mAh/g及原有字段，不认证其科学唯一性。具体来源判断：1C与100圈、106.5/115.2/108.9三容量确在同一个复合句，可保留条件。但样品NVP/NSC-50/75/100和值只由respectively列表对应，未见该组数值的独立样品复述；辅助SI图不可作为已核查的交叉证据，按§6.8归属未定。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-065 — P069-G0362
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-75的specific_capacity=115.2mAh/g及原有字段，不认证其科学唯一性。具体来源判断：1C与100圈、106.5/115.2/108.9三容量确在同一个复合句，可保留条件。但样品NVP/NSC-50/75/100和值只由respectively列表对应，未见该组数值的独立样品复述；辅助SI图不可作为已核查的交叉证据，按§6.8归属未定。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-066 — P069-G0363
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-100的specific_capacity=108.9mAh/g及原有字段，不认证其科学唯一性。具体来源判断：1C与100圈、106.5/115.2/108.9三容量确在同一个复合句，可保留条件。但样品NVP/NSC-50/75/100和值只由respectively列表对应，未见该组数值的独立样品复述；辅助SI图不可作为已核查的交叉证据，按§6.8归属未定。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-067 — P069-G0364
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-50的specific_capacity=78.9mAh/g及原有字段，不认证其科学唯一性。具体来源判断：正文同句明确10C/2000圈及三容量78.9/101.6/96.5和三保持率74.5/97.8/99.5%，条件可保留；但各值与NVP/NSC-50/75/100的身份只有同一个respectively列表，没有独立数值交叉证据，按§6.8整组来源问题已登记。不从图中读取新值或用容量除法认证保持率。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-068 — P069-G0365
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-75的specific_capacity=101.6mAh/g及原有字段，不认证其科学唯一性。具体来源判断：正文同句明确10C/2000圈及三容量78.9/101.6/96.5和三保持率74.5/97.8/99.5%，条件可保留；但各值与NVP/NSC-50/75/100的身份只有同一个respectively列表，没有独立数值交叉证据，按§6.8整组来源问题已登记。不从图中读取新值或用容量除法认证保持率。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-069 — P069-G0366
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-100的specific_capacity=96.5mAh/g及原有字段，不认证其科学唯一性。具体来源判断：正文同句明确10C/2000圈及三容量78.9/101.6/96.5和三保持率74.5/97.8/99.5%，条件可保留；但各值与NVP/NSC-50/75/100的身份只有同一个respectively列表，没有独立数值交叉证据，按§6.8整组来源问题已登记。不从图中读取新值或用容量除法认证保持率。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-070 — P069-G0367
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-50的capacity_retention=74.5%及原有字段，不认证其科学唯一性。具体来源判断：正文同句明确10C/2000圈及三容量78.9/101.6/96.5和三保持率74.5/97.8/99.5%，条件可保留；但各值与NVP/NSC-50/75/100的身份只有同一个respectively列表，没有独立数值交叉证据，按§6.8整组来源问题已登记。不从图中读取新值或用容量除法认证保持率。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-071 — P069-G0368
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-75的capacity_retention=97.8%及原有字段，不认证其科学唯一性。具体来源判断：正文同句明确10C/2000圈及三容量78.9/101.6/96.5和三保持率74.5/97.8/99.5%，条件可保留；但各值与NVP/NSC-50/75/100的身份只有同一个respectively列表，没有独立数值交叉证据，按§6.8整组来源问题已登记。不从图中读取新值或用容量除法认证保持率。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-072 — P069-G0369
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-100的capacity_retention=99.5%及原有字段，不认证其科学唯一性。具体来源判断：正文同句明确10C/2000圈及三容量78.9/101.6/96.5和三保持率74.5/97.8/99.5%，条件可保留；但各值与NVP/NSC-50/75/100的身份只有同一个respectively列表，没有独立数值交叉证据，按§6.8整组来源问题已登记。不从图中读取新值或用容量除法认证保持率。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-073 — P069-G0370
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-50的specific_capacity=48.6mAh/g及原有字段，不认证其科学唯一性。具体来源判断：10000圈、三容量48.6/89.3/81.1及保持率47.0/86.7/89.1%同句明确；20C在前一句测试介绍，按§2.1不继承。各样品绝对数值没有独立复述；结论89.3虽有20C/10000圈，但只称NVP/NSC material，未独立写NVP/NSC-75身份，不能当作该列表的独立样品认证。依§6.8全部保留归属未定。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-074 — P069-G0371
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-75的specific_capacity=89.3mAh/g及原有字段，不认证其科学唯一性。具体来源判断：10000圈、三容量48.6/89.3/81.1及保持率47.0/86.7/89.1%同句明确；20C在前一句测试介绍，按§2.1不继承。各样品绝对数值没有独立复述；结论89.3虽有20C/10000圈，但只称NVP/NSC material，未独立写NVP/NSC-75身份，不能当作该列表的独立样品认证。依§6.8全部保留归属未定。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8,13；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-075 — P069-G0372
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-100的specific_capacity=81.1mAh/g及原有字段，不认证其科学唯一性。具体来源判断：10000圈、三容量48.6/89.3/81.1及保持率47.0/86.7/89.1%同句明确；20C在前一句测试介绍，按§2.1不继承。各样品绝对数值没有独立复述；结论89.3虽有20C/10000圈，但只称NVP/NSC material，未独立写NVP/NSC-75身份，不能当作该列表的独立样品认证。依§6.8全部保留归属未定。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-076 — P069-G0373
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-50的capacity_retention=47.0%及原有字段，不认证其科学唯一性。具体来源判断：10000圈、三容量48.6/89.3/81.1及保持率47.0/86.7/89.1%同句明确；20C在前一句测试介绍，按§2.1不继承。各样品绝对数值没有独立复述；结论89.3虽有20C/10000圈，但只称NVP/NSC material，未独立写NVP/NSC-75身份，不能当作该列表的独立样品认证。依§6.8全部保留归属未定。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-077 — P069-G0374
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-75的capacity_retention=86.7%及原有字段，不认证其科学唯一性。具体来源判断：10000圈、三容量48.6/89.3/81.1及保持率47.0/86.7/89.1%同句明确；20C在前一句测试介绍，按§2.1不继承。各样品绝对数值没有独立复述；结论89.3虽有20C/10000圈，但只称NVP/NSC material，未独立写NVP/NSC-75身份，不能当作该列表的独立样品认证。依§6.8全部保留归属未定。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-078 — P069-G0375
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NVP/NSC-100的capacity_retention=89.1%及原有字段，不认证其科学唯一性。具体来源判断：10000圈、三容量48.6/89.3/81.1及保持率47.0/86.7/89.1%同句明确；20C在前一句测试介绍，按§2.1不继承。各样品绝对数值没有独立复述；结论89.3虽有20C/10000圈，但只称NVP/NSC material，未独立写NVP/NSC-75身份，不能当作该列表的独立样品认证。依§6.8全部保留归属未定。
依据：data/raw/legacy_supplement/P069_Boosting_the_interfacial_dynamics_and_thermodynamics_in_polyanion_cathode_by_car.pdf；物理页1,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-079 — P082-G0429
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中ZnFeHCF-0的specific_capacity=132.4mAh/g及原有字段，不认证其科学唯一性。具体来源判断：132.4/114.3/95.4容量及98.5/90.1/95.8%ICE只由三样品列表配对，未找到充分独立同值交叉复述。ZnFeHCF-2 relatively low不足以认证全部六个值，特别不能证明ICE排序；保留原值但整行不批准。15mA/g在同句，首圈由initial ICE/首圈曲线上下文按§6.11确认，窗口由¶25明示半电池协议继承。
依据：data/raw/legacy_supplement/P082_Low_Cost_Zinc_Substitution_of_Iron_Based_Prussian_Blue_Analogs_as_Long_Lifespan.pdf；物理页3,4,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-080 — P082-G0430
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中ZnFeHCF-1的specific_capacity=114.3mAh/g及原有字段，不认证其科学唯一性。具体来源判断：132.4/114.3/95.4容量及98.5/90.1/95.8%ICE只由三样品列表配对，未找到充分独立同值交叉复述。ZnFeHCF-2 relatively low不足以认证全部六个值，特别不能证明ICE排序；保留原值但整行不批准。15mA/g在同句，首圈由initial ICE/首圈曲线上下文按§6.11确认，窗口由¶25明示半电池协议继承。
依据：data/raw/legacy_supplement/P082_Low_Cost_Zinc_Substitution_of_Iron_Based_Prussian_Blue_Analogs_as_Long_Lifespan.pdf；物理页3,4,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-081 — P082-G0431
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中ZnFeHCF-2的specific_capacity=95.4mAh/g及原有字段，不认证其科学唯一性。具体来源判断：132.4/114.3/95.4容量及98.5/90.1/95.8%ICE只由三样品列表配对，未找到充分独立同值交叉复述。ZnFeHCF-2 relatively low不足以认证全部六个值，特别不能证明ICE排序；保留原值但整行不批准。15mA/g在同句，首圈由initial ICE/首圈曲线上下文按§6.11确认，窗口由¶25明示半电池协议继承。
依据：data/raw/legacy_supplement/P082_Low_Cost_Zinc_Substitution_of_Iron_Based_Prussian_Blue_Analogs_as_Long_Lifespan.pdf；物理页3,4,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-082 — P082-G0432
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中ZnFeHCF-0的initial_coulombic_efficiency=98.5%及原有字段，不认证其科学唯一性。具体来源判断：132.4/114.3/95.4容量及98.5/90.1/95.8%ICE只由三样品列表配对，未找到充分独立同值交叉复述。ZnFeHCF-2 relatively low不足以认证全部六个值，特别不能证明ICE排序；保留原值但整行不批准。15mA/g在同句，首圈由initial ICE/首圈曲线上下文按§6.11确认，窗口由¶25明示半电池协议继承。
依据：data/raw/legacy_supplement/P082_Low_Cost_Zinc_Substitution_of_Iron_Based_Prussian_Blue_Analogs_as_Long_Lifespan.pdf；物理页3,4,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-083 — P082-G0433
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中ZnFeHCF-1的initial_coulombic_efficiency=90.1%及原有字段，不认证其科学唯一性。具体来源判断：132.4/114.3/95.4容量及98.5/90.1/95.8%ICE只由三样品列表配对，未找到充分独立同值交叉复述。ZnFeHCF-2 relatively low不足以认证全部六个值，特别不能证明ICE排序；保留原值但整行不批准。15mA/g在同句，首圈由initial ICE/首圈曲线上下文按§6.11确认，窗口由¶25明示半电池协议继承。
依据：data/raw/legacy_supplement/P082_Low_Cost_Zinc_Substitution_of_Iron_Based_Prussian_Blue_Analogs_as_Long_Lifespan.pdf；物理页3,4,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-084 — P082-G0434
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中ZnFeHCF-2的initial_coulombic_efficiency=95.8%及原有字段，不认证其科学唯一性。具体来源判断：132.4/114.3/95.4容量及98.5/90.1/95.8%ICE只由三样品列表配对，未找到充分独立同值交叉复述。ZnFeHCF-2 relatively low不足以认证全部六个值，特别不能证明ICE排序；保留原值但整行不批准。15mA/g在同句，首圈由initial ICE/首圈曲线上下文按§6.11确认，窗口由¶25明示半电池协议继承。
依据：data/raw/legacy_supplement/P082_Low_Cost_Zinc_Substitution_of_Iron_Based_Prussian_Blue_Analogs_as_Long_Lifespan.pdf；物理页3,4,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-085 — P082-G0439
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中ZnFeHCF-0的capacity_retention=41.3%及原有字段，不认证其科学唯一性。具体来源判断：41.3%/39.0%对ZnFeHCF-0/1仅respectively两样品配对，无独立同值身份复述，按§6.8未定；6000mA/g同句明确，圈数留空。图像仅看身份与条件，不以柱高或曲线生成精确值。
依据：data/raw/legacy_supplement/P082_Low_Cost_Zinc_Substitution_of_Iron_Based_Prussian_Blue_Analogs_as_Long_Lifespan.pdf；物理页3,4,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-086 — P082-G0440
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中ZnFeHCF-1的capacity_retention=39.0%及原有字段，不认证其科学唯一性。具体来源判断：41.3%/39.0%对ZnFeHCF-0/1仅respectively两样品配对，无独立同值身份复述，按§6.8未定；6000mA/g同句明确，圈数留空。图像仅看身份与条件，不以柱高或曲线生成精确值。
依据：data/raw/legacy_supplement/P082_Low_Cost_Zinc_Substitution_of_Iron_Based_Prussian_Blue_Analogs_as_Long_Lifespan.pdf；物理页3,4,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-087 — P082-G0451
类别：样品归属；结论：排除。
理由：§6.3要求单一样品。as-prepared samples仅给共同下界而未明确GITT全体样品，不能当唯一材料，也不猜造四样品替代行；原记录完整归档。
依据：data/raw/legacy_supplement/P082_Low_Cost_Zinc_Substitution_of_Iron_Based_Prussian_Blue_Analogs_as_Long_Lifespan.pdf；物理页6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-088 — P089-G0504
类别：来源/条件口径；结论：保留原值。
理由：作者来源存在不能唯一裁定的数值或条件/统计口径差异，不以算术、曲线目测或多数表决替代作者结论；保留冻结572表中MnHCF@PEDOT-20的specific_capacity=87.0mAh/g及原有字段，不认证其科学唯一性。具体来源判断：87.0与87.7在非Results区域冲突，而Results没有初始87.0/87.7明值。§6.9无法用Results定夺，不能因摘要/结论两处一致就批准；保留87.0提案未定。句子未写initial/first且无首圈GCD上下文，清空cycle1；不由71.5/82.2%反算。
依据：data/raw/legacy_supplement/P089_Manganese_hexacyanoferrate_reinforced_by_PEDOT_coating_towards_high-rate_and_lon.pdf；物理页1,2,3,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-089 — P096-G0542
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFCN-3的initial_coulombic_efficiency=187.6%及原有字段，不认证其科学唯一性。具体来源判断：作者独立说明NFCN-3/4均ICE>100，只能确认187.6/204这两个值属于该二样品集合，不能分别确定两个值的先后。没有其他独立同值交叉证据，按§6.8保留顺序未定，不截到100或按约120/charge计算新ICE。
依据：data/raw/legacy_supplement/P096_Coordination_engineering_for_iron-based_hexacyanoferrate_as_a_high-stability_cat.pdf；物理页3,4,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-090 — P096-G0543
类别：样品归属；结论：保留原值。
理由：§6.8下样品与数值配对没有可确认的独立交叉证据，不按并列顺序重分配；保留冻结572表中NFCN-4的initial_coulombic_efficiency=204%及原有字段，不认证其科学唯一性。具体来源判断：作者独立说明NFCN-3/4均ICE>100，只能确认187.6/204这两个值属于该二样品集合，不能分别确定两个值的先后。没有其他独立同值交叉证据，按§6.8保留顺序未定，不截到100或按约120/charge计算新ICE。
依据：data/raw/legacy_supplement/P096_Coordination_engineering_for_iron-based_hexacyanoferrate_as_a_high-stability_cat.pdf；物理页3,4,5,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-091 — P099-G0551
类别：来源/条件口径；结论：保留原值。
理由：作者来源存在不能唯一裁定的数值或条件/统计口径差异，不以算术、曲线目测或多数表决替代作者结论；保留冻结572表中C-FeHCF的specific_capacity=126.9mAh/g及原有字段，不认证其科学唯一性。具体来源判断：Results把C/H两样品初始0.1C都写126.9，却同段明确说C初始低于H，文字内部不自洽。不能确定哪一个126.9或比较句错误，因此两条均保留来源冲突，不只凭曲线目测选择一个替代值。
依据：data/raw/legacy_supplement/P099_High_FeLS_C_electrochemical_activity_of_an_iron_hexacyanoferrate_cathode_boosts.pdf；物理页4,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-092 — P099-G0553
类别：来源/条件口径；结论：保留原值。
理由：作者来源存在不能唯一裁定的数值或条件/统计口径差异，不以算术、曲线目测或多数表决替代作者结论；保留冻结572表中H-FeHCF的specific_capacity=126.9mAh/g及原有字段，不认证其科学唯一性。具体来源判断：Results把C/H两样品初始0.1C都写126.9，却同段明确说C初始低于H，文字内部不自洽。不能确定哪一个126.9或比较句错误，因此两条均保留来源冲突，不只凭曲线目测选择一个替代值。
依据：data/raw/legacy_supplement/P099_High_FeLS_C_electrochemical_activity_of_an_iron_hexacyanoferrate_cathode_boosts.pdf；物理页4,6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-093 — P099-G0567
类别：来源/条件口径；结论：保留原值。
理由：作者来源存在不能唯一裁定的数值或条件/统计口径差异，不以算术、曲线目测或多数表决替代作者结论；保留冻结572表中C-FeHCF的capacity_retention=63.5%及原有字段，不认证其科学唯一性。具体来源判断：50C倍率保持率Abstract68.5%与Conclusion63.5%冲突，Results只给容量77.8/122.6而未直接报告这个百分数。不能自行算比值认证Conclusion或当Results数字，故63.5提案保留原值；50C同句保留、圈数空。
依据：data/raw/legacy_supplement/P099_High_FeLS_C_electrochemical_activity_of_an_iron_hexacyanoferrate_cathode_boosts.pdf；物理页1,4,6,10；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-094 — P0114-NMMO-112.4-unknown-rate
类别：来源/条件口径；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。五个NMMO容量对应六个倍率，主文确有数字但映射不完整；未从序号/曲线指定倍率，保留来源结构歧义，不以空条件掩饰不匹配。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S0167273826000020-main(科研通-ablesci.com).pdf；物理页4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-095 — P0114-NMMO-127.3-unknown-rate
类别：来源/条件口径；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。五个NMMO容量对应六个倍率，主文确有数字但映射不完整；未从序号/曲线指定倍率，保留来源结构歧义，不以空条件掩饰不匹配。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S0167273826000020-main(科研通-ablesci.com).pdf；物理页4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-096 — P0114-NMMO-137.5-unknown-rate
类别：来源/条件口径；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。五个NMMO容量对应六个倍率，主文确有数字但映射不完整；未从序号/曲线指定倍率，保留来源结构歧义，不以空条件掩饰不匹配。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S0167273826000020-main(科研通-ablesci.com).pdf；物理页4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-097 — P0114-NMMO-60.8-unknown-rate
类别：来源/条件口径；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。五个NMMO容量对应六个倍率，主文确有数字但映射不完整；未从序号/曲线指定倍率，保留来源结构歧义，不以空条件掩饰不匹配。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S0167273826000020-main(科研通-ablesci.com).pdf；物理页4；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-098 — P0131-rate-retention74.02
类别：样品归属；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。74.63/74.02归两个样品只有respectively顺序，无独立同值/比较身份复核；该组为2.0–4.0V，不用高压66.25%当同条件交叉证据。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S2405829726005258-main(科研通-ablesci.com).pdf；物理页5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-099 — P0131-rate-retention74.63
类别：样品归属；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。74.63/74.02归两个样品只有respectively顺序，无独立同值/比较身份复核；该组为2.0–4.0V，不用高压66.25%当同条件交叉证据。
依据：data/raw/papers/na_cathode_corpus/1-s2.0-S2405829726005258-main(科研通-ablesci.com).pdf；物理页5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-100 — P0171-missing-110.1
类别：样品归属；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。主文PDF恢复了辅助表缺失的样品下标，但120.3/110.1的列表配对无独立交叉证据，不能仅按顺序批准。
依据：data/raw/papers/na_cathode_corpus/A distinctive strategy of Sb doped quaternary oxide cathodes materials toward energy storage of electric equipment for sodium-io(科研通-ablesci.com).pdf；物理页2,3；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-101 — P0171-missing-120.3
类别：样品归属；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。主文PDF恢复了辅助表缺失的样品下标，但120.3/110.1的列表配对无独立交叉证据，不能仅按顺序批准。
依据：data/raw/papers/na_cathode_corpus/A distinctive strategy of Sb doped quaternary oxide cathodes materials toward energy storage of electric equipment for sodium-io(科研通-ablesci.com).pdf；物理页2,3；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-102 — P0171-missing-EIS-NMT
类别：样品归属；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。最快比较只能锁定NMTSb0.03=8.56e-11，无法分别锁定NMT/0.05/0.07的3.11/7.98/2.64；原首轮候选理由将组内一项交叉支持扩大到全部，现降为样品顺序未定。
依据：data/raw/papers/na_cathode_corpus/A distinctive strategy of Sb doped quaternary oxide cathodes materials toward energy storage of electric equipment for sodium-io(科研通-ablesci.com).pdf；物理页6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-103 — P0171-missing-EIS-NMTSb0.05
类别：样品归属；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。最快比较只能锁定NMTSb0.03=8.56e-11，无法分别锁定NMT/0.05/0.07的3.11/7.98/2.64；原首轮候选理由将组内一项交叉支持扩大到全部，现降为样品顺序未定。
依据：data/raw/papers/na_cathode_corpus/A distinctive strategy of Sb doped quaternary oxide cathodes materials toward energy storage of electric equipment for sodium-io(科研通-ablesci.com).pdf；物理页6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-104 — P0171-missing-EIS-NMTSb0.07
类别：样品归属；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。最快比较只能锁定NMTSb0.03=8.56e-11，无法分别锁定NMT/0.05/0.07的3.11/7.98/2.64；原首轮候选理由将组内一项交叉支持扩大到全部，现降为样品顺序未定。
依据：data/raw/papers/na_cathode_corpus/A distinctive strategy of Sb doped quaternary oxide cathodes materials toward energy storage of electric equipment for sodium-io(科研通-ablesci.com).pdf；物理页6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-105 — P073-full-first-reversible-efficiency-unverified
类别：来源/条件口径；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。first-cycle reversible efficiency93.1%没有本句ICE定义；保留属性映射未定，不与后续near100%Coulombic效率混同；补明PPy-coatedFe3O4身份。
依据：data/raw/legacy_supplement/P073_NASICON-type_air-stable_and_all-climate_cathode_for_sodium-ion_batteries_with_lo.pdf；物理页6；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-106 — P093-T2-S1-70
类别：来源/条件口径；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。Table2的106与正文平均108±3在数值不确定度范围内相容，不能再称彼此科学矛盾；但该表是均值还是代表曲线、与既有G0530如何去重未明，保留来源/重复上下文未定。
依据：data/raw/legacy_supplement/P093_Cathode_material_for_sodium-ion_batteries_based_on_manganese_hexacyanoferrate_th.pdf；物理页3,5；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-107 — P093-initial-S1-109-vs108
类别：来源/条件口径；结论：排除。
理由：不加入正式测量表；原候选数值与全部字段保留于本裁决CSV，不把配对、属性或去重缺据变成新金标。Abstract109@120、Results平均108±3@70、Conclusioninitial108及约1C循环起点不是已证明的同一个统计/测试记录；108与109并不构成超出误差范围的数值冲突，但新增一条initial108会与既有G0530潜在重复，保留去重/来源上下文未定。
依据：data/raw/legacy_supplement/P093_Cathode_material_for_sodium-ion_batteries_based_on_manganese_hexacyanoferrate_th.pdf；物理页1,3,8；来源锚点见原审核JSON的本记录sources
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-108 — MI-001
类别：材料来源/组成；结论：保留原值。
理由：保留来源明示的材料身份；具体缺项写来源未给出，不猜式、配比、路线或系列成员。原问题：NFM主体制备路线需核SI或来源信息，当前留空。
依据：outputs/audit/20261215-r0-material-source-followup/issue_decisions.json#MI-001；原论文P0107
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-109 — MI-003
类别：材料来源/组成；结论：保留原值。
理由：保留来源明示的材料身份；具体缺项写来源未给出，不猜式、配比、路线或系列成员。原问题：Ca/Ti优化段x/y=0.01、0.02、0.03没有逐项给出配对清单；仅列明确x=y=0.02最优样品，其他组合待SI，不宣称覆盖该优化系列。
依据：outputs/audit/20261215-r0-material-source-followup/issue_decisions.json#MI-003；原论文P0131
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-110 — MI-004
类别：材料来源/组成；结论：保留原值。
理由：保留来源明示的材料身份；具体缺项写来源未给出，不猜式、配比、路线或系列成员。原问题：NNFM-CaSn和NNFM-CaZr精确式待SI，当前留空。
依据：outputs/audit/20261215-r0-material-source-followup/issue_decisions.json#MI-004；原论文P0131
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-111 — MI-005
类别：材料来源/组成；结论：保留原值。
理由：保留来源明示的材料身份；具体缺项写来源未给出，不猜式、配比、路线或系列成员。原问题：LCT-397、LCT-937、LT三个对照的准确formula/dopants待补充来源；不能据397/937标签反推含量。
依据：outputs/audit/20261215-r0-material-source-followup/issue_decisions.json#MI-005；原论文P0141
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-112 — MI-006
类别：材料来源/组成；结论：保留原值。
理由：保留来源明示的材料身份；具体缺项写来源未给出，不猜式、配比、路线或系列成员。原问题：主文报告77合成样品/11组成，当前仅三个明确主样品和两个组成系列组；未枚举其他温度与组成，不能宣称本篇全材料覆盖。
依据：outputs/audit/20261215-r0-material-source-followup/issue_decisions.json#MI-006；原论文P0162
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-113 — MI-009
类别：材料来源/组成；结论：保留原值。
理由：保留来源明示的材料身份；具体缺项写来源未给出，不猜式、配比、路线或系列成员。原问题：主文仅指向SI Figure S8的其他rGO含量，未提供明确样品名/比例；未枚举，SI完整性未认证。
依据：outputs/audit/20261215-r0-material-source-followup/issue_decisions.json#MI-009；原论文P053
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-114 — MI-010
类别：材料来源/组成；结论：保留原值。
理由：保留来源明示的材料身份；具体缺项写来源未给出，不猜式、配比、路线或系列成员。原问题：undoped Na3V2(PO4)3的独立合成路线/精确空间群待SI，当前留空/只标NASICON。
依据：outputs/audit/20261215-r0-material-source-followup/issue_decisions.json#MI-010；原论文P056
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-115 — MI-012
类别：材料来源/组成；结论：保留原值。
理由：保留来源明示的材料身份；具体缺项写来源未给出，不猜式、配比、路线或系列成员。原问题：NVP对照独立制备路线和-50/75/100标签物理投料单位需ESI，未补造。
依据：outputs/audit/20261215-r0-material-source-followup/issue_decisions.json#MI-012；原论文P069
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-116 — MI-013
类别：材料来源/组成；结论：保留原值。
理由：保留来源明示的材料身份；具体缺项写来源未给出，不猜式、配比、路线或系列成员。原问题：四样品独立制备路线细节待SI；ZnFeHCF-1的精确结构待逐项支持。
依据：outputs/audit/20261215-r0-material-source-followup/issue_decisions.json#MI-013；原论文P082
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-117 — MI-015
类别：材料来源/组成；结论：保留原值。
理由：保留来源明示的材料身份；具体缺项写来源未给出，不猜式、配比、路线或系列成员。原问题：六个样品的完整计量式未报告/未取得；三个NW物相混合不能当作已洗纯正极。
依据：outputs/audit/20261215-r0-material-source-followup/issue_decisions.json#MI-015；原论文P092
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-118 — MI-016
类别：材料来源/组成；结论：保留原值。
理由：保留来源明示的材料身份；具体缺项写来源未给出，不猜式、配比、路线或系列成员。原问题：NFCN-1/2/3/4的四个准确式、具体制备参数需SI TableS1等，当前未知字段不补造。
依据：outputs/audit/20261215-r0-material-source-followup/issue_decisions.json#MI-016；原论文P096
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。

## OQ-R0-119 — MI-017
类别：材料来源/组成；结论：保留原值。
理由：保留来源明示的材料身份；具体缺项写来源未给出，不猜式、配比、路线或系列成员。原问题：两正极准确计量式和详细制备温时需补充来源，未从通式推算。
依据：outputs/audit/20261215-r0-material-source-followup/issue_decisions.json#MI-017；原论文P099
需确定：若要作已确认科学数据使用，须明确源文中的样品/条件/统计口径；本版不替作者补造。
