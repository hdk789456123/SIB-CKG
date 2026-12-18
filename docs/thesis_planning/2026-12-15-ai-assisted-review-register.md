# AI 辅助审核统一登记

2026-12-15起，用户授权暂不执行R7 GPU LoRA微调训练，其余继续计划，并由AI承担原计划中的来源审核工作，明确记录为“AI辅助审核”。本文件集中登记所有本轮审核入口、结果和实际改动。AI审核不填写真人签字，不称独立人工标注或盲评；无法确定的记录保留未解决状态。

## 审核登记

| 编号 | 计划任务与范围 | 来源与结果位置 | 当前结论与实际修改 |
|---|---|---|---|
| AI-R0-001 | R0：51对记录的70个条件争议及10对样品标签差异 | 来源：`outputs/audit/20261213-r0-condition-review-pack/pack/records.jsonl`；第一轮：`outputs/audit/20261215-r0-ai-assisted-review/`；最终：同目录 `adjudication_v1/overview.csv`、`decisions.jsonl`、`label_decisions.json`、`row_changes.json`、`verification.json`、`REPORT.md` | 已完成限定范围裁决并回写：17条件保留、53修正；10标签保留体系区分。金标合并及5篇草稿共6文件/51行注明AI辅助审核，原annotator/原复标/旧结果不改；572行完整语义审核与正式冻结仍待做。137原文锚点/82原产物/29其他绑定源检查及25相关测试通过；本次裁决新增API0 |

| AI-R0-002 | R0：572条完整来源/数值/样品/六条件及材料候选审核 | `outputs/audit/20261215-r0-full-source-review/inputs/`、`source_binding.json`；逐篇裁决 `reviews/`；模型回复 `model_opinions_v1/`、`model_opinion_summary.json`；`verification.json`/`REPORT.md` | 30篇572条既有记录逐17列提案覆盖完成：453常规/100未定/19排除替换，初审待办0不等于批准；79候选（60可引用新增、8待补辅助表、11未定）待核验。156来源/2259原文锚点通过，coverage_complete_v1/五份CSV均AI辅助且未应用；材料表空、召回/版本应用/冻结继续。旧千问24次1063591token、金额未知，本批API0/GPU0。详见第十一次同步。 |
| AI-R0-003 | R0：P0171/P079的8条缺失引文候选来源补录与二审 | outputs/audit/20261215-r0-full-source-review/sheet_addenda_v1/{P0171.md,P079.md,decisions.json,verification.json,REPORT.md,effective_candidate_queue.csv,effective_queue_binding.json}；可复现build_sheet_addenda.py、只读verify_sheet_addenda.py | 5条来源支持待版本化整合，3条降为样品归属未定；补录3个≤300字符PDF原片段，不改原表/金标/首轮审核。8绑定输入/2文件/24精确锚点与79候选有效队列校验通过；原156源不变。该阶段历史队列60待二审/5待整合/14未定，最新见AI-R0-004；新增API0/GPU0。 |
| AI-R0-004 | R0：全部79条漏标/替代候选来源二审及去重/条件完整性 | outputs/audit/20261215-r0-full-source-review/candidate_adjudication_v1/{decisions.json,effective_candidate_queue.csv,condition_repairs.csv,dedup_merge_plan.json,existing_record_followups.json,verification.json,REPORT.md}；生成adjudicate_candidates.py、验证verify_candidate_adjudication.py | 64来源支持待版本整合、14未定、1并入P092-G0511提案；新逐项审核71，承接AI-R0-003的8项。34条件修正、17列全覆盖；1343字段/199精确PDF锚点/79数值存在性、156原源不变检查通过。原gold及历史审核不覆盖；材料表/召回/冻结继续，新增API0/GPU0。 |

| AI-R0-005 | R0：30篇材料身份/对照/式/结构/路线的首轮来源盘点 | outputs/audit/20261215-r0-material-source-review/{decisions/,source_addenda/,materials_candidate.csv,sample_inventory.csv,unexpanded_series_groups.csv,field_reviews.csv,blank_fields.csv,open_issues.csv,excluded_contexts.csv,paper_overview.csv,verification.json,verification_probes.json,REPORT.md,SCOPE.md}；逐篇review_*.py与只读verify_inventory.py | 112具体样品/电极配方（含5配方与3未洗混合物），另2未展开系列组；1140字段/157精确PDF锚点/156原源/378旧产物/30输入检查通过，7类篡改拒绝。保留17开放问题及18式/10路线/5结构空值，不称全材料召回或R0完成；独立提案未应用，gold材料表仍空。新增API0/GPU0。 |

| AI-R0-006 | R0：AI-R0-005材料缺证补证与明确裁决 | outputs/audit/20261215-r0-material-source-followup/{material_changes.json,issue_decisions.json,effective_inventory.json,effective_materials.csv,source_refs.json,visual_reviews.json,measurement_followups.json,verification.json,artifact_sha256.json,REPORT.md}；独立verify_followup.py | 19项30字段更正，112具体/2系列组保持。P058空间群、P084作者近似式/PB相、P0141掺杂元素补明；2来源差异与1氧量未知明确保留，原17问题仍12开放/部分。649保护文件/9精确PDF重提/4页像素/CSV/21收据通过，64产物SHA；无有效新SI。P084七测量仅待联动，候选未应用/未冻结，R0未完成；本批模型API0/GPU0，21公开HTTP。 |

| AI-R0-007 | R0：19条排除/替换规范裁决及首个测量/材料版本整合 | data/gold/versions/ai-assisted-20261215-working-v1/{measurements.csv,materials.csv,cohort_dispositions.csv,candidate_dispositions.csv,exclusion_decisions.json,excluded_or_replaced.jsonl,measurement_lineage.jsonl,material_inventory.json,material_issues.csv,base_snapshot/,input_binding.json,manifest.json,verification.json,artifact_sha256.json,REPORT.md} | 19项裁决：8联合行对应18单样品、1重复归并、3质量/4属性/3钾体系排除；原始保留。617测量=572−19+64，另1候选归并；112材料/2系列组。100既有未定全保留、14候选未定另列，12材料问题开放/部分。P084仅3钠测量近似式联动、P093106在108±3内纠正。103输入SHA/2050锚点/全队列/CSV/数值重复0通过；默认旧数据未换，工作版未整批批准/冻结。本批API/网络/GPU0。 |

后续R1筛选、R2b图类型/qrels、R3实体/三元组、R4b主张/对照、R5题库/评判校准、R7训练候选语义审核，在实际开始时各新增一行。R7 GPU LoRA微调训练作为同一个任务暂不执行，数据审核和训练前准备继续。

## 每项必记内容

- 输入文件、记录ID/行号、SHA与论文/PDF位置；原始判断及完整原文保持可追溯。
- 审核执行者/模型、冻结审核提示与方法、逐次调用用量，实际账单未知时不写成0元。
- 逐项结论、引用原句、规则、歧义、是否需要视觉核查；多模型一致不等于原始证据正确。
- 机器验证能证明的引用存在性、记录覆盖、数值和身份一致性，与AI的科学语义判断分别记录。
- 所有实际修订文件、快照、审核方法字段及最终冻结/运行声明，均回链本登记表；修改前后保留独立记录。

`annotator=claude-draft` 等既有模型预填不能据此算成本轮审核完成。历史人工姓名/签字保留原貌，不由AI补填；若后续评测采用AI审核题库，须显式披露审核方式，不使用 `human_review_completed=true` 冒充真人审核。

## AI审核机制与披露位置

- 协议：`docs/thesis_planning/2026-12-15-ai-assisted-review-contract.md`。
- 共同来源/覆盖/登记检查：`backend/infrastructure/eval/ai_review.py`。
- S3/S4与消融入口：`scripts/run_controlled_qa.py` 的 `check_review()` 与运行manifest中的 `review`。
- 原版S2入口：`scripts/run_historical_qa.py`；S0/S1入口：`scripts/run_simple_baselines.py`，均复用上述审核方法标记，执行前后核对绑定。
- 每次实际AI审核题库还须在本表新增自己的条目；目前仅完成AI审核入口接线，没有假造一份“全题库审核完成”的声明。
- 本轮调用与逐字段来源检查实现：`outputs/audit/20261215-r0-ai-assisted-review/review_conditions.py`；原始首次实现另存 `review_conditions_executed_v1.py`。合并与12项Codex裁决：同目录 `consolidate_round1.py`。

## AI-R0-001 实际应用位置（2026-12-15）

- `data/gold/measurements.csv` 与 `data/gold/drafts/{P0209,P0217,P064,P069,P082}_draft.csv`：51行notes显式标注AI方法，逐行定位及前后原值在 `adjudication_v1/row_changes.json`，不代改原annotator。
- `adjudication_v1/decisions.jsonl`：70条件，`label_decisions.json`：10对标签，`r5_reference_links.json`：9条仅参考联动，均未冒称整行/题目批准。
- `adjudication_v1/snapshots_before/` 保存6文件原字节，`proposed_after/`保存应用字节，`file_changes.json`同时记录两侧SHA。原source_binding继续表达审核前身份；当前6项允许差异由新manifest解释，不能再照旧全量相等要求误判。
- 本次方法为Codex逐项来源裁决，参考原两模型意见；没有再次批量调用。原11次API/594859 token及未知实际金额记录继续保留。

## AI-R0-002 已审核位置与保留问题

- 当前6份 `outputs/audit/20261215-r0-full-source-review/reviews/{P0107,P0171,P0180,P056,P084,P093}.json`：41条完整字段审核提案、逐条状态/原文/SHA；`missing_measurement_candidates`中14条另列，不计入已批准金标。
- P084三条K+记录不属于钠范围；其Na首圈round-trip效率没有明示ICE定义，不能当受支持ICE属性；P0180的151.5Wh/kg按正负极总活性质量，不符合当前§3正极质量口径。这5条均仅提议排除，原始金标未删。
- 5条既有记录保留未定：P0171-G0136/G0142/G0143样品顺序无独立交叉证据，P0180-G0148正文0.5C与图3h的0.2C冲突，P093-G0530正文108±3与Table2=106同条件冲突。另P093 Methods总电极质量与Results活性质量不一致，全部相关行披露。
- 缺失候选包括P0171四个EIS扩散系数、103.5容量及两个顺序未定容量；P093表2五单元格（106未定）、S2初始130@120mA/g和S1初始冲突。没有从曲线上读新数字，图中标签仅用于核查已有报告的样品/来源。
- 手工来源裁决脚本 `review_manual_batch2.py`；初始页码/段落定位说明的更正版本保存在 `intermediate/batch2_initial_locator_notes/`，最终原文精确锚点已检查。新运行API0、GPU0。

## AI-R0-002 第二次进展同步

- 新增裁决文件 `reviews/P0114.json`、`P0131.json`、`P0217.json`、`P0221.json`、`P061.json`，累计11篇118条；每项都保留原17列、提案列、PDF原句物理页/SHA/字符锚点。其余19篇454条待裁决。
- P0114同级Results163.1/163.5冲突，NMMO五容量/六倍率不配，保留未定；P0131样品列表缺独立交叉证据未定，Ti-only名义式不含Ca；平均放电电压同句倍率可记录；前句1C不能借模型的“同句上下文”理由继承。
- P0217把合并110行提议替换成两个明确样品行，保留未知氧亏损x；P0221中点电压未证明为平均电压、whole-battery154Wh/kg不符正极质量口径，提议移出；P061默认70:30:5配方的130复述行提议合并，新增3.59平均电压及倍率归一化保持率候选。
- `global_condition_interpretation.md`解释§2.1按段落实验方法功能判断全局协议：P0180明示P2-MNIX半电池测试协议允许2–4.15V继承，不能只因标题是Results就拒绝；独立CV窗口与Methods两窗口均不够唯一指派另一测试。初稿更正保留在intermediate，金标未改。
- 千问平台本轮24次调用，输入829002/输出234589/合计1063591token，实际金额未知；全部逐次用量返回，无SDK自动重试。原始回复、缺失集合、错误页/引文及P096矛盾未被覆盖，未用P096失败自动循环重试。

