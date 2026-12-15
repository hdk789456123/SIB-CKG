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