## AI-R0-002 第三次进展同步

- 新增 `reviews/P0141.json`、`P0147.json`、`P0162.json`，每条保留原17列、逐字段理由、提议值、PDF页/文本SHA/精确区间；独立检查后累计198/572条、14/30篇，374条待审。`review_batch3.py`保存可复现的逐项提案生成过程，但运行结果只写新审计文件，不自动应用。
- P0141中只有LCT-667 128.12因摘要同公式同值交叉确认可归样品；首圈多样品容量及ICE列表缺少充分独立交叉证据而未定。78.35容量句没有5C/500圈，清空跨句条件；79.21%采用结论同值且完整写5C/500圈的复述。GCD温度不扩展到CV扩散系数，GITT 2.0–4.5V不套给所有GCD数据。
- P0147室温初始容量的CLP样品映射由独立命名容量与CLP1递增叙述/涂层量共同支撑；65°C列表未由室温列表代证，仍未定。半电池循环列表里的倍率/圈数不跨句继承；全电池97.25/99.77容量的0.5C出现在数值所在完整句，150圈保持率句未写倍率。原文5C/750mA·g⁻¹并记，不按1C=130推算改值。
- P0162分开名义组成与ICP实测组成，修正可由PDF确认的Com-NaNMFT/O3-NaNFM名称。P2/O3容量衰减配对和未有交叉证据的保持率归属保留未定；144在结论同值复述0.2C，依§6.1采用完整条件。全电池1–4.15V按同一连续正文实验段继承；77%/200圈的倍率只在前句，清空。新增63.2% @ 10C倍率保持候选，仍需与全篇漏标检查一并审查。
- 本批新增平台API调用0、GPU训练/LoRA微调0。原文锚点从此前503处增至788处，绑定156来源文件均不变；`verification.json`记录机器可证的覆盖与引文定位，不表示科学判断独立认证。R0金标及本轮之前的AI-R0-002提案均保持不变。

## AI-R0-002 第四次进展同步

- 新增 `reviews/P0204.json`，逐17字段保留原值/提案/理由和PDF精确锚点；R0完整来源审核累计15篇/226条，余346条。现有27条漏标/替代候选不变，新增平台调用0。
- P0204的NM/NCMT首圈容量与ICE以及3.44V平均电压所在句未写0.1C，清空相邻句倍率；NM 48.4%/500圈的2C也只在前句。NCMT 81.9%用Conclusion同值完整复述的2.5–4.15V/2C/500圈，按§6.1保留条件。
- 全电池率性能75.3/73.1/71.5/68.9是同一样品的倍率序列，逐个保留0.2/0.5/1/2C，不采纳模型的“样品顺序未定”。全电池正极名义式已补到相应记录并披露容量分母未说明；2.5–4.05V只出现在图注，本次没有继承到正文数据。
- 独立验证累计871处原文锚点、156个绑定来源文件不变，198→226条覆盖通过；AI-R0-002提案仍未应用，gold与历史IAA不变。本批GPU训练/LoRA微调0。

## AI-R0-002 第五次进展同步

- 新增 `reviews/P0209.json`，30条逐17列裁决提案；完整审核累计16篇/256条，316条待审。新增平台API0、GPU训练/LoRA微调0。
- 首圈四样品列表的NFM 140.6与NFMLZ 133.8在摘要有精确同样品/同值/0.1C复述，因此这两条容量保留倍率；NFML/NFMZ中间容量及ICE样品归属，以及300圈容量/保持率的中间两样品归属无独立数值交叉句，8条记录保留 `unresolved_sample_order`。NFM和NFMLZ两端有摘要/结论锚点。
- 首圈其他数值句中0.1C只在前句，倍率清空；2.0–4.0V/25°C按明确半电池Methods继承。全文10C结果段为100.4mAh/g，Introduction的100.3按§6.9留作冲突记录，Results值保持100.4。
- 全电池初始NFM/NFMLZ容量句同时写0.1C和1.5–4.0V，保留两个条件。模型意见针对NFM行先建议清除0.1C又在同一理由中说明条件同句，Codex重新核读原文后按原值保留。全电池后续保持率同句含1C/200圈；25°C及全电池窗口由全局Methods继承。
- 共享审核器累计核查945处原文锚点，156个绑定来源文件不变；机器验证只覆盖输入/引文/字段完整性，不代表无未定行的科学认证。原先26项全篇漏标候选在P0209检查后仍登记为27项；本篇未提出新候选，尚未认证全篇召回。

## AI-R0-002 第六次进展同步

- 新增 `reviews/P050.json`，逐17列来源审核12条，累计17篇/268条、余304条；27个漏标/替代候选数不变。本批API0、GPU0。
- P050首圈106.7mAh/g/95.9%同句报告，但倍率0.1C在前句；依§2.1清空，首圈与电压窗口按范围内同段证据保留。摘要近似96%不替代结果段精确95.9%。93.2mAh/g/87%@100圈也未把前句0.1C带入保持率。
- 368Wh/kg直接保留作者报告值，说明“up to”是其报告上限/最大值表述且分母细节未另列；不写lower bound。六个单样品倍率容量与倍率逐项配对，辅助表句点误解析保留原始逐字引文并标注PDF解析差异。3.4V局部斜坡特征提议从average_voltage排除。
- 机器校验累计982处原文锚点、156绑定源不变；R0提案仍未回写/冻结。

## AI-R0-002 第七次进展同步

- 新增 `outputs/audit/20261215-r0-full-source-review/reviews/P053.json`，26条逐17字段审核；累计18篇/294条，278条未审。汇总为225条常规提案、58条未定、11条排除/合并建议。27条漏标候选总数不变（17提议新增、10未定）。
- P053倍率序列PDF明确为0.01–1 A/g，规范化电流密度10–1000 mA/g；辅助表第一组数字/条件序列损坏，保留原辅助表引文并写明解析错误。两项恢复倍率容量为10 mA/g；0.1 A/g循环200圈的41.0/6.6 mAh/g分别保留。ICE句前的0.01 A/g不跨句继承。GCD窗口由半电池Methods继承；CV 1.4–4.3V由CV段直接确认。
- P053-G0257摘要63.8%与结论63.9%未通过Results数值确证，保留来源冲突；P053-G0259保留26.4%提案，同时披露Results 6.6 mAh/g与结论24.6 mAh/g的对应关系未解释，不作计算。P053-G0263/G0264的CV扩散系数只有respectively映射，没有独立数值交叉证据，按§6.8标样品顺序未定。模型建议跨句继承、自动采用结论百分数和按respectively批准配对均未采纳。
- `verify_progress.py`重新核验294/572条、17字段覆盖、156绑定来源SHA及1079个PDF锚点通过；全部仍为未应用提案，材料表空，整篇召回未认证。本批新平台调用0、GPU/LoRA训练0；R7训练门仍未授权。

## AI-R0-002 第八次进展同步

- 新增 `outputs/audit/20261215-r0-full-source-review/reviews/P054.json`，30条逐17字段审核；累计19篇/324条，248条待审。汇总为253条常规提案、60条未定、11条排除/合并建议；27条漏标候选总数仍为17提议新增/10未定。
- P054的NMFPPNb-2七项倍率与C倍率同句，未用1 C=90 mA/g换算电流密度字段；方法明确所有电化学测试25°C，半电池窗口为1.7–4.3 V，全电池方法同样明示窗口。全电池容量按正极质量计。NFMPP是Results对基准NMFPP的原文拼写，提案照录并标注可能笔误。
- P054辅助表在¶40/¶41间把82.3/58.2 mAh/g连续句拆开，PDF p6/p7共同绑定，分别为1/10 C。依§2.1，G0278/79的“same cycling condition”、保持率记录前句的5 C，以及全电池87.2%保持率前句的1 C均不跨句带入。Nb端点保持率75.9/82.3/77.1%仅有NB2=82.3%的独立样品数值复核；NB1/NB3顺序未定，Methods明示的名义式仍可单独登记。
- `verify_progress.py`重新核验324/572条、17字段覆盖、156绑定来源SHA及1225个PDF锚点通过；提案未应用、materials表空、整篇召回未认证。本批新平台调用0、GPU/LoRA训练0；R7训练门仍未授权。

## AI-R0-002 第九次进展同步

- 新增 `reviews/P058.json`，24条逐17字段来源审核；累计20篇/348条提案，224条待审。当前267条常规提案、66条未定、15条提议排除/替换；另35条漏标/替代候选（25提议新增、10未定），均尚未应用。
- P058低压y=0.25/0.5平均电压3.42/3.5和容量90/98，以及高压y=0.75/1的75/45容量端点，缺少独立同值样品交叉证据，6条保留未定。y=0.75的90%保持率可由结论独立确认；y=1的82%采用Results中完整写出100圈/1C的重复句。from 90只确定起始容量，不自行填第1圈。
- 三个联合样品行（约110 mAh/g、约400 Wh/kg、>91 mAh/g）按§6.3提议替换为6个单样品候选；另有低压Results中Mn-lean约100 mAh/g@5C的两个候选，披露摘要/结论泛称Mn-rich与Results的样品范围差异。3.7 V的平均嵌入电位未被独立证明为实测平均工作放电电压，提议移出average_voltage，但不反称必为理论值。
- 95 mAh/g的whereas分句与前半句1C/50圈在同一语法句，保留对应条件；前句倍率仍不继承。全电池窗口2–3.7V仅见独立图注，§2.1不允许跨到正文继承，窗口留空；全电池正极化学式按正文补入。已查看原PDF页图3/4/6，确认approx符号，未从曲线上读值。
- 额外核查P053/P054/P058的每条普通标量数字是否出现在所绑定PDF锚点，补全P053-G0255的41.0及P054-G0294的87.2跨页片段，科学裁决不变；旧提案和清单保存在intermediate。当前156个绑定来源SHA不变，1320个精确锚点、覆盖/格式和专项Ruff/py_compile通过。本批新增API0、GPU/LoRA0；金标与原人工记录未改。

## AI-R0-002 第十次进展同步

- 新增reviews/P064.json、P069.json、P073.json、P079.json共93条，累计24篇/441条，余6篇/131条。逐项原17列/提案/理由/源SHA与精确PDF锚点保留，未应用。
- P064的117容量按Results/Abstract确认1C；全电池85%/500圈基准未知保持未定。P069的15条多样品列表归属未定，泛称NSC不能认证NSC-75；前句20C/100C不继承。既有AI-R0-001仅限定条件，未当作整行批准。
- P073移除无数字25°C，联合行按明确共同数值拆候选；核看原PDF页5/6印刷数值与图例，未读曲线。69.1%有同值完整20C复述，57.2%的倍率不跨句借用；全电池候选保留负极质量基准，93.1%的ICE属性未定。
- P079含K材料明确用于Na存储；跨页同句150圈/10mA/g保留，不因页界清空。4条CV系数需有来源辅助表补录，10条全电池数据作为新增候选；不把≥750当精确750，不把平台当窗口。
- 本批新增23候选，累计58（39可引用新增、8待补辅助表、7来源冲突、4样品顺序未定）。重新验证156绑定源不变、1693精确锚点及覆盖/字段通过；机器验证不代表科学裁决独立认证。review_p064.py、review_p069.py、source_review_common.py、review_p073.py、review_p079.py保留可复现决定；通用辅助器只序列化明确逐项决定，不自动批准模型意见。
- API0/GPU0；金标、原复标和历史实验不改。材料表、全篇召回、未定处置及版本化应用/冻结仍待做；GPU训练与LoRA微调为同一未授权R7任务。

## AI-R0-002 第十一次进展同步：既有记录覆盖完成

- 新增reviews/P082.json、P083.json、P089.json、P092.json、P096.json、P099.json共131条，累计30篇572条提案（453常规、12来源冲突、88样品/条件归属未定、19排除替换）；原gold与复标未应用这轮提案。每篇可复现脚本review_p*.py逐项保留决定，不自动批准模型意见。
- P082保留摘要150与Results750mA/g差异，9项身份/泛称范围未定；P083不从CV/GITT借GCD窗口，两个高温初始约数保留温度归属未定。P089更正PEDOT-20投料标签与涂层比例，87/87.7因缺Results初始明值保留冲突；新增10候选。P092去除前句倍率，保留作者135%异常ICE；新145.3候选显式提示可能与倍率值重复。
- P096保留85.5的起点/终点歧义和187.6/204的身份未定；四个共同容量替代候选及六个全电池候选均有主文证据；不沿用结构失败模型意见。P099两样品126.9与比较句冲突、68.5/63.5保持率冲突均未硬判，不通过曲线读数或容量比值创造裁决。
- 视觉核查位置：pages/P082-005.png；pages/P089-001.png、002、003；pages/P096-005.png；均只核已有文字/符号/条件或定性歧义，未读取新的曲线数值。完整来源、理由与不同意见在各reviews/和REPORT.md。
- coverage_complete_v1/导出paper_overview.csv（30篇）、record_proposals.csv（572条）、unresolved_records.csv（100条）、exclusion_replacement_proposals.csv（19条）、candidate_inventory.csv（79条），全有review_method=ai_assisted及applied=false；同目录verification.json绑定30份审核SHA及五CSV SHA。不是新gold/benchmark/训练集。
- 重新核验156源不变、572条17字段覆盖、2259精确PDF文本锚点；六篇126条普通非扩散标量的数字/英文hundred在来源锚点出现。机器检查不能独立证明科学正确；专项Ruff/编译通过。新增API0、GPU0；历史模型金额继续未知。
- 下一项：79候选及8项辅助表补录、100未定/19排除替换处置、材料级标注和全篇召回；再版本化应用/验收冻结并联动受影响评测。GPU训练/LoRA微调同属未授权R7，仍未启动。

## AI-R0-003 实际补录与二审位置

- sheet_addenda_v1/P0171.md、P079.md：3个与冻结PDF文本逐字一致的≤300字符片段，有物理页/字符区间/文本SHA/PDF SHA。为新补录来源，未冒充原辅助表引文；原2份辅助表不变。
- decisions.json：8项原候选、完整17列提案、二审决定、理由、引文和方法证据，显式AI辅助且未应用。P0171-EIS的NMTSb0.03=8.56e-11有“最快”交叉支持；其余3.11/7.98/2.64不能据最大值分别认证材料，降为归属未定。P079四个CV过程值直接点名，支持待整合，不称正式金标批准。
- effective_candidate_queue.csv：全部79候选的原决定、二审决定与当前有效状态；由effective_queue_binding.json绑定30份首轮审核与二审SHA。当前60待二审、5来源支持待版本整合、14未定；原coverage_complete_v1/五CSV保留首轮快照，不覆盖旧结论或伪装后验修改。
- verification.json：8绑定输入SHA、2来源补录文件SHA、24精确PDF锚点、8科学计数法标量与79有效队列覆盖核对通过；原156来源及572条提案未变。机器验证不是独立科学质量认证，human_review_completed=false、gold_applied=false、gpu_training=false。
- build_sheet_addenda.py保留8项明确二审的生成过程；verify_sheet_addenda.py只读复核，Ruff/py_compile通过。新增API0、GPU0；继续其余候选、材料表、召回和版本化应用/冻结，R7仍未授权。

## AI-R0-004 实际候选二审位置

- candidate_adjudication_v1/decisions.json逐项记录79候选的原值、完整17列提案、字段前后与理由、原文SHA/字符锚点、辅助表路径、AI方法和未应用状态。71条新来源复核，8条承接AI-R0-003，不称新增79次独立评判。
- effective_candidate_queue.csv为当前队列：64来源支持待版本化整合、7来源/报告口径去重未定、7样品归属未定、1合并提案。旧sheet_addenda_v1队列与coverage_complete_v1/首轮79清单保留历史字节，不当最新状态。
- condition_repairs.csv保存34处条件更正：P0131不同窗口区分、P0162/P0171/P093明确全局方法条件补漏、P073的up to120不当精确圈数；P073的PPy-coatedFe3O4名称在逐字段裁决内补全。
- dedup_merge_plan.json保存P092液态145.3并入既有G0511的完整一行提案；应用前后需留档，当前未合并、未增加一条独立测量。existing_record_followups.json明确P093-G0530理由待联动：106在108±3范围内相容，未定点是代表值/均值及去重上下文，不再断言两数科学矛盾。
- verification.json重放79覆盖、1343字段、199精确PDF锚点与79数字存在性，核对30份首轮审核/30输入/AI-R0-003文件SHA及156源不变。核查能证明格式/来源定位，不能独立证明科学判断正确或全篇无漏标；专项Ruff/编译通过。
- 全部gold_applied=false、human_review_completed=false、gold_frozen=false，原记录annotator保留于合并提案。新增API0、GPU0；下一步材料级标注、召回、100既有未定/19排除替换及14候选未定的处置和版本化应用/冻结，R7训练仍未授权。

## AI-R0-005 实际材料盘点位置

- 新目录outputs/audit/20261215-r0-material-source-review/的decisions/覆盖30篇，逐项record、10字段理由、原PDF页/字符区间/文本SHA/PDF SHA、AI方法和未应用状态均保留。source_addenda/为新原文补录，原辅助表及旧源审核378产物不覆盖。
- materials_candidate.csv含112条具体记录，sample_inventory.csv另有identity_kind，unexpanded_series_groups.csv单列2组；112含5条相同主体不同电极配方、3条未洗混合物，不是112种独立纯化合物。P058五个y和P083十一个x来自作者明示序列，不冒充逐个作者命名或独立实测式。
- open_issues.csv有17项问题；112记录formula空18、synthesis_method空10、structure_type空5，dopants空60各有具体含义。P0162的77样品尚未完整枚举，P0131其余Ca/Ti组合、P0141三对照组成待补证；scope和excluded_contexts明确负极/前驱/器件及测试状态边界，未认证全材料或全篇测量召回。
- P089原PDF物理2/3页视觉确认EDOT为µL、空位□和水合·，原引文保持解析文本并在notes说明；三个PEDOT投料标签不误记成质量百分比，涂层不当体相dopants。12篇短引文收口及P069结构字样收敛的修改前24文件存intermediate/pre_final_evidence_refinement/，前后字段/SHA在pre_finalization_revision_log.json。
- verification.json重放30篇/114项/1140字段/157精确锚点，核对156源、378旧产物、30输入不变；verification_probes.json记录未改副本通过及7类反例拒绝，反例只改临时副本。Ruff/编译通过，无产品代码修改、未重跑全仓；机器验证不独立证明科学语义或原论文正确。
- 全部gold_applied=false、gold_frozen=false、human_review_completed=false。data/gold/materials.csv仍只有表头，本轮来源提案独立保存；measurements/原复标/历史test不改。新增API0、GPU0，历史实际账单继续未知；R7 GPU训练/LoRA微调同一项仍未授权。

## AI-R5-001 R5题库来源核对

原131候选逐条三态裁决见data/benchmark/v2/candidate_decisions.csv；6条既有机理模板按本文来源核对并补AI辅助rubric。实际冻结124题，不凑200；逐题来源与方法见item_sources.json及各split.review.json。审核为AI辅助审核，非真人、非盲评；107科学歧义按用户冻结决定双口径报告。

## AI-R5-002 R5费用标定与只读用量汇总

outputs/eval/r5/batch2-20261215/cost_pilot_10/保存10道dev题的52次逻辑调用、原始轨迹、SDK异常用量恢复及逐题/逐调用费用估算；3次原始异常含usage，恢复后仍有9次用量未知。汇总脚本scripts/summarize_r5_cost_pilot.py由AI辅助修改，原始模型调用记录和题库未修改。假设填补场景不当作实测、账单或正常质量认证。8题运行降级，正式评测未运行；没有人工标注/人工验收声明。论文数字仅记计数和带标签的费用，运行细项留在上述目录。

## AI-R5-003 R5调用修复、同题复测与评测设计

用户明确授权修复与相同10题dev复测；修改Judge/规划器短输出预算、Text2Cypher异步连接池循环生命周期、SDK异常usage/短输出元数据留存、Judge对答案内嵌指令的数据边界；评测改为五组test95及八组dev29、S4-dev同题参考，使用exact McNemar和配对bootstrap，机理仅3个test案例不报比率。代码、真实SDK请求测试、本地HTTP循环复现、全部逐次调用与原响应保存在outputs/eval/r5/batch2-20261215/。

短格式首轮42调用/10题中8降级，排除其作为最终验收；JSON对象模式部分轮6题/28调用捕获record/refusal指令劫持，停止后排除其作为最终10题统计，所有费用保留。最后cost_retest_10_schema的42调用/10题全有usage，0题级运行降级；Judge理由均值24.9字/最长39字。五次诊断单列，修复本次总117调用，公开价折算¥3.3672372，非发票；历史9次用量仍unknown。最终8道定量QA只有2/8成功，2道数值JSON未评分，故调用无降级不认证QA质量。题库及rubric零改；dev调试后对照仅探索性。正式评测和GPU训练未启动，报告/登记不冒称人工审核。

## AI-R5-004 单记录图查询、干净dev19与同题10题诊断

采纳：AI辅助修改backend/infrastructure/tools/{graph_tool.py,query_templates.py,factory.py}、backend/infrastructure/eval/graph_query_binding.py、backend/workflows/research/nodes/rewrite.py及对应4个测试文件；source_record_lookup参数绑定来源标题、样品、属性和六条件，保留原43字段供行绑定核验。查询改写max_tokens=256、enable_thinking=false，经真实SDK本地传输测试；空结果不再标verified，trace保留唯一测量ID。未向图导入gold，原题和rubric不变。

采纳：data/benchmark/v2/dev_ablation_19.{jsonl,item_review.json,review.json,provenance.json}排除调试A007/A013/B004/B013/C001/C002/D001/D002/E012/E013；19行逐字保留原dev，审核声明仍为AI辅助、不是人工标注。执行设计v3保留主表5×95，消融8×19加S4参考19，共646次，预算上限139元；正式执行仍未授权。

保留原值并写理由：绑定来源图未抽到A007的90起始容量，A013电压及P089温度/部分窗口缺失；不把题目参数或gold写回来源图。OQ-R5-001/002记录出处与版本处置。排除：本轮不能作为图谱门通过或正式QA认证。33次调用/10题均有真实usage，0未知；2题重复改写降级，全部保留不重跑。定量3/8，严格数值记录0/2；A007唯一返回行45并非目标90，另9题图行数0。公开价折算1.0272734元、每题0.10272734元；非实付账单，历史9次用量和总发票仍unknown。

结果与逐次用量：outputs/eval/r5/batch2-20261215/graph_retest_10/；复现入口scripts/check_r5_graph_lookup.py、run_r5_graph_retest.py、summarize_r5_graph_retest.py。支持环境100项针对测试、基础Python3.13全仓2995 passed/14 skipped；基础环境旧Ruff的9个UP038另保留，Python3.11项目环境make lint输出All checks passed!。84个audit目录/7873文件、341个旧评测文件及.env不变。计划/HANDOFF仅更新原三行，未运行test split、正式/消融、GPU或微调。

## AI-R5-005 JOIN查询、保守条件回填、原200条AI抽检及同10题一次复测

采纳：材料匹配仅使用HAS_MEASUREMENT连接到的Material字段；material_mention从过滤契约删除、保留可空输出兼容，schema和docs/kg-query-contract.md明确不参与查询。304条多支持测量按测量/证据对核验43字段；固定聚合每测量只计一次。AI辅助修改图核验、查询模板、Text2Cypher提示、schema、离线回填及评分/复测脚本，对应测试8项，登记不冒称人工代码或标注。

采纳：data/kg/v2.1-condition-backfill/仅3条测量6个空电压端点补值，节点/边身份与其余值不改；模型API0。838条显式窗口候选中38冲突（4.53461%），不覆盖原值。按属性覆盖前后表、逐条源文件/物理页/原片段定位及冲突日志均保留。全部3条补值加47条一致既有窗口抽样50，AI核20含全部补值，窗口20/20支持；不能写50条补值抽样或人工审核。草案6个平均/中点电压伪窗口已排除并加入反例，最终图未含。最终specific_capacity倍率+窗口6129/19880=30.83%，60%门失败，OQ-R5-003保留原值并披露。

采纳：outputs/kg_quality/v2.0/sample.csv原200条逐条核对材料身份、属性、数值单位、已有明确条件及原解析片段，正确148/200=0.7400，Wilson95%[0.6751,0.7959]。52条排除有≤40字理由；全部明确AI辅助审核+AI-R5-005，原行身份/证据/顺序未变。review_context.jsonl保存原行，decisions.jsonl逐项决定；分族精度见score.json。该值是过采样小族的未加权固定样本判对率，不能写成自加权全图总体估计，也非人工盲评。

保留原值并写理由：A007目标90起始节点不存在，当前绑定行45为50圈末值；A013缺窗口、P089缺温度及时间次序条件，本轮不借gold、题目参数或无关Evidence引文补齐。四题实际命中1/0/0/0，A007目标未命中；图门失败。所有限制保留于OQ-R5-001/002/003，不顺手重抽或重建。

排除并写理由：同10题v2.1复测不能作为正式QA或放量通过。outputs/eval/r5/v21-condition-retest-10-20261215/含一次10题33调用102185token、0未知用量、2题重复改写降级；定量3/8，数值记录0/2，Judge输出均值40.6token；公开价折算总0.82950140元/每题0.08295014元，发票unknown，旧9次未知用量不记0。预检相对路径错误发生在任何模型调用前，日志保留；修路径后实际10题只执行一次，题目/rubric零改。原审核仍引用AI-R5-001，不伪称重新人工验收。

验收：bare make test实际解释器/opt/anaconda3/bin/python 3.13.5，3003 passed/14 skipped；3.11支持环境针对测试110 passed，make lint All checks passed!。受保护194文件SHA、84audit目录7873文件与旧418R5文件不变。主numbers.csv保留150行，10条旧诊断/过时736预测移detail、旧已知费用小计存detail后更新，发票unknown。正式/消融、test split、R2和GPU训练均未运行。

## AI-R5-006 查询路由验收与两项指标/圈数修正（2026-12-16）

采纳：任务A查询层路由90/124及保守缩写规则保留；本次只对精确记录模板加入“题面未给圈数则x.cycle_number IS NULL”，未改统计模板、图数据或题库。A007由45 mAh/g/50圈变为零行。原conditions_exact更名conditions_stated_match，明确仅核对题面约束、不是准确率；新增answer_value_match，对照expected_value、单位及题目相对容差，参考值只在只读查询返回后使用，不输入路由。原始记录比较题不计算差值。以上为AI辅助代码修改与验收，不称人工标注。

实际直连v2.1只读诊断见outputs/eval/r5/query-routing-task-a-20261216/：dev routed22/29、with_rows4/29、conditions_stated_match4/29、answer_value_match3/13；test分别68/95、25/95、22/95、14/54。上一验收版分别dev22/29、5/29、5/29、3/13，test68/95、27/95、23/95、15/54。dev的A015/A023/A025全部保留；test的A047值匹配因新圈数约束减少一题，如实记录，不反调约束。图和题库SHA与上一版一致；真实Cypher对未指定/50/0圈两组谓词检查6/6，无数据写入。

验收命令make test（默认/opt/anaconda3/bin/python 3.13.5）原始末行：3025 passed, 14 skipped, 6 warnings in 80.58s (0:01:20)。PY=/opt/anaconda3/envs/sib-rag-py311/bin/python make lint及改动三Python文件专项Ruff原始末行均为All checks passed!。最初基础解释器直连缺neo4j，未产生查询结果，改用已有3.11项目环境完成诊断；不安装依赖、不改.env。模型/付费调用0；未运行QA/Judge/10题复测或正式放量，未扩写audit包。

## AI-R5-007 v2.4正式协议改绑与资源预检（2026-12-16）

采纳：outputs/eval/r5/batch2-20261216/protocols/仅在新目录建立本批协议；common的graph_nodes/graph_edges仅替换path与SHA，corpus、模型、judge、figure index、aliases等语义字段保持一致。旧execution_protocol_v3及其中5个协议SHA在执行前逐项核对，未改历史协议/audit。主库整库投影与v2.4源图完全一致：51091节点、106626边、34942 Measurement、5256 Material、双Material归属测量0；v2图检索从v2.4目录实际读到1条，整库内容SHA记录于graph_binding.json。只读，模型API0、图写入0。

采纳：新增scripts/check_r5_formal_resources.py，按127.0.0.1:7687/17687 socket白名单、生成模型构造拦截、HF离线执行。12/13预检返回generation_not_started且exit 0；blocked_network_attempts=[]，generation_construction_attempts=0，model_api_calls=0。no_entity_linking的protocol仍绑定独立graph_unlinked_final；按白名单将该配置接到主库7687后，整库投影以database_node_content_mismatch拒绝，故遵守门禁停止。历史资源清单使用27687，但该端口不在本轮白名单，未连接。

未运行646正式题次、S0–S4/消融结果或30条错误分析；无模型费用、无正式三表。题面/reference/rubric与data/kg、numbers、.env未改；36项保护输入SHA一致。详细原始日志在outputs/eval/r5/batch2-20261216/preflight.log，末行：{"status": "failed", "checks": 13, "stopped_at": "no_entity_linking", "blocked_network_attempts": [], "generation_construction_attempts": 0, "model_api_calls": 0}。继续需要确定no_entity_linking独立图的合规预检端点/隔离绑定；12个单项通过不替代完整门禁。

## AI-R5-008 获授权的正式R5执行与分层错误分析（2026-12-16）

采纳：用户明确授权批次2第3/4项，题库124题与原rubric不重做；主比较5×test95、8个变体×干净dev19及S4-dev19参考，共646题次。用户另授权只为no_entity_linking开放本机27687，补跑后的13项预检全为generation_not_started且无模型/外网调用；首轮失败记录保留。新执行协议和保护清单位于outputs/eval/r5/batch2-20261216/，旧协议/audit/.env只读；R5新test冻结前正式运行计数0，历史ADR-10 R2 test不运行。

采纳：新增scripts/run_r5_formal.py，固定组序、原共享评分器、逐题回答检查点、逐次真实usage和响应、分组费用投影；不重试失败题、不替换题目。¥139为本批上限、全局¥800保持，历史总发票unknown；qwen-plus单价附官方页快照，思考模式未指定时以较高输出价作预算保守估算，非实付账单。配对统计和双敏感性范围遵从冻结设计，机理不进入质量率。运行、统计及≥30错误案例的最终实测结论以后续本登记追加为准，尚未用计划数字冒充结果。


### AI-R5-008 进展：S0首轮与首批30条分析

S0-plan首次test95输出完整保存于outputs/eval/r5/batch2-20261216/runs/main_s0_plan/；固定评分定量含歧义1/92、排除歧义1/75，数值记录0/43，运行错误0。95次调用均有真实usage，公开价保守折算0.2351432元，非供应商账单；没有因低分重跑或改题。S1及其余组由scripts/run_r5_formal.py --execute按冻结顺序继续，实时权威状态为formal_status.json、budget_live.json及formal_execution.log，不凭本段断言后续完成，不得另起同组。

error_analysis_s0_ai.jsonl保存30条明确AI辅助审核+AI-R5-008的逐条诊断，固定Random(42)按numeric12/aggregate6/unanswerable6/multihop6分层抽取，30个不同题ID；冻结结果、参考、rubric与原始回答均不改。范围仅S0闭卷基线，不代表S4或全实验；后续系统诊断另行并入最终分析。D029保留原评分，披露语义拒答正则漏识别与越界化学断言同时存在；其余诊断仅相对于冻结参考与实际轨迹，不冒充对原论文的独立人工科学复核。


### AI-R5-008 进展：S1首轮结束

main_s1原95题首轮结束，固定定量含歧义26/92、排除歧义25/75；数值记录1/43，运行错误0，95次调用均有真实usage，共192665 token。S0/S1合计190/646题次与190次调用，公开价折算累计2.7043532元，未知usage0，供应商总账单unknown；剩余456题次的规划投影约69.0523532元，低于本批139元门，故原顺序进入main_s2。所有已失败答案保留，不重试挑结果。实时完成状态仍以formal_status.json及各run_manifest.json为准。


### AI-R5-008 进展：S2首批运行失败披露

保留原值：main_s2前3题A002/A003/A004的历史fast调用均因LengthFinishReasonError截断，usage实测输出及推理各8192 token，回答检查点记录historical_workflow_failed。首轮仍按冻结组序执行，失败计入分母，不调参、不重试、不挑结果。OQ-R5-006登记解释限制：最终须并列披露S2运行失败数，不把相对差距全部归因于系统能力；当前3题不是全组失败率，最终总数以完整首轮产物为准。


### AI-R5-008 进展：S1十条分层诊断与引用评分限制

采纳：error_analysis_s1_ai.jsonl逐条查看numeric4/aggregate3/multihop3；S1的unanswerable错误0，不强行补凑该层。10例均按AI辅助审核+AI-R5-008登记，不改题、答案或评分。E015/E020的正确主体来源伴随反证引用，固定解析器仍将反证计入引用精度分母，列入OQ-R5-007保留原值并披露。S0审核文件将误标为result_sha256的整文件SHA拆为result_file_sha256，并从原始绑定行填回真实result_sha256；30条答案与分数逐项一致，原始结果文件未动。


### AI-R5-008 首轮预算停止与离线汇总（2026-12-17）

保留原值：2026-12-16 22:13:35（Asia/Shanghai）预算门停止，S0/S1/S2/S3各95题共380题次已保存；S4及9个dev组共266题次未运行，不恢复旧组、不改变139元上限。四组固定定量含歧义分别1/92、26/92、15/92、12/92，排除歧义分别1/75、25/75、10/75、11/75。全执行集运行错误S2=40、S3=52，定量子集分别39、50；机理各3例仅定性。缺S4参考，24个预设双口径配对比较均未运行，三表中的空值不得解读为0分或无差异。

采纳：report_r5_formal.py离线复算原绑定结果并输出main_results.csv（10行）、ablation_results.csv（16行）、cost_latency.csv（28行）和paired_statistics.csv（24个未运行项）。增加全执行集/定量错误范围的显式区别，写入逐次调用错误链，并核对冻结协议、执行器、后端SHA和audit文件及目录清单。所有运行错误计入原分母，不靠删除错误题提高分数。

保留原值：784次调用中743次有真实usage，已知公开价小计19.4993429元；41次未知，预留101.4394624元，加剩余266题次38.703元，投影159.6418053元。operational_diagnostics.json逐次列出未知调用：36次域名解析gaierror、5次规划字段超80字的ValidationError。只读原日志未发新API，不把名称解析错误说成供应商服务器故障，不把未知用量或发票写0。OQ-R5-008保留预算停止，等待可核对用量/账单或用户明确的新预算决定；OQ-R5-009保留拒答检测解释限制。

采纳：分层AI辅助审核共70条（54个不同题ID）：S0=30、S1=10、S2=12、S3=18；登记编号统一AI-R5-008，逐条包含诊断、原回答、固定得分和绑定来源SHA，摘要见error_analysis_manifest.json。全部只用于错误解释，答案/评分修改0；不代表S4/dev或原论文独立科学认证，不称人工标注。无图谱/语料重建，无gold、题面、rubric、.env或numbers.csv修改，R7未启动。

本次收尾验证：make test使用/opt/anaconda3/bin/python 3.13.5，原始末行3043 passed, 14 skipped, 6 warnings in 83.26s (0:01:23)；较用户3032基线新增11项预算/报告测试。make lint与新增文件专项Ruff均All checks passed!。


### AI-R5-008 用户批准预算附录与安全续跑（2026-12-17）

采纳：用户在180元本批总上限审批项回复“我确认”。只续原冻结计划未运行266题次，原380题次及原139元停止记录不重跑、不覆盖；先做不含HTTP/模型调用的DNS/TCP/TLS连通性和三库整库投影校验。新增resume_r5_formal.py与8项回归测试，保护完整组前缀、拒绝已有/部分输出组、保持未知费用与预留、重复启动锁和授权SHA。原run_r5_formal.py、execution_protocol.json、题面/rubric、图谱及.env不改。新授权及已完成组文件SHA在原batch目录留存，后续实际进展以formal_status.json为准。

续跑前实际验证：resume_preflight_20261217.json的三次DNS/TCP/TLS全部passed（0 HTTP/模型调用），7687/17687/27687整库投影分别51091/106626、40553/79637、79737/112745节点/边且内容SHA匹配。make test实际末行3051 passed, 14 skipped, 6 warnings in 84.43s (0:01:24)；新增文件专项Ruff为All checks passed!。已执行resume_r5_formal.py --execute，只从main_s4开始，不重复S0–S3。


### AI-R5-008 S4首轮完成及再次预算停止（2026-12-17）

采纳：原380题次逐文件SHA未改变，新增S4首次95题后合计475/646；S4定量15/92与排歧13/75，数值记录0/43，运行错误49/95。主比较4对×两口径的8项配对检验已运行，dev参考和8变体171题次未运行。S4相对S0的Holm p为0.002075/0.007324；相对S1/S2/S3均未在各口径显示Holm显著差异，不能解释为等效，更不能忽略操作故障宣称图谱增益认证。

保留原值：1115次调用中69次缺失usage（50次DNS错误、19次结构校验），已知折算25.0634683元，未知预留218.6951936元，余171题次预估24.8805元，投影268.6391619元高于授权180元，故在S4组结束停止。免费连通性事后复查3/3通过且端点一致，不称间歇解析故障已根治，不新增模型请求。

采纳：补12条S4分层AI辅助诊断，累计82条、59个不同题ID，统一AI-R5-008登记，修改得分/答案0。三表与操作故障记录已更新；旧停止事实在pre_resume_status_20261217.json保留，原协议/数据/后端/审计包不改。批次2仍未完全执行，不擅自进入批次3。

S4图工具148次调用，28题有行、重复计85行、绑定失败0；该指标不是答题准确率。最终离线检查475条绑定结果与检查点一致，2623个运行产物SHA匹配，原380题次未变；8个主比较McNemar和Holm经独立重计数一致。82条AI审核的原回答、分数及行SHA逐条匹配，无新增模型调用。

### AI-R5-008 未知用量免费对账与连接诊断（2026-12-17）

采纳：scripts/reconcile_r5_usage.py只读冻结结果，生成69行unknown_usage_reconciliation.csv及usage_reconciliation.json；每行绑定题号、时间、模型、usage文件SHA与原预留。真实用量追回0，50次DNS错误与19次结构校验失败保持unknown；清单是对账材料，不是新增错误样本，不扩大82条AI错误分析计数。已安装SDK的MockTransport离线复现通过：模拟响应usage=40而当前记录器记录None；原因是异常附带response而记录器只取completion。仅是合成证据，未调用模型、未修改冻结后端，未冒充原始实际token。

保留原值：系统DNS/TLS12/12成功；192.168.0.1首次直接查询超时，后续两解析器UDP各3/3、TCP各1/1正常。dns_resolver_comparison.json保留这次反证，不能挑选单次超时宣布根因已定或挑选后续成功宣布根治。原36份保护输入、2623个运行产物SHA与审计树检查一致；新增API0、HTTP0、评分修改0、test重跑0。180元预算门及171题次未运行不变，详见OQ-R5-008。新增独立诊断脚本专项Ruff为All checks passed!；本轮全量make test未重跑。

### AI-R5-008 用户批准300元总上限并续dev首轮（2026-12-17）

采纳：用户明确回复“批准本批总上限 ¥300，继续剩余 171 题次”；全局800元不变，未知账单仍unknown，冻结预留算法不变。新增独立scripts/resume_r5_dev.py，只续9个未运行dev组，保留原139/180授权、停止快照及旧runner，原475题次的2628个文件SHA冻结，不重跑test，不修改后端、题面、rubric或gold。免费预检DNS/TLS3/3通过、7687/17687/27687三库整库内容一致，API0/HTTP0/图写入0。预算门在组前和组末继续生效。

实际验证：27项预算/报告/防重跑专项测试通过；bare make test解释器仍为/opt/anaconda3/bin/python 3.13.5，原始末行3059 passed, 14 skipped, 6 warnings in 82.99s (0:01:22)；新增入口及报告/测试专项Ruff为All checks passed!。新增8项回归测试，原300元授权、输入SHA、旧停止快照和预检写在既有batch目录，不新建audit。dev_resume_execution.log已启动执行，最终进展以formal_status.json为准，不提前记为完成。

### AI-R5-008 批次2全部执行及离线验收（2026-12-17）

采纳：646/646题次、14/14组首次执行结束；此次dev171题次、584次调用，未重跑原475题次或历史R2 test。最终main_results.csv10行、ablation_results.csv16行、cost_latency.csv28行均含双口径；test95/78（质量92/75）、dev19/18（质量18/17），24个机理案例只定性。24/24配对比较采用exact McNemar、10000次同题bootstrap、主4/dev8各自Holm；scripts/verify_r5_formal_results.py独立重计数与区间复算一致。646结果绑定、3902个产物SHA、原475题次2628文件、36保护输入、7873审计文件/642目录均核对一致；主表字节不变。

保留原值：dev参考S4为2/18与2/17；八组按s0_common/no_judge/no_rerank/no_entity_linking/regex_data/hyde_on/no_sparse/no_rewrite依次为2/0/0/3/0/0/1/3，排歧后正确数不变、分母17。全部dev Holm p=1.0，不能宣称组件显著增益或等效；no_entity_linking另受图版本差异限制。HyDE19/19运行失败且80次生成全部120推理token/正文0，登记OQ-R5-011，不据此否定方法本身。S4 test仍15/92与13/75、数值0/43，不将执行收齐视为质量认证。

采纳：dev新增17条定向分层AI辅助诊断，合并后99条、66个不同题ID，覆盖全部14组及numeric/aggregate/unanswerable/multihop；全部标AI辅助审核+AI-R5-008，原82条记录原样保留。只描述相对冻结参考/轨迹的症状，不代表随机总体误差率或原论文独立科学认证；答案/得分修改0。最终1699调用中76未知（50 DNS、26结构失败），已知公开价35.3537447元+未知预留224.4500224元=预算投影259.8037671元，实际账单unknown，本批上限300元及全局800元不变。三表、逐次费用和最终验收保存在原batch目录；R7未启动，按批次要求停止，不进入批次3。

2026-12-17收尾补丁登记：AI辅助审核+AI-R5-008，新增OQ-R5-012披露S2仍绑定v2.2而S3/S4主图已绑定v2.4的混杂因素，S2 vs S4不能仅归因于检索/图谱能力；真实SHA与四份协议/运行清单路径见该条，原评测和score_changes均不改。
本补丁账本落账：numbers.csv为145条数据/146物理行（旧156条中45条试跑/调试历史原值移入detail，新增34条正式主指标）；numbers_detail.csv为3580条（旧1993＋迁入45＋新增1542），正式新增行均绑定batch2-20261216实际来源、2026-12-17和指定report命令，覆盖主结果10行、dev16行、配对24行、成本28行与99条AI诊断；quality_certified=false，发票unknown，S2的40题运行错误分为29次长度失败和11题其他降级，不能全部称为截断。
账本校验例外明确登记：用户本次授权改变numbers.csv，其原保护SHA为`53cb3b37e56ba49e7a2c1cbfe3703db47f48c72eacdb5c70496f6a4086bf164a`，补丁后SHA为`e907d5acfa962a9cc96d94d6246547c3d65300893628fa3c3759b2cf7c443538`；冻结protected_inputs.json及原验收脚本均不改，在临时只读校验入口中仅对该文件应用授权SHA例外、其他35项照旧核对，并抑制验收报告写回；运行原verify_r5_formal_results.py得到bound_results=646、paired_contrasts=24/24、test_reruns=0，评测目录4033文件和audit7873文件/642目录均不变，新增模型/网络调用0，批次3未启动；直接使用旧保护清单校验新账本会因预期SHA变化而拒绝，该例外不追改或冒充旧冻结事实。

持久化校验入口（批次3小项C，2026-12-18）：`python scripts/verify_r5_ledger_patch.py`；原临时快照逐字保存在 `outputs/eval/r5/ledger_patch_20261217/{before.json,counts.json,ledger_provenance.json,migrate_metrics.json}`，其SHA见同目录 `snapshot_manifest.json`，不再依赖 `/tmp`。旧36项保护仍只允许numbers.csv授权SHA例外，原验收程序、保护清单和batch2产物不改；外层额外数据快照的figure_types.csv单独按本批授权检查100行标签及冻结SHA，计划/HANDOFF只允许顶部三行状态变化，其余历史正文冻结；不沿用旧临时脚本“批次3未启动”的历史状态作为当前结论。

## AI-R2-001 R2错误案例100条分层AI辅助审核（批次3，2026-12-17指令；2026-12-18落盘）

采纳：读取 `outputs/eval/r2/error_samples.csv` 原100行，逐条对照样本引文、C组既有预测和 `data/processed/mineru/` 的full.md上下文，并只读现行 `data/gold/measurements.csv` 作来源诊断。100条均逐列对应C/errors.csv；missed24/spurious24/value_off24/wrong_material23/wrong_property5，FN42/FP58。full.md锚点按paper_id从 `data/processed/corpus_registry.jsonl` 定位，行号写在reason中；未重跑提取、匹配或test评测。

采纳：`outputs/eval/r2/error_review.csv` 保留原9列、顺序与值，逐条增加verdict/root_cause/reason/review_method/review_entry；后两列固定AI辅助审核/AI-R2-001。`error_review_summary.csv` 为category×verdict×root_cause的23个非空组合，总数100。结论为确认错误38、匹配口径误报44、金标问题13、证据不足5；确认错误指确认存在提取错误，root_cause细化或纠正自动category，不能把原自动分类器的名称当作科学结论。

保留原值：这100条是按错误类及论文均衡抽样，不是全体错误的随机样本，不能按38%推算全库错误率。旧R2用470条test测量，现行r0-final为616条全库，两版分母不同；现行gold只用于检查来源，不重计旧分数。匹配口径误报含同一材料别名、标称式/实测式、同值跨属性碰撞、一对一分配和非穷尽gold外的有据测量，不承诺这些预测的所有条件都正确；精确/近似值及重复测量仍依原冻结计分。5条证据不足为输入第2/7/16/23/54行，分别是值-倍率列表不等长、NMTSb泛称与具体掺杂量、以及正文1C/8C矛盾，均保留原值并写理由，结局不悬挂。13条金标问题仅作诊断，不修改gold或历史分数；不扩大为本批科学修订。此为AI辅助审核，未获得人工独立认证或签署。

## AI-R2B-001 100张原图类型AI辅助审核与独立披露计分（批次3，2026-12-17指令；2026-12-18落盘）

采纳：填写前先保存 `outputs/eval/r2b/figure_types_original.csv` 与 `figure_types_original_sha256.json`，原100行human_type/annotator均空，100个image_sha256唯一并逐一绑定原图。直接查看100个image_path原文件后填写13类词表中的human_type、annotator=AI辅助审核及可见图像依据notes；列名human_type沿用旧表名，语义明确为AI参考。`visual_labels_before_scoring.json` 保存全部独立视觉结论，`figure_types_freeze.json` 在计分前冻结标签SHA `cab79e02df6b432a63d091a8143a3da43d15c0ce6edd2b21af692408f98cd52a`；原表其余11列逐格不变，标签冻结后不按预测调整。

采纳：`python scripts/score_figure_types.py` 通过image_sha256关联既有qwen3.8-flash的99条description.figure_type预测，缺F017按未命中计，准确率88/100=0.8800，覆盖99/100=0.9900，present-only 88/99=0.888889，Wilson95%[0.8019,0.9300]。layered_oxide=33/40、polyanion=28/30、pba=27/30。结果与逐图对照在 `outputs/eval/r2b/figure_type_ai_review.json` 和 `.md`；固定quality_certified=false、plan_acceptance_claimed=false、review_method=AI辅助审核、review_entry=AI-R2B-001。不使用eval_figures.py的human_reviewed合同，不把AI标签冒充该合同所指的人工审核。

保留原值：混合面板取主要可见图像；电压-容量曲线即使含多个倍率仍归gcd；微分容量、扩散系数、红外、DFT能垒及无法从原裁图确认成像方式的单元素分布图归other，独立等效电路归schematic。先前仅为检查预测格式读到过F001的一条预测，其余99条预测在视觉结论冻结前未读，故不是完全盲评；F001随后确实查看原图，未调用被评模型或其他模型API。单一AI判断、裁图与单标签边界及同论文图像相关性限制独立性，Wilson为固定分层样本的描述性区间；结果不是质量认证。

保留原值：批次3门①直接引用AI-R5-005既有结果，`outputs/kg_quality/v2.0/score.json` 为148/200=0.7400、Wilson95%[0.6751,0.7959]，200条decisions.jsonl保留AI辅助审核理由；本批未重新抽样、未修改、未重新计分。三道门的AI判断披露均已收齐，完成后停止，不进入批次4。


## AI-R3B-001 批次4共同holdout契约与SHAP机理复核（2026-12-18）

采纳：本条分别登记A（outputs/eval/r3b/regex_vs_llm_holdout.{json,md}及覆盖明细）与C（shap_mechanism_review.{csv,md}及shap_mechanism_checks.json）。共同holdout固定r0-final-20261215-v1全部30篇，616全量与524排除歧义集合；107为问题编号，其中92行在表中。两池均排除全部30篇，不调用模型API，不重跑历史提取或旧R2 test。

排除并写理由：指定1934篇同源正则候选6733条全部training_eligible=false，块级绑定未成立且unit为空；排除金标后比容量825、保持率5788条，合法训练0/0。LLM指定表分别去除234/99行，保留14992/7444行，相同技术过滤后13044/5097行。两侧预固定元素列、六条件及HistGradientBoosting参数在batch4_protocol.json；门失败时不单侧拟合，不补配字段，不把MAE/R²的null伪称0。与旧20261213候选盘点一致但冻结分母已更新，OQ-R3B-001记录解除科学前置缺口所需证据。

保留原值并写理由：A的机械匹配依既有1%值容差与材料规则，再要求全部六条件及canonical单位匹配；条件为空只匹配同为空，不作通配。LLM比容量覆盖84/377、66/326，保持率39/150、31/125；正则两口径均0（其单位为空且条件绑定不成立）。金标可构建特征行分别202/377、182/326、71/150、60/125；这些不是新模型准确率或科学认证，旧分数均不改。

采纳：C读取两个原importance/shap_values/explanation_metadata各200样本，逐项复算mean|SHAP|及加和，复核每任务27列（全部top15加所有指定可疑列），共54条AI辅助审核；42条保留原值并写理由，12条排除机理解释并写理由。排除仅针对科学解释，不删除模型列或更改数据。原始元数据实际seed=0/0，非指令背景所述20261212；按原seed核对200行位置，不重采样、不篡改元数据。

保留原值并写理由：n_dopants为抽取字符串计数、结构标志为子串，存在报道/家族代理；温度列900/950摄氏度回到P0463/P0537原文为煅烧条件，O3@P2/Na0.95/Cu1@NNFM等名称被当完整化学式，造成O/Na/Cu分数1。Na/O在全表并非近常数，不照抄背景假设；Li/Ti/Mg/Cu和高截止电压的局部机理参照仅说明化学合理性，不证明SHAP的因果、方向或普遍迁移。局部原文路径、行号和SHA及统计异常保存在审核文件。此为AI辅助审核，不称人工认证或因果验证。

## AI-R4B-001 批次4时间留出与三个候选证据案例（2026-12-18）

采纳：只读指定v2.1-r4b-provenance-20261213-v2的79997节点、325488边和publication_years.jsonl，未使用v2.0。年份文件2208条中2169为有效1900–2026年份，37未知、2未来2027，不能称2208条都有可用年份。cutoff在排序前固定2023：两侧只接受year<2023，2023–2026作为留出，未知与未来年份不加入任一候选/基线侧。

排除并写理由：25382条观察全部candidate_only/legacy_unverified且dopant_support_status=not_assessed，明确ControlObservation=0。早期3243条、留出21269条、未知/未来870条；留出潜在签名14560个不含已确认基体，不能作有效目标分母。有效候选0、明确基线0、有效目标0，Hit@3/5均null（0/0未定义），不输出虚构排序；OQ-R4B-001登记科学前置证据缺口。

保留原值并写理由：三个案例对应P0141层状氧化物高压保持率、P069 NVP倍率、P083 PBA循环稳定性。后来论文中的候选/文本比较测量和证据ID只作目标描述，不进入早期排序；早期同条件未认证示例按paper/id展示而非按分数排序，缺明确基线仍留空。P083大于80的值不能当精确80，P069界面N/S不能直接等同晶格掺杂。输出holdout_hit_at_k.json及case_studies.{json,md}，固定quality_certified=false、recommendation_ready=false。recommend()与路由均未修改。此为AI辅助审核，不是人工签署或已验证的推荐结果。

批次4复现入口：`python scripts/eval_batch4_offline.py`、`python scripts/review_shap_mechanism.py`、`python scripts/verify_batch4_offline.py`；输入与实现SHA见 `outputs/eval/r3b/batch4_protocol.json`、`batch4_inputs_manifest.json`，原始运行/单元测试日志保存在同目录。该入口只处理本次授权的离线检查，不改变任何既有评测文件或推荐入口。


## AI-R2B-002 — 批次5：10题离线图检索与100图图注配对（2026-12-18）

结论：采纳本批如实测量与AI辅助判定；保留全部原始图像、gold标签与99条千问描述；排除人工qrels、独立盲审及质量认证主张。
方法与输入：固定data/gold/figure_types.csv的F001–F100及image_sha256，逐张查看原图与caption。按既有图类型、原图和图注拟定10题与相关图集合，排名前冻结，qrels SHA256=f65125bbb77f0d6e8ab8f1b669591c761444ff2fc10fe9b4acdd56eeca73b643。CLIP仅加载本机OFA-Sys/chinese-clip-vit-base-patch16缓存、CPU编码100图及相同英文10题；VLM侧只读既有99描述的bge-small-en-v1.5绑定索引（包括原图注与来源上下文），以窗口最大余弦排名。HF_HUB_OFFLINE=1且socket禁止联网；没有模型API调用或F017重试。
结论数字：宏平均Recall@5为CLIP 0.1799206349206349、VLM描述索引0.5241269841269841，分别对每题命中/全部相关图后平均；100候选、10题，两侧均输出10份top5，VLM无F017，相关图分母仍保留F017。图注正确93/100=0.9300，Wilson95% [0.8625048526,0.9656807389]（精确值见JSON）；错配F009/F038/F071/F079/F095/F097/F098，逐条理由与原图SHA已冻结。
判断规则：父图图注包含本裁图面板即正确，不要求包含全部面板；OCR格式小错不单独计错。仅描述其它面板、不同测量/体系或图号且不对应本图内容则错误；正文泛提另一图不自动建立对应。
输出与运行：outputs/eval/r2b/batch5-20261218/{retrieval_candidates,retrieval_qrels,retrieval_freeze,clip_top5,vlm_description_top5,retrieval_comparison,visual_caption_decisions}.json及retrieval_comparison.md、retrieval.log；outputs/eval/r2b/caption_pairing_ai_review.{csv,json,md}。运行/计分为scripts/eval_r2b_retrieval.py、python -m scripts.score_caption_pairing；软件验证见batch5-20261218/{make_test,ruff}.log。
局限与披露：review_method=AI辅助审核，review_entry=AI-R2B-002，不是独立人工标注或人工qrels。题目复用此前看图认识且只涵盖图类型；相同英文输入对中文CLIP的适配不同；既有VLM索引含图注/来源上下文，不能把差值全归于VLM视觉能力。Wilson区间未校正同论文相关性。quality_certified=false、plan_acceptance_claimed=false。批次3图类型标签及其88/100结果未重做、未修改。

## AI-R4-001 — 批次5：Text2Cypher真实模型与Neo4j dev组件评价（2026-12-18）

结论：采纳一次真实组件测量；保留全部原始状态、草稿、修复与失败；排除“执行成功等于结果正确”及组件质量认证主张，缺口登记OQ-R4-001。
方法与输入：冻结data/benchmark/v2/dev.jsonl全部29题，未读/运行test题，题面/参考/rubric未改。生产AppSettings.chat_primary_model=qwen4-max，凭据从.env读取且不打印；真实bolt://127.0.0.1:7687只读Neo4j为v2.4（51091节点/106626边/34942测量）。只调用Text2Cypher.run，不含模板回退；保留原有call_json及一次Cypher修复策略，未作题级重跑。协议与执行脚本SHA在outputs/eval/r4/text2cypher_execution_freeze.json中，实际执行脚本快照executed_runner_snapshot.py与SHA相同。
结果：status=ok为18/29=0.6206896552（包括成功0行）；结果正确10/26=0.3846153846。分层：numeric可执行7/10、正确2/10；aggregate可执行0/3、正确0/3；multihop可执行3/3、正确0/3；unanswerable可执行8/10、正确8/10；mechanism可执行0/3、不报正确率。成功非空仅5题；49请求中21个响应不满足Cypher对象格式；4次Neo4j类型错误保留在逐题errors中。
计分核对：数值/材料/单位/显式条件须在同一返回行符合冻结参考，来源论文集合一致；不从混杂返回行中挑对的一条。未指定cycle时不接受老化圈数值。比较题须有两条来源匹配测量与差值；出版物题须有支持原文与来源。原生组件会将三次非对象JSON也叫unanswerable，D004/D010据冻结“显式null或成功0行”规则计错；JSONL Material:id与Neo4j_key映射修正A015，使用既有γ=1别名，不补数据/昵称。A017的NVP(γ=0)不在现有图别名表中，按当前契约计错，不临时猜拆括号。原始摘要、首次null核对摘要与最终三项差异均保留，未改questions/或usage/。
真实用量与预算：49次API全部有真实usage，input_tokens=103810、output_tokens=21712、unknown_usage_calls=0；沿用冻结公开单价估算¥1.6894600，vendor_invoice_CNY=unknown。历史实际账单未知，本次使用历史750元保守规划预留+本批50元逐请求停止门，规划总额751.68946≤800；750不是实测已花或可认证余额，不能据此证明平台实际累计账单。未知用量预留规则写在协议中，不将未知账单记0。
输出与运行：outputs/eval/r4/text2cypher_dev_execution.{json,md}、questions/、usage/、budget_live.json、execution.log、scoring.log、scoring_correction.json；scripts/eval_text2cypher_dev.py仅能新建一次执行，python -m scripts.score_text2cypher_execution作无API确定性计分（本次已冻结，勿重跑），软件验证见make_test.log/ruff.log。review_method=AI辅助审核，review_entry=AI-R4-001，quality_certified=false、plan_acceptance_claimed=false；不是人工标注，也不是盲测。

批次5账本补记：python scripts/append_batch5_ledger.py只追加批次3/4及本批实际产物数字，主表+4行为149数据行/150物理行，明细+470行；历史行/顺序改动0。完整source_file/SHA/字段指针见outputs/eval/r2b/batch5-20261218/ledger_append_provenance.json。批次3/4计算和旧R5分数均未重跑。


## AI-R4-002 — OQ-R4-001四项修复与一次真实dev29验证（2026-12-18）

授权范围与结论：采纳本次四项修复及真实单轮证据，OQ-R4-001在该授权范围内结案；保留全部失败和下降结果，排除“修复即提升/质量认证”的主张；完成即停，不进入批次6。review_method=AI辅助审核，review_entry=AI-R4-002，quality_certified=false、plan_acceptance_claimed=false。
四项实施：Text2Cypher只将对象含cypher:null叫unanswerable；数组/非法JSON/缺键/空串/其它类型叫invalid_output并记errors，逻辑循环最多2次，每次call_json(max_retries=0,retry_feedback=专用反馈)，不隐藏通用重试。call_json默认参数行为保留，0时不作运输层暗重试；graph_tool记录invalid_output降级，其余模板回退不改。本组件评测不调用模板。schema明确mentions为list of strings，提示词与新增第三个few-shot用any(t IN coalesce(m.mentions, []) WHERE toLower(t) CONTAINS ...)并禁止直接toLower数组；提示词仅用于本轮dev，不运行R5/test。
评分契约：新脚本scripts/score_text2cypher_execution_fix.py保持原同一行材料/属性/值/单位/显式条件/论文及全部返回行规则。参考可接受名称仅为norm(reference.material)与该题source_record_ids在r0-final对应gold_formula的并集；不拆括号、不猜γ、不改图别名。不可答仅认显式null或成功0行；invalid_output绝不算正确拒答，机理3题不报正确率。对AI-R4-001旧结果离线重打分仅A017错→对，10/26→11/26，API=0，详见old_result_rescore.json；旧文件全部保持原SHA。
真实验证结果：冻结新prompt/组件/runner/scorer/评分/预算SHA后，仅一轮dev29（sha256=35ac088890c0f09c7670b1eda0e0c643cac9e0d6039b68318a3197a9637f67eb），生产qwen4-max、只读Neo4j 127.0.0.1:7687的v2.4。状态ok7/unanswerable5/invalid_output17/rejected0/error0，可执行7/29=0.2413793103，正确3/26=0.1153846154。numeric正确2/10、aggregate0/3、multihop0/3、unanswerable1/10；mechanism3题不适用。47次请求=47次逻辑attempt，每题1或2次；35次响应仍为JSON数组，12次对象。原始请求/响应及行保留，没有因下降继续改prompt或挑结果重跑。
新旧解释：新报告/29行comparison同时保留AI-R4-001原分10/26、同新评分口径旧分11/26及本轮3/26；A017本轮真实返回0行所以仍错，不把离线评分修正当成新系统命中。契约修复使原先非法输出不再冒充拒答，但未消除真实模型不服从格式。该下降如实保留，不宣称达到性能质量门。
用量与预算：47次真实usage全部已知，input120282/output14826/total135108 token，公开价估算1.6476000元，invoice=unknown；旧R4 1.68946另计，两轮公开价合计3.33706元。沿用750元历史规划预留、R4累计50元停止门与全局800元门，规划总额753.33706；预留不是实测已花，未知平台账单不记0。逐请求真实用量、估价、上界预留及延迟见usage/与budget_live.json。
文件与可复核性：新产物仅outputs/eval/r4/fix-20261218/，含fix_guard.json（改前/改后SHA及理由、旧R4/题库/图谱/audit SHA）、运行前text2cypher_execution_freeze.json、questions/29、usage/47、报告、comparison、verify_fix.py、verification、日志与账本provenance。原scripts/verify_batch5.py、eval_text2cypher_dev.py、score_text2cypher_execution.py及r2b/batch5产物未改；旧batch5_guard仍冻结，仅text2cypher.py出现本次预期SHA差异。新脚本为scripts/eval_text2cypher_dev_fix.py与score_text2cypher_execution_fix.py，新测试tests/infrastructure/eval/test_text2cypher_fix_eval.py。
软件验证：make test首次因旧测试硬编码2个few-shot失败，完整保留make_test_initial_failure.log；仅将tests/workflows/test_graph_query_provenance.py预期改为3，仍逐条核验来源字段，改前后SHA在postfreeze_test_guard.json，未动已冻结运行代码。复跑make test为3135 passed, 14 skipped, 6 warnings in 80.11s (0:01:20)，解释器/opt/anaconda3/bin/python3.13.5；图相关和抽取/用量定向测试511 passed in44.92s。Ruff与project_ruff均用/opt/anaconda3/envs/sib-rag-py311/bin/python执行，实际日志随产物保存。
数字账本：numbers.csv不动，numbers_detail.csv仅追加204行，历史明细/顺序不变；每行有source_command/source_file/date/status，来源字段和SHA见ledger_provenance.json。一次真实执行命令：/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/eval_text2cypher_dev_fix.py（已运行且拒绝覆盖，勿重跑）；只读校验命令：/opt/anaconda3/envs/sib-rag-py311/bin/python outputs/eval/r4/fix-20261218/verify_fix.py，不调用API或真实DB、不执行test/R5。


## AI-R4-003 — C1提示词/重试恢复的单轮dev29对照（2026-12-18）

授权与预注册：只做用户指定C1，一次真实dev29，完成即停、不进入批次6。SYSTEM_PROMPT与AI-R4-001逐字同哈希339b69ea300d34fd3d90e2d478b15c43603aecd483e2410283f32c944f312f28；恢复2条few-shot、ontology原schema及call_json默认max_retries=2/默认反馈。保留AI-R4-002 invalid_output契约、显式null、来源限定gold公式评分、graph_tool降级与UsagePersistenceError重抛。未改mentions图数据/别名、冻结题库、rubric或gold。

方法：只读Neo4j 127.0.0.1:7687 v2.4、生产chat_primary=qwen4-max；每题至多2次逻辑attempt，一次call_json计1次，内部JSON重试不增加attempts。原生DB/guard修复及transport重试可能使单题超过3个API请求，因此按用户给定87设本轮总请求硬门；逐请求记录真实usage与延迟。冻结在首次API前写入，结果出现后未改prompt、不重跑、不择优、无模板回退。review_method=AI辅助审核，review_entry=AI-R4-003；不是人工标注或盲测。

结果：ok=10/29，correct=7/26；状态分布{"ok":10,"unanswerable":5,"invalid_output":14,"rejected":0,"error":0}；API=63；input/output/total=140524/27841/168365；未知用量=0；公开价估计¥2.2404700；vendor_invoice_CNY=unknown。历史750为规划预留，前两轮R4估计1.68946+1.64760另计；本轮结束全局规划¥755.5775300，R4合计¥5.5775300，均非账单认证。

判读：保留本轮原值并写理由：未达到预注册ok≥15/29且correct≥8/26阈值；排除“已恢复/已证明下降根因”的主张，证据缺口登记OQ-R4-002。AI-R4-001为ok18/29、原口径10/26、新口径11/26；AI-R4-002为ok7/29、correct3/26，三轮逐题29行比较保留。单轮同时恢复prompt和重试，无法分别识别两者影响，也无法排除模型随机性；同一dev已用于提示词开发。机理3题排除正确率分母；quality_certified=false、plan_acceptance_claimed=false。mentions数组提示本轮不加回，后续修改须另行授权。

输出：outputs/eval/r4/fix2-20261218/内fix2_guard.json、text2cypher_execution_freeze.json、SYSTEM_PROMPT.txt、questions/、usage/、budget_live.json、usage_totals.json、text2cypher_dev_execution.{json,md}、comparison_with_AI-R4-001_and_002.csv、execution.log、verification.{json,log}、make_test.log、ruff.log、project_ruff.log、ledger_provenance.json。运行：/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/eval_text2cypher_dev_fix2.py（仅本轮一次，已封存，不可重跑）；只读复核：/opt/anaconda3/envs/sib-rag-py311/bin/python outputs/eval/r4/fix2-20261218/verify_fix2.py。numbers_detail.csv仅追加本轮指标，numbers.csv不改。

旧证据：outputs/eval/r4/原文件与fix-20261218/全部保持原SHA；旧batch5及AI-R4-002 verifier对本轮授权修改的组件/测试出现SHA不一致属于预期，fix2_guard记录改前/改后及理由，未修旧verifier或快照。软件测试使用py311；原始统计见make_test.log，Ruff两日志保留。本轮不运行benchmark test/R5，audit只读，.env不改。


## AI-R4-004 — C1固定配置dev29五轮重复采样诊断（2026-12-18）

结论：采纳全部预注册重复采样证据；保留每轮结果及失败并写理由；排除择优轮次、根因认证和泛化性能认证。review_method=AI辅助审核，review_entry=AI-R4-004；不是人工标注。

方法：N=5、固定dev29原题序，生产qwen4-max、temperature=0.0、disable_thinking=true、max_output_tokens=4096、max_repairs=1，与AI-R4-003 C1完全同配置。SYSTEM_PROMPT sha256=339b69ea300d34fd3d90e2d478b15c43603aecd483e2410283f32c944f312f28；生产代码/提示词/评分器/题库/gold/图谱均未改。冻结文件先于首次API；每题至多2逻辑attempt，内部默认JSON重试不增加attempt数；每轮87/本轮435请求硬门，逐请求保留真实usage、延迟、round/item_id及连续编号。轮间不看结果调整、不早停择轮、不补跑；机理3题不进正确率分母；无test/R5执行、无模板回退。

实测：完整轮5/5，执行题次145/145；round-01 ok=15/29、correct=6/26；round-02 ok=13/29、correct=10/26；round-03 ok=13/29、correct=6/26；round-04 ok=14/29、correct=7/26；round-05 ok=14/29、correct=7/26。ok计数均值=13.8、样本SD=0.8366600265340756、范围=13–15；correct计数均值=7.2、样本SD=1.6431676725154984、范围=6–10。5轮ok范围未同时覆盖AI-R4-001的18/29与AI-R4-002的7/29；如实保留，不作额外因果结论。仅n=5描述性统计，不能证明根因，OQ-R4-002未撤。

费用：API=288，未知usage=0，公开价估计¥9.8786100，未知预留¥0.0000000，vendor_invoice_CNY=unknown。历史750为规划预留、前三轮R4估计5.57753另计；本轮后全局规划¥765.4561400，R4累计规划¥15.4561400；均非真实账单认证。stop_reason=None。

口径：报告每轮ok/29、correct/26及5轮均值±样本SD（ddof=1）、min–max；仅描述性统计，不做显著性检验，不挑最好轮作为最终数字。与001/002/003全部单轮并列，001同时保留原10/26及新口径11/26，不回改旧评分。若论文引用R4 dev测度，使用五轮均值±SD和逐轮明细；quality_certified=false、plan_acceptance_claimed=false。

产物：outputs/eval/r4/repeat-20261218/下repeat_guard.json、text2cypher_execution_freeze.json、round-01..05/、repeat_summary.{json,md}、budget_live.json、ledger_provenance.json、verification.{json,log}、verify_repeat.py、make_test.log、ruff.log、project_ruff.log。新增runner=scripts/eval_text2cypher_dev_repeat.py；运行命令为/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/eval_text2cypher_dev_repeat.py execute（已执行，一次性封存，勿重跑）；只读复核命令为/opt/anaconda3/envs/sib-rag-py311/bin/python outputs/eval/r4/repeat-20261218/verify_repeat.py。numbers_detail.csv仅追加、numbers.csv不变。

旧验证器披露：本轮新目录出现前以verify_fix2.verify()只读运行通过，记录verify_fix2_before_repeat.json。旧验证器还固定整个R4路径集合、精确账本末尾及旧状态行，因此新目录/授权追加后其原断言不再适用；verify_repeat原样运行并记录该失败，再以旧产物SHA、旧账本前缀及C1代码/提示词原SHA独立复核。未改旧verifier或快照，也未重写旧verification文件。完成即停，待决项21，不进入批次6。


## AI-R6-001 — 本机全新环境安装、文档一致性与质量门清点（2026-12-18）

授权范围与结论：采纳本步真实安装/验证失败证据和文档修正；保留依赖约束及生产代码原值并写理由；排除干净环境验收通过、远端CI通过、最终tag或R7已启动主张。review_method=AI辅助审核，review_entry=AI-R6-001；不是人工标注。完成即停，不进入批次6第二步。

独立环境：/opt/anaconda3/bin/conda create --yes --name sib-rag-clean-20261218 python=3.11 pip返回0，新环境Python3.11.18/pip26.2.2；未修改既有sib-rag-py311环境。按README用新解释器执行python -m pip install -e '.[dev,research]'，pypi.org连接超时，构建依赖setuptools>=72下载失败，返回1（296.292秒）。完整原始错误见clean_env_install.log；索引不可达不能推断版本不存在，不降低约束或借用旧环境。

实际验证：make lint PY=/opt/anaconda3/envs/sib-rag-clean-20261218/bin/python返回2，No module named ruff；同解释器-m pytest -q返回1，No module named pytest，测试未加载、无passed/skipped统计，不引用旧3143通过冒充本次成绩。make reproduce使用已冻结1934篇快照（sha256=720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a）与全新NIGHT_OUT，由外部文件保护仅允许写该新目录并禁止联网；原target未改。首次写旧latest.json被拒绝，PermissionError，make返回2、完成阶段0、preview=false；未启动建图/LoRA候选/来源审计/CPU训练。副作用边界与快照绝对路径要求已写README。

文档核对：离线读语料汇总2253篇、30篇gold(5/25论文、116/500测量)、R5 verified124题(29/95)、v2.4图51091节点/106626边/34942测量；DATA_CARD纠正572旧数与未冻结现态，保留日期历史记录并说明适用时间。PROMPT_CARD补当前C1 sha339b69ea300d34fd3d90e2d478b15c43603aecd483e2410283f32c944f312f28、qwen4-max/temperature0/disable_thinking=true、JSON数组invalid_output失败模式及五轮描述性口径；不改prompt或评分。README核对reproduce/lint/test/assets/status五target、安装extras与写入范围，纠正过时索引/题库/正式执行状态。R4五轮每轮及均值±样本SD均引用旧产物，不重跑、不宣称根因。

质量门：quality_gates.json记录conda创建pass、完整安装/lint/pytest/reproduce为fail、文档一致性pass、remote_CI=not_run（10.12.1.182不可达）、tag状态not_created、R7状态not_started；clean_environment_acceptance=fail，quality_certified=false。新增OQ-R6-001网络安装与OQ-R6-002复现写入边界，待决21→23；原OQ不改。HANDOFF/计划仅状态三行变更，历史段落冻结。

费用与产物：本步模型API=0、GPU=0、模型费用0，历史供应商账单仍unknown，未将未知记0。numbers.csv不动；numbers_detail.csv仅追加本步3行，来源quality_gates.json，前缀与指针见ledger_provenance.json。新产物在outputs/eval/r6-20261218/；仅受保护reproduce状态在outputs/overnight/r6-clean-20261218-ai-r6-001/status.json。复核命令：/opt/anaconda3/bin/python outputs/eval/r6-20261218/verify_r6_step1.py；逐项检查.env、数据/生产代码/旧R4/R5/audit、旧环境不变、无新usage、日志返回码、允许文档差异、账本仅追加与无tag。未运行远端CI/benchmark test/R5/第二步，未调用付费模型。


## AI-R6-002 — 干净环境安装重试与APFS独立副本复现（2026-12-18）

结论：采纳真实安装/隔离复现证据，保留测试失败并写理由，排除未达门的通过与质量认证主张。review_method=AI辅助审核，review_entry=AI-R6-002；不是人工标注。原生产代码/数据/评分/题库/图谱/.env不改，第一步所有文件冻结，新的同名验收文件统一_step2后缀。完成即停，push/远端CI/tag未执行。
安装：同一sib-rag-clean-20261218环境，原源、原约束、原pip install -e '.[dev,research]'命令；尝试1次，rc=0，耗时448.9秒。make lint rc=0，全量软件pytest rc=1；原始统计“1 failed, 3142 passed, 6 skipped, 4 warnings in 112.18s (0:01:52)”。关键版本和完整freeze随日志保留，未修改旧sib-rag-py311环境。GraphML边标量CR往返失败、clean缺lxml与旧环境lxml6.1.3的合成探针对照另登记OQ-R6-003；不补装不改代码绕过，不重跑测试挑结果。
隔离：cp -cR创建/Users/houdengke/Downloads/develop/sib_ckg_r6-repro-20261218；其中原make reproduce使用原仓冻结1934篇快照sha720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a及新NIGHT_OUT。49个只读来源链接保留冻结source_manifest绝对身份，APFS输入副本另存；原editable安装未改，clone cwd/脚本PROJECT_ROOT/sys.path优先加载副本backend。生产代码逐字同SHA；外部规则拒绝写原仓、两侧audit及全部网络。新的图、状态块、LoRA候选/来源审计、4组CPU属性模型和资产全部留副本，仅拷回status、阶段日志和摘要。
实际复现rc=0、status=completed_offline_jobs、preview=False、完成9/9阶段；来源审计technical_pass=True，计数={"source_batches": 7433, "train_examples": 2268, "material_targets_source_located_claim_unassessed": 5051, "measurement_targets_value_grounded_semantics_unassessed": 10851, "native_empty_targets": 57, "val_examples": 102}。R7只有候选准备/出处完整性核对，不是材料学认证或训练批准；quality_certified=false、training_authorized=false。模型API=0、GPU=0、模型费用=0；旧账单仍unknown，不将未知记0。R2/R5 test未重跑。
验收前置：仅安装/lint/pytest与reproduce全过才允许本地commit；否则不提交。现态详见quality_gates_step2.json；第一步失败保留。OQ-R6-001/002按本步证据追加处理，新缺口OQ-R6-003另记，待决22；HANDOFF/计划只改状态三行。numbers.csv不变，numbers_detail.csv仅追加本轮可回溯数字和0模型调用费用，来源SHA/指针见ledger_provenance_step2.json。
产物：outputs/eval/r6-20261218/的clean_env_install_retry.log、clean_env_versions_retry.txt、clean_env_freeze_retry.txt、clean_env_lint_retry.log、clean_env_test_retry.log、clone_creation_status.json、clone_source_path_bindings.json、reproduce_isolated.log、reproduce_isolated_status.json、isolated_reproduce_logs/、step2_guard.json、verify_r6_step2.py、verification_step2.*、delivery_manifest_step2.json。只读校验：/opt/anaconda3/bin/python outputs/eval/r6-20261218/verify_r6_step2.py。


## AI-R6-003 — 声明GraphML保真依赖、干净环境复测与本地提交（2026-12-18）

结论：采纳。review_method=AI辅助审核，review_entry=AI-R6-003；不是人工标注。仅pyproject.toml正式dependencies在networkx旁增加lxml>=6.1,<7，requirements.txt同步一行；没有修改生产代码、测试、数据、评分、图谱、题面或.env。此前第一/二步82个R6文件冻结不覆盖。
方法与实测：沿用sib-rag-clean-20261218，执行原命令 pip install -e '.[dev,research]'，install rc=0；实际lxml=6.2.1，属于授权范围，不宣称与旧环境6.1.3版本完全相同。make lint rc=0；全量软件pytest rc=0，原始统计“3143 passed, 6 skipped, 4 warnings in 81.96s (0:01:21)”，原GraphML标量CR测试通过；未改sib-rag-py311。准确命令见clean_env_status_step3.json。
复现：只引用AI-R6-002的reproduce_isolated_status.json（rc=0、非preview、9/9阶段）；本步未重跑make reproduce、R2/R5 test或任何评测组。R7仍candidate-only，quality_certified=false、training_authorized=false，无GPU/LoRA训练。模型API=0、GPU=0、模型费用0；历史未知供应商账单仍unknown。
登记与限制：OQ-R6-003末尾追加结案结果，待决22→21；HANDOFF/计划仅顶部状态三行更新，README/DATA_CARD/PROMPT_CARD本步不改。numbers.csv不动，numbers_detail.csv仅追加可追溯数字，指针与前后SHA见ledger_provenance_step3.json。只有install/lint/pytest三门全过才提交本步与此前未提交的变更；凭据扫描、提交哈希/统计/本地缓存待推送列表见local_commit_status_step3.json。远端CI=not_run、tag=not_created；未push，完成即停。
产物：outputs/eval/r6-20261218/*step3*；只读复核命令 /opt/anaconda3/envs/sib-rag-clean-20261218/bin/python outputs/eval/r6-20261218/verify_r6_step3.py。证据完整性不等于全部科学质量门认证。
