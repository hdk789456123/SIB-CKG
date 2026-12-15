# 当前交接与夜间执行入口
日期：2026-12-15
当前批次：2（单记录图查询及同10题复测已记录；图验收未达标，2题降级；消融dev19；全量未运行）
剩余待决项数：15（12项材料来源；OQ-R5-001/002图输入；1项R5放量授权；107项歧义冻结披露）

## 2026-12-15 当前入口：617测量/112材料工作版（AI-R0-007）

优先读取data/gold/versions/ai-assisted-20261215-working-v1/{README.md,REPORT.md,manifest.json,measurement_lineage.jsonl,cohort_dispositions.csv,candidate_dispositions.csv}。已实际整合617测量=572−19+64，另1候选并入P092-G0511；112具体材料/电极配方，2未展开系列组另存。原100既有未定仍全部在表中，14候选未定未加入；不能用本版直接报正式效果或声称金标冻结。默认data/gold/旧572/空材料表、旧IAA/test均未切换。

19项排除/替换已AI裁决：8联合行对应18逐样品记录、1重复归并、3质量基准/4属性支持/3钾体系排除，详见exclusion_decisions.json；完整原记录与排除副本保留。P084只3保留钠测量联动作者近似合成态式，4排除不恢复。P093的106在108±3内，旧绝对矛盾表述已纠正，去重/质量口径仍未定。103输入SHA、2050锚点、CSV/来源/全队列去向、0数值规范化重复通过，两脚本Ruff/编译通过。模型API/网络/GPU新增0。AI-R0-006也已报告/验证/登记，21历史公开HTTP非模型请求另计，勿重跑独占生成器。

下一步直接在本版来源清单上处理100既有/14候选未定、全篇测量漏标、材料系列/12开放或部分问题及保留提案批准，形成下一版本后冻结并联动R2/R5。不要重复准备同类审核包，不把617记录称617已批准；每大任务同步四文档。必要千问调用已授权；GPU训练/LoRA微调同属未授权R7，整体目标active。以下旧进展保留历史，当前状态以本节及主计划为准。

## 2026-12-15 执行优先级纠偏（优先于历史接续建议）

用户追问是否偏离最初计划；对照原目标与实际文件，确认工程校验/来源绑定/审计材料过重，R0定稿与正式实验推进偏慢。主计划顶部已记录纠偏；不再默认扩建同类审计包，以实际版本整合与原验收结果推进。当前materials.csv为0条，正式benchmark dev/test不存在，recommend()仍not_rankable；14/23清单勾选不是实际工作量或论文完成率。

立即接续：AI-R0-006限定材料补证批次已验证并登记，outputs/audit/20261215-r0-material-source-followup/保存报告、verification与64文件SHA，勿重跑独占生成器。19项30字段变化，112具体库存/2系列组不变，12问题仍开放/部分开放；P084七测量仅待联动，不恢复K/ICE排除；原gold未应用。649保护文件/9 PDF文本/4页像素/CSV及21HTTP收据已验，模型API0/GPU0。现在处理R0的100既有未定/19排除替换建议/14候选未定、全篇漏标及材料/测量版本整合；未决项保留并说明影响。其后联动R2/R5参考、完成原200题A–E审核与正式S0–S4/消融，再推进其他原定科学验收及R6。其他不依赖R0的既定审核可继续，工程只优先修阻塞或正确性问题。必要千问调用已授权，代审记AI辅助审核；GPU训练/LoRA微调同属未授权R7，不启动。

## 2026-12-15 R0材料来源盘点30篇完成首轮（AI-R0-005）

继续入口：`outputs/audit/20261215-r0-material-source-review/REPORT.md` 和 `SCOPE.md`。30份decisions含114项：112具体材料/电极配方（含5配方与3未洗混合物）+2未展开系列组；materials_candidate.csv只有112，不把group当实际样品或把112称独立纯化合物。1140字段/157精确PDF锚点与来源/导出验证通过，156原源/378旧产物/30输入保持；7类反例只在临时副本验证并全部拒绝，专项Ruff/编译通过。

本轮全部未应用；`data/gold/materials.csv`仍只有表头，原measurements/IAA/test不动。开放问题17项，精确formula空18、路线空10、结构空5。重点：P0162只确认三个-950主样品和两个组成组，未覆盖其77样品；P0131其他Ca/Ti配对不猜网格；P0141三个对照式待补证。新补录原文在source_addenda，AI方法/字段/范围外上下文及修改前快照均已保存，中央登记AI-R0-005。

下一步：先查找/绑定补充来源与解决材料开放问题，再全篇测量漏标复查、100既有未定/19排除替换/候选14未定联动，之后版本化应用/验收冻结并重跑受影响R2/R5。不要反复重建旧包或把30篇盘点当R0完成。API新增0、GPU0；历史实际模型费用仍未知。GPU训练和LoRA微调为同一个R7，保持未授权；整体目标active。

## 2026-12-15 R0候选79条来源二审覆盖完成（AI-R0-004）

R0的79条漏标/替代候选已全部形成来源二审结论：64条有来源支持待版本化整合、14条未定（来源/重复上下文7，样品归属7）、1条提议并入既有P092-G0511；不再有60条待二审。新审核71条、承接AI-R0-003的8条并重验绑定。补齐17列/原辅助表或已绑定补录引文，修正34处条件；P073补明PPy包覆并清除非精确120圈，P093的106与108±3相容，改为报告口径/去重未定而非断言科学矛盾。1343字段、199处精确PDF锚点和79个数字存在性检查通过，156源不变；机器检查不证明科学判断独立正确。结果在outputs/audit/20261215-r0-full-source-review/candidate_adjudication_v1/，统一登记AI-R0-004。全部未应用/冻结；既有572提案中的100未定和19排除/替换、材料表与全篇召回仍待收口，R0未完成。本轮API0/GPU0；GPU训练/LoRA微调仍同属未授权R7。

## 此前阶段：既有572条审核提案覆盖完成，候选状态以本文顶部为准

30篇/572条既有金标均已形成逐17列AI辅助来源审核提案：453条常规提案、12条来源冲突未定、88条样品/条件归属未定、19条排除或替换建议；既有记录待初审0条，但不是572条已批准。首轮另79条漏标/替代候选：60条可引用新增提案、8条原需辅助表补录、11条原未定；后续二审以有效工作队列为准。156绑定来源文件不变，2259处精确PDF文本锚点和覆盖/字段检查通过。coverage_complete_v1/已导出30篇概览、572条提案、100条未定、19条排除/替换、79条候选五份CSV，均显式AI辅助审核且未应用；报告见outputs/audit/20261215-r0-full-source-review/REPORT.md。材料表仍为空，全篇召回、未定项/候选裁决及版本化应用/冻结继续，R0未完成。本批新增API0/GPU0；GPU训练与LoRA微调仍为同一个未授权R7任务。

候选二审后续（AI-R0-003）：原需辅助表补录的8条已补齐2篇/3个PDF逐字片段，逐项二审为5条有来源支持待版本化整合、3条样品归属未定；P0171最快比较只能认证最大值，不能为其余三项配对背书。79候选当前有效队列：60条原常规提案待二审、5条来源支持待整合、14条未定（来源7/归属7）。首轮JSON/CSV与原辅助表不覆盖，结果和24精确锚点验证见outputs/audit/20261215-r0-full-source-review/sheet_addenda_v1/REPORT.md及effective_candidate_queue.csv。既有572条中的100未定另计；本批API0/GPU0，原gold仍未应用或冻结。

其余24篇/531条千问意见已收齐：24次真实API，input829002/output234589/total1063591 token，实际金额未知；每篇一次、SDK retries=0，无失败重复付费。23篇返回记录列表，本地仅恢复外层，缺失的论文问题/漏标集合仍记缺失；1篇P096有一条冗余条件自相矛盾（null与500），原始失败保留，未自动批准。389条意见的全部引文能按严格NFKC/空白定位，142条至少一处未通过，不能据此当科学错误率；所有意见继续与最终裁决分开，不把模型回复收集称为572条已审。旧70条件裁决应用版本、原复标与旧实验保持。GPU训练/LoRA微调仍为同一未授权后置任务。


## 2026-12-15 R0完整来源审核已启动（AI-R0-002）

在70条件争议收口后，已绑定全部30篇/335页PDF/572条金标及156来源文件，继续完整科学来源与样品/条件审核。现已逐17列审核6篇/41条，531条继续；31条形成常规提案、5条提议排除（钾体系/未支持ICE属性/非正极质量能量密度），5条来源或样品顺序未定。另14条漏标候选中4条未定，其余仍需完成引文补充及应用检查；全部提案尚未回写。156源文件不变、170处原文锚点/格式/候选覆盖检查通过，报告 `outputs/audit/20261215-r0-full-source-review/REPORT.md`。另确认 `materials.csv` 只有表头，材料级标注未完成，列入R0待办。本轮新增API0，未启动GPU；不是全量批准或gold冻结。


## 2026-12-15 R0条件争议AI辅助裁决已应用

51对记录的70个争议字段已逐项完成AI辅助裁决：17项保留、53项修正；10对标签保留当前显示写法及全电池/电解液体系区分。已更新 `data/gold/measurements.csv` 与5篇对应草稿，51行均注明 `AI辅助审核 AI-R0-001`，原annotator及5份原复标CSV保持。新目录 `outputs/audit/20261215-r0-ai-assisted-review/adjudication_v1/` 保存70项结论/137个精确PDF文本锚点、修改前快照、逐行/逐文件前后SHA、5处完整引文替换及9条R5候选参考联动；原82份第一轮产物逐字不变。

全部572行/30篇格式与引文检查、草稿与合并一致性、dev102/test470与非目标行不变检查通过；25项相关测试通过。无需新增模型调用，GPU未启动。完整审核方法和实际改动见统一登记 `2026-12-15-ai-assisted-review-register.md` 的AI-R0-001及 `2026-12-15-r0-condition-adjudication.md`。**本项只收口这70个条件与10对标签争议；572条完整科学来源/样品归属审核、gold正式冻结及R0其余验收仍未完成。** 旧条件差异表/原复标IAA与旧test结果保留为历史，不重写成新结果；R5候选尚未因参考联动而批准。GPU训练/LoRA微调为同一个R7后置任务，保持未授权。


## 2026-12-15 AI辅助审核第一轮与评测审核协议完成

已新建统一登记 `2026-12-15-ai-assisted-review-register.md`，集中记录实际AI审核的源、结果与应用位置。R0的5篇/51对/70条件已完成第一轮双模型来源复核（第一模型完整59字段、第二模型70）；发现17字段取值分歧，Codex按冻结规范与原文单独给出12字段裁决建议，58字段最终裁决和10对样品标签策略继续处理。原句/页码不匹配和P082首模型缺项保留，未自动放行；gold与旧test未改、未冻结。报告`outputs/audit/20261215-r0-ai-assisted-review/REPORT.md`，浏览`round1_overview.csv`；11次调用累计594859 token，实际账单金额未知。

S0/S1、原版S2、S3/S4和消融已支持显式AI辅助审核声明，记录human_review_declaration_supplied=false，逐题完整审核/题库与来源SHA/中央登记/执行前后漂移检查通过；未解决题目不能混入已批准题库。不伪造真人身份或人工IAA。新增20项，相关127项通过，最终全仓2977 passed/6 skipped（84.10秒）；Make lint和范围Ruff通过。合同`2026-12-15-ai-assisted-review-contract.md`。GPU LoRA微调训练作为同一个R7任务暂不执行；其他计划继续。

## 2026-12-15 真实受控资源预检通过与AI辅助审核授权

S3/S4/regex_data均由原生CLI实际预检通过：共同256944片段Chroma/稀疏索引、本地编码器/重排/实体模型真实CPU推理、图像索引查询和对应独立Neo4j整库精确核对完成；S3按配方无需图查询库。状态resources_verified_generation_not_started，0外部网络尝试/0生成API，无QA分数。报告`outputs/audit/20261215-r5-live-resources/REPORT.md`。

最新用户授权：除GPU训练和微调外继续全部计划，由AI完成需人工判断的工作并如实记录为AI辅助审核；必要模型付费调用可直接执行。统一登记文件`docs/thesis_planning/2026-12-15-ai-assisted-review-register.md`，每次记录输入、出处、结论、歧义、实际改动与调用用量；不得伪造真人签字或把AI意见称独立人工盲评。当前先复核51对金标条件争议，未修改gold或旧test。

## 2026-12-15 Neo4j 真实本地数据库验收完成

Neo4j 5.26.35 已运行：来源图 `bolt://127.0.0.1:7687`（51,110节点/106,666关系/34,942测量），正则对照图在独立 `17687` 端口（40,553节点/79,637关系/8,551测量）。两图连续导入两次后全部节点/关系属性与绑定JSONL一致；重启后再次全库核对、全部43,493条测量投影、来源6属性36组/正则2属性9组的完整统计成员及独立SQLite算术均通过。两库各6类模板真实EXPLAIN/执行/筛选排序检查通过、7唯一约束/12索引ONLINE；掺杂模板因输入没有DOPED_WITH返回0，不代表掺杂质量通过。505保护文件不变，0模型API/GPU，默认应用配置未切换。合同 `2026-12-15-neo4j-live-validation.md`，报告 `outputs/audit/20261215-neo4j-live/REPORT.md`。

全文256,944片段编码与Chroma/CSR/来源目录于2026-12-15 08:04自动完成，全分片回放和4条实际检索/引用冒烟通过；manifest SHA `a75cbeeff354842b81bef38e2f012621ed94b328d4f29ed850a1c397c66be4db`。旧编码/等待进程已成功结束，无需重启；功能通过不等于相关性或正式QA通过。

后续授权（2026-12-15）：用户允许按计划直接进行必要付费模型调用，逐次记录用量与费用；AI可对51条金标条件争议给出带出处的逐项建议，记录为AI辅助复核，不能填成人工签字或自动冻结金标。AI辅助来源审核已获授权，结果需披露审核方式并保留歧义，不能伪填真人签字；GPU训练门保持未授权、微调最后。下一项为实际受控资源预检与开发联调，正式评测仍须满足明确审核与冻结合同。

最新（2026-12-15）：图谱聚合来源与完整性工程完成。按家族/属性/单位的完整记录统计现由固定参数化模板执行，避免统计请求被改成局部top结果。普通应用标为查询结果自洽，受控S4再对绑定图逐行核验全部成员/组并重算数量、均值、极值；自洽但不完整的结果仍拒绝。统计摘要进入回答/Judge和独立graph引用，所有参与论文不自动计引用；原始数据未审核、重复报告及条件混合明确保留。完整来源34942行/36组、正则8551行/9组经SQLite独立核算；两图原生流程配明确替身共6次模型调用，0真实API/Neo4j。新增54后端/2前端测试，全仓2957 passed/6 skipped（116.87秒），前端58/类型检查、Make lint及505保护文件通过。合同 `2026-12-15-graph-aggregate-provenance-contract.md`；报告 `outputs/audit/20261214-r4-aggregate-provenance/REPORT.md`。真实数据库、领域QA与R5统计题验收仍待完成。

上项历史下一步已完成：2026-12-15来源/正则两套独立Neo4j已运行并验收，当前状态见顶部。后续不要把早期“无镜像/容器”或“编码进行中”的记录当现状。

此前（2026-12-14）：受控评测 SDK 自动重试隔离完成。S0/S1、S2 父进程模型传输与 S3/S4/消融现固定 SDK 自动重试为 0，并覆盖生成/快速模型/独立 Judge/HyDE；普通应用未设置时沿用默认。三个执行入口拒绝非零/缺失/布尔设置，配置及身份记录包含该值。429/500/超时的真实安装客户端本地模拟均只有一次请求；流式失败及普通回退仍分两次持久化，未知 token/金额不归零。新增33项、相关128项、全仓2903 passed/6 skipped（108.63秒），Make lint和变更空白检查通过，484保护文件不变。冻结S2原生九节点流程配明确替身再次通过（70模块、4次替身调用），真实索引未完成仍拒绝升级。0真实模型API/人审/GPU；供应商账单、正式QA/消融及其他科学门仍待验。合同 `2026-12-14-sdk-retry-control-contract.md`，报告 `outputs/audit/20261214-r5-sdk-retry-control/REPORT.md`。


此前（2026-12-14）：图查询来源绑定补齐。`BoundGraphRowAttestor` 从绑定图核对受控返回行，
模板和Text2Cypher共享完整字段合同，缺列/错值/条件/假来源/假引文/伪pass/冲突别名被拒；
原有一次修复额度不增加。查询文档恢复原始样品/公式，规范化成分另存；未审核和正则来源
传到核验/引用，界面显示“正则抽取候选”“来源主张未审核”。

合同`docs/thesis_planning/2026-12-14-graph-query-row-binding-contract.md`，报告
`outputs/audit/20261214-r4-query-row-binding/REPORT.md`。43493来源/正则行的JSONL投影重放通过，
真实Neo4j未跑；原生流程配本地替身验证两种图状态。新增29后端/2前端，后端2870 passed/
6 skipped（102.04秒），前端56/类型检查、Make lint、136保护文件通过。0真实API/人审/GPU。
只认证返回行与输入图一致，不证明查询过滤完整性或语义正确；全量索引原进程继续，整体active。

最新（2026-12-14）：正则结构化数据替换消融工程通过。入口`scripts/build_regex_ablation.py`，
配方`regex_data`需配绑定的`regex_data_manifest`，只换结构化图，其他模型/原始文本/索引/设置与S4一致。
实际图在`outputs/audit/20261214-r5-regex-data-ablation/graph_v1/`，其中`protocol.json`用于受控入口。
8551未核验候选（1013容量/7538保持率）、9963来源见证、40553节点/79637边，1934书目不变；
原正则弱假设保留、没有教师测量/材料事实，不能作为人审训练数据。

完整原文重放验证后，实际资源门仍因全量索引缺失退出2；错误原图冒充正则图被拒，
0真实模型API/网络/数据库构造。独立全量来源/原转换器/图关系检查通过，11新增/相关79项、
全仓2841 passed/6 skipped（118.25秒），Make lint通过。合同
`docs/thesis_planning/2026-12-14-regex-data-ablation-contract.md`，报告同审计目录`REPORT.md`。
不得把新共同片段分块候选和旧R3b 1200字符Markdown候选混用；正式QA/统计和R3b可信同holdout仍缺。
人工/GPU未授权、费用新增前确认，微调最后；索引原进程继续，整体active。

最新（2026-12-14）：嵌套模型调用与用量记录工程通过。S0/S1、原版S2、v2的规划/回答/评判/反思/
HyDE/改写/Text2Cypher重试接逐次开始/终态持久化；实际回答节点即使invoke_state也传流式回调，
故已覆盖stream及失败后的invoke回退。用量未知不记0，写失败阻止后续调用；结束核对磁盘与逐题调用。
`scripts/summarize_model_usage.py --run-dir ...` 可只读重建中断记录，不能恢复未记录的供应商账单。

合同`docs/thesis_planning/2026-12-14-model-usage-ledger-contract.md`，报告
`outputs/audit/20261214-r5-nested-model-usage/REPORT.md`。新增33项/相关184项、全仓2831 passed/
6 skipped（107.16秒）、Make lint、135保护文件通过。接受的S2原生替身探测为
`native_fixture_result_finalstream.json`，v2为`workflow_fixture_verification_accepted.json`；
分别4次/20和6次/30合成token，70原版模块来源通过，0真实模型API。
不要使用早期未接受探测，SUPERSESSION已明确指向。

人工/GPU仍未授权，微调最后、费用新增前确认；真实完整资源/QA、模型输出协议和实际费用验收
仍未完成。统一CPU索引继续原进程，后续继续有明确验收要求的工程缺口，整体active。

最新（2026-12-14）：S0/S1受控执行工程通过。`scripts/run_simple_baselines.py` 默认只检查本地输入；
`s0_plan` 保留qwen-plus，`s0_common` 和 `s1` 使用绑定共同协议的primary。两种S0比较范围分开，
正式模型/输出协议未冻结，在线模型未验。共同评分、来源绑定审核声明/执行门、逐题原子记录、
失败项保留、漂移与结束内容SHA复核已接。fixture与native身份分开，未知费用/隐藏重试不写0。

合同`docs/thesis_planning/2026-12-14-s0-s1-controlled-baseline-contract.md`，报告
`outputs/audit/20261214-r5-simple-baselines/REPORT.md`；候选协议与三组默认检查在同目录。
真实2136篇/256944片段的3条BM25配明确合成生成联调通过、6461文件最终SHA复核，网络/真实模型构造0。
新增29项/相关58项、全仓2798 passed/6 skipped（122.41秒），Make lint和135保护文件通过。
不是正式QA，人工/GPU未授权，费用新增前确认，微调最后。下一步继续其余明确工程缺口和原索引任务，
不以重复准备材料代替人审；整体active。

最新（2026-12-14）：完整实体链接消融工程已备。no_entity_linking须用每来源测量独立材料的图，并关闭别名/公式归一化/向量；no_vector_entity_fallback仍仅关向量。最终独立graph_unlinked_final为79737节点/112745边、34942材料/测量；原ID/JSON/六条件/专属引文、source_rows字节/输入SHA不变。早期8179材料方案保留在审计目录但SUPERSESSION标未采用。

入口`docs/thesis_planning/2026-12-14-full-entity-linking-ablation-contract.md`；报告`outputs/audit/20261214-r5-entity-ablation/REPORT.md`；真实协议`protocol_unlinked.json`在同审计目录。误用旧归并图会在模型前被拒，正确图通过后仍因全量索引未完成停止；16条原图默认查询完整重放相同。最终全仓2769 passed、6 skipped（105.74秒），Make lint/510保护文件通过。人工/科学QA/消融统计及Neo4j待做，不能把本地构图算真实库。

本轮环境检查：Docker default/desktop-linux均无镜像；磁盘只有旧容器配置元数据备份，未找到可启动Neo4j资源。没有下载安装或连库。统一CPU编码及收尾原进程继续；人工/GPU未授权、费用新增前确认、微调最后。下一步继续可离线缺口，索引完成后再验证真实资源。

上一阶段（2026-12-14）：S2冻结原版九节点的受控执行工程已接共享dense、CPU重排、父进程模型传输和共同评分器。子进程无密钥/禁网络，原Planner/BM25/RRF/GraphRAG/Verify保留；引用只认实际展示来源，逐题记录/结束后验，替身名称单独隔离。24新增/当时全仓2760 passed、6 skipped（108.51秒），Make lint、512保护文件不变。真实默认CLI仍因全量索引缺失退出2，无worker/模型/网络尝试或评分。

新合同`docs/thesis_planning/2026-12-14-s2-controlled-runtime-contract.md`，报告`outputs/audit/20261214-r5-s2-runtime/REPORT.md`；真实协议同审计目录`protocol.json`。完整旧输入+真实冻结代码的替身联调4条模型消息/70源模块，非QA效果，结束后真实资源检查仍拒绝缺索引。正式S2源码/数据/执行工程已备，真实dense/Hybrid/模型/题库与效果待验；当前依赖记录不等于历史环境恢复，隐藏重试/金额未知。下一步继续可离线缺口和本地数据库准备；CPU编码原进程继续，人工/GPU未授权，费用新增前确认，微调最后。

此前输入阶段（2026-12-14）：S2共同输入适配及原版BM25/GraphRAG本地检查通过。文本2136篇/256944片段逐字节相同；34942来源行/1872篇测量论文旧格式保留原始样品/数值/单位/条件/引文。冻结源18模块、原版完整BM25/旧图/Louvain/GraphRAG实际运行，0网络/模型/警告。19新增/当时全仓2736 passed、6 skipped；Make lint及独立34942原行/733782字段/24个全库BM25名次通过，505保护文件不变。

入口`docs/thesis_planning/2026-12-14-s2-input-compatibility-contract.md`；报告`outputs/audit/20261214-r5-s2-inputs/REPORT.md`。数据`inputs_v1/`及`native_probe_v1/probe.json`在同审计目录，冻结源码不要修改。750能量/1489扩散与结构化条件的原生限制、24组旧键聚合25行已记录，不能当科学去重。后续原版问答/Verify与共享评分器接线见顶部新合同；真实dense/Hybrid资源仍未验。统一索引原进程继续，人工/GPU未授权，新增费用前确认，微调最后。

上一阶段（同日）：原生S3/S4受控执行工程已接固定配方/共享评分器，新增35测试，当时全仓2717 passed/6 skipped，Make lint通过。默认真实检查因全量索引manifest缺失停止，0网络/模型/数据库构造，无正式QA；降级与引用显式记录，逐题落盘失败停止后续调用。统一256944片段CPU编码及有限依赖收尾仍运行，未全量验收。S2公开v0.5的335文件/完整Git树已冻结49c7089，原49测试两次通过；旧私有配置未恢复。S0模型口径/完整消融/人审实验及嵌套费用统计仍缺；人审/GPU未授权，新增费用前确认，微调最后。

最新工程合同：`docs/thesis_planning/2026-12-14-r5-controlled-runtime-contract.md`；报告`outputs/audit/20261214-r5-controlled-runtime/REPORT.md`。真实协议绑定不可变编码合同，不伪造未来索引SHA；受控CLI默认只检查资源，执行旗标不构成费用授权。完整51110节点/106666关系的原生导入捕获行通过一致性验证和4项变更拒绝，480保护文件不变；没有真实Neo4j连接/导入。合成答案不得作论文分数；审核声明只验证字段和来源绑定，不独立认证身份。

上一项：`docs/thesis_planning/2026-12-14-s2-historical-source-contract.md`；报告`outputs/audit/20261214-r5-s2-source/REPORT.md`。S2冻结目录`outputs/baselines/s2-public-v0.5-49c7089/`，不要修改其源码或把探测配方当正式实验设置。独立2282项/480保护文件通过，外层设置污染重放结果完全一致，0网络/模型构造尝试。原49测试与当时2682项当前代码测试分开记数；未评价QA或恢复历史依赖环境。

当前任务入口：`docs/thesis_planning/2026-12-14-bound-index-progress.md`，报告`outputs/audit/20261214-r4-bound-hybrid-index/REPORT.md`。续跑编码PID初始99768，依赖任务PID初始2089；必须重新核对完整命令与工具句柄，不按旧PID或文件存在推断活跃。编码目录`outputs/indices/20261214-registry-bge-m3-v1/encoding/`，依赖状态在相邻pipeline目录。编码期间不要修改bound_hybrid_index.py或绕过其冻结合同，也不要重复启动编码。首片SHA复用、6410来源和143保护文件通过；独立3072行前缀22040项通过，不代表全库通过。

更早的配置准备报告：`outputs/audit/20261214-r5-workflow-protocol/REPORT.md`；协议与准备矩阵保留为当时版本。真实CLI在禁止网络/模型/数据库导入下重放结果一致，独立6728项通过，141保护文件与6410语料输入不变。`prepared_runtime_unverified`不是可正式跑分状态；当时仅准备配置，原生受控入口已在顶部的新合同补齐。后续配置新增可选索引字段，历史准备矩阵的实现SHA不代表最新代码；不得拿旧文件代替当前严格重验。

## 当前真实阶段

2253篇冻结语料全部解析，性能库只取1934篇原始研究；综述/计算论文保留在RAG。2026-12-13 04:12（北京时间）全量夜间流水线已终态：R2 1934/1934篇；离线v2.0图谱、9张分析图、4组R3b模型、LoRA数据及87项资产均已生成。机器结构审计通过，但`quality_certified=false`；材料组成覆盖率48.17%低于85%门槛，预测区间覆盖也低于名义80%。完整数据见 `outputs/overnight/20261212-185906/`。

完整核查与每批证据：`docs/thesis_planning/2026-12-12-code-and-plan-audit.md`。
主计划：`docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md`。

## 最近完成的来源复核材料（2026-12-14）

- R1：`outputs/audit/20261214-r1-screening-review-pack/pack/index.html`。保留历史51篇，另抽当前注册表52篇；两组不能合并。49条历史编号与当前同号异文、2条编号缺失已查清，18条另有旧编号+SHA佐证。206页、2645项独立检查、904个本地链接和JSDOM核查通过；人工标签全空，筛选准确率未计算。
- R3：`outputs/audit/20261214-r3-triple-review-pack/pack/index.html`。旧图200条原抽样，191篇593页；199条一个预测候选、1条两个候选（P058源行4972/4973），24条仅片段建议。9205项独立检查、2789个本地链接及JSDOM核查通过；人工判断全空，精度/CI尚未计算。

两个目录均有`REPORT.md`、`validation.json`和来源/交付SHA清单。4883个保护文件最终SHA相同；无外部模型调用、GPU训练或生产数据修改。R1筛选人工审核、P2182完整原文和R3科学质量门仍未完成，后续继续图像来源隔离接入等离线工作。

## 已完成的主要补强

2026-12-14新增R2b索引工程：`outputs/audit/20261214-r2b-figure-index/index_dense_v6_final/`，报告同级`REPORT.md`。默认`FIGURE_INDEX_DIR=None`；独立图像检索/引用通路可显式配置，但旧文本索引和生产图谱未切换。99份完整文档/99个Evidence侧表节点/51篇Publication，0 Measurement；6条长描述分为105个窗口，完整覆盖且每窗≤512 token。候选100/预测99/F017缺失、人审空白和模型预测类型分别保存；F061/F062只有换行差异，两份原文保留。图中读数不会进入自动实验记录。全仓2456/6、前端9项及类型检查通过，3721项来源核验、105窗口独立重编码最大差5.13e-08，159保护文件不变。0网络/API/GPU，不报告人审准确率、Recall@5或CLIP替代；Neo4j导入和正式质量门仍待完成。

1. R0已有人工签字修订合入draft/merged：28条记录/50个测量字段，572条增强校验通过，来源/快照在outputs/audit/20261212-183750_r0_signoff。金标仍未冻结。
2. R2失败批次/非法JSON/截断归属、源文数值grounding、小量级去重修复；postprocess_version=r2_integrity_v1。extract_v2冻结，缓存可离线重放；双数组及finish_reason契约、圈数校验已补。
3. R2长响应超时120→300秒，8192输出上限→16384；同输入/冻结prompt已实证修复P0151、P0179，成功批次继续缓存。旧test结果原样保留。
4. R3全量v2.0：50745节点、112203关系、34569测量；源链无断项。唯一Material节点组成覆盖2541/5275=48.17%，逐篇解析调用覆盖5445/8179=66.57%，均低于85%。2734未解析实体中2472条在选源记录无公式、262条公式解析失败；未发现现有alias命中或可自动修复映射，清单见`outputs/audit/20261213-kg-composition-audit/`。向量实体合并与Neo4j真实库未验，200条人工三元组表仍待判定。Neo4j官方镜像本轮第三次拉取超时；已有`neo4j_data`卷未挂载/改动。
5. R3b全量：比容量grounded 15226行/1712篇，梯度提升MAE 22.01 mAh/g、R² .486；保持率7543行/1637篇，MAE 12.80个百分点、R² .265。名义80%预测区间覆盖76.14%/77.77%。`task.unit`现从实际入模记录计算；四组全量旧卡片的单位纠正副本在`outputs/audit/20261213-r3b-model-card-units/`，原模型/快照未改。2026-12-13同一1934篇Markdown旧正则扫描得到6733条候选、2166条解析器可读公式；块内公式与最大测量未建立材料级绑定，所有候选标记不可训练，不报告正则vsLLM模型分数。审计见`outputs/audit/20261213-r3b-regex-corpus-candidates/`。
6. R4图工具条件回退、v2离线消费者、图证据→引用/回答/验证/API/前端链已补；GRAPH_V2_DIR默认关闭。一次答案重写默认关闭，仅高置信Judge明确指出可纠正错误/同源冲突且证据锚定、策略允许时触发；评判不可用/低置信/弱证据/旧式verifier跳过。相关207项回归通过，端到端真实模型效果未验。
7. R4b时序截止泄漏与未知年份处理已修；条件匹配helper要求明确family/property/unit/标量条件。离线严格同条件扫描在三个计划案例中分别发现165/829、85/485、13/71个候选/基线共签名，但图谱将掺杂边合并在跨论文共享Material上：8163/22144条候选测量（36.9%）无法确认掺杂边归属论文，材料选源缺chunk/grounding。因此`recommend()`已fail-closed，在任何图读取前返回`modification_provenance_unavailable`；helper进一步要求候选有同论文/样品grounded改性证据、基线有明确未掺杂对照证据。相关31项推荐测试通过，尚未接工作流/预测打分，R4b质量结果仍未测。R5显式集合F1/ties-aware Kendall τ-b及候选CSV到冻结JSONL通道已补，79项专项测试通过。131条候选只读结构审计无机器结构错误/精确重复，但`verified`全空，三条全语料排名题缺显式排名合同，且无C类题；自由文本条件语义、C类rubric、人工答案与出处核验、LLM校准和正式benchmark仍缺；显式结构化数值合同见新增第10项。机械审计报告不等于科学审核或题库批准。
   R4b来源工程已完成：只读缓存7555/7555批命中，0 API；17602条逐批材料候选（9935唯一引文定位）与7780条旧未验证观察，明确对照0。新图`data/kg/v2.1-r4b-provenance-20261213-v2/`共79997节点/325488边，25382 MaterialObservation、34942 Measurement，无共享DOPED_WITH；严格样品/公式/来源审计0异常，13627个公式父节点冲突候选配对被拒绝。claim/support全未验证，recommend仍关闭；源测量未替换，37,637条回放记录除run ID外与旧选源完全一致。详见`outputs/audit/20261213-r4b-observation-provenance-v2/REPORT.md`及来源合同`docs/thesis_planning/2026-12-13-r4b-material-observation-contract.md`。首版原型`...r4b-observation-replay-145855/`及`data/kg/v2.1-r4b-provenance/`已被复核否决/替代，不能当结果。
8. R2b全语料图像只读清点后，千问`qwen3.8-flash`/`figure_v1`对100图候选样本生成99条描述，唯一缺F017；独立结构核查27项0错，候选内容正确率未审核。图类型人工标签/annotator仍0填写，未算分类准确率或检索指标，未替换CLIP/接dense/BM25正式索引。失败请求费用usage不完整：成功token估算¥0.1431591；按所有已记录/推定20次失败、每次20k输入+512输出估算总额¥0.4908071，但该假设非服务端硬上限，也非供应商账单。v2预检漏掉两批各5次失败，F017重试再失败5次后已停止；不得继续按原¥0.50软上限重试。有效99条目录、失败证据、费用/独立审计见`outputs/audit/20261213-r2b-qwen-pilot-v1/`与`outputs/figures/20261213-r2b-qwen-figure-v1-sample100-completion/`。100图人工标签、10题qrels与CLIP比较仍待做。
9. R7旧6565训练样本/344验证样本仅为历史候选；本轮新来源候选见第11项，尚未GPU训练。R6已在当前macOS项目环境完整执行`make reproduce`，使用隔离图谱版本并导出87项`final=false`快照；独立技术审计22项通过。全仓1243测试通过、5跳过，Make lint通过。离线缓存不足以克隆干净Conda环境（缺mpi/libgfortran包）；全新环境/远端CI仍待验，未使用网络或模型API补依赖。


10. R5显式 `numeric_record` 离线工程完成：完整样品/属性/值/单位/条件共同判定，reference先验、严格JSON、SI尺度大小写和相对机器误差条件匹配；legacy numeric仍不核对条件。CSV→冻结→runner→汇总通路与防泄漏/分母/合同SHA已验证，人工verified门不变。独立60条A类预览（dev8/test52）全部未审核，不替换原131题。全仓1527 passed、5 skipped；31个合成fixture预期全部匹配、make lint及专项Ruff通过；55个受保护输入SHA未变。本轮0模型API、0 GPU、未自动审核/冻结或跑正式S0–S4。证据`outputs/audit/20261213-r5-numeric-record-v1/REPORT.md`；合同`docs/thesis_planning/2026-12-13-r5-numeric-record-contract.md`。

11. R7来源候选工程完成：新candidate_data_v2为2268 train/102 val（1318/69篇），材料5051、grounded测量10851、原生空57；1904篇7433批全部缓存命中，排除30篇金标/PDF别名。严格teacher/target、原manifest/prompt/逐例配置、独立同批去重及来源重建审计96432项0错误，专项139项/全仓1658项通过、5跳过，lint通过。66个保护文件/cache SHA未变。candidate_only/support not_assessed/quality false/training unauthorized，未训练或认证语义。权威证据outputs/audit/20261213-r7-teacher-data-readiness/REPORT.md及source_audit_final_v2/audit.json；SUPERSESSION.json排除早期报告。合同docs/thesis_planning/2026-12-13-r7-source-candidate-contract.md。

12. R3b来源隔离与校准准备工程完成：纯数学group-max/精确有限秩与默认protocol-only CLI，排除30篇gold及PDF别名、固定seed、fit-only schema和原子目录保护。真实容量/保持率协议14992行/1687组、7444行/1615组，未重新拟合/校准真实模型。来源独立重建22825项0问题，独立80项/ML+CLI92项通过，全仓1738 passed/5 skipped，lint通过；137个保护文件及cache SHA未变。新协议retrospective候选、非盲test/非认证；旧覆盖76.14%/77.77%未改。报告outputs/audit/20261213-r3b-calibration-protocol-v1/REPORT.md；权威目录*_protocol_v2，早期目录已标历史；合同docs/thesis_planning/2026-12-13-r3b-calibration-protocol.md。旧正则报告分母勘误另存...r3b-regex-comparison-feasibility/ERRATA.md/json。

13. R3b固定CPU校准候选已跑完：只fit训练/填补/权重，仅calibration定offset，冻结后test；容量/保持率p50 MAE20.9384/12.4661、R²0.50350/0.22114。test逐行覆盖95.77%/93.82%，整组77.45%/81.11%，均宽116.60 mAh/g/55.22个百分点；容量整组仍低于80%，不能片面称达标。独立重算42018项0问题；44项新增/全仓1782项通过、5跳过；149个保护文件及cache未变。报告outputs/audit/20261213-r3b-cpu-calibration-v1/REPORT.md；候选模型未接生产/推荐，0GPU/API，非盲test、未质量认证。固定test已评估，禁止按结果调参后重用为最终证据；旧模型/OOF未覆盖。

14. R6→R7精确来源回放入口及总审计补强完成：显式快照恢复逐篇预算/教师配置，选源集合与原manifest逐项相同，候选来源审计先于CPU模型，每个模型前后检查选源和来源SHA；缺失/篡改/授权夸大均不能报完成。总审计现场重放来源，旧报告必须匹配当前范围；资产白名单已修复路径穿越和符号链接。真实重建2268 train/102 val，5份候选/来源文件逐字节一致，P0543预算2000保留；96432来源检查和16个最终门全部通过。225项专项/全仓1908 passed、5 skipped，Make lint通过，174保护文件/cache/数字账本未变。独立复核165项及7项变更攻击通过。未重跑整条graph/四组模型/资产流水线，干净环境/远端CI仍待验；候选未认证、训练未授权，0 API/GPU。证据outputs/audit/20261213-r6-r7-replay-gate/REPORT.md，合同2026-12-13-r6-r7-replay-gate.md。

15. R4查询侧向量实体回退接线及离线验收完成：新增默认关闭开关和显式本地绝对模型目录，惰性CPU工厂限定local_files_only/trust_remote_code=false；描述式查询才回退，别名/化学式/材料/家族/文献约束优先，未知/畸形公式及混合未知出处不能替换。向量只选唯一已有Material ID，原测量、条件、引文及paper/evidence ID不变；无效向量/并列/同名歧义安全拒绝。图/别名和模型文件元数据变化均使有界缓存失效。194项相关回归通过、2跳过，全仓2007 passed、5 skipped，Make lint及专项Ruff通过；独立47项反例与模型文件更新缓存试验通过，最终复核137项通过。180保护文件含两版图谱/教师cache/数字账本SHA未变。全程假向量/假加载器，0真实编码/模型下载/API/GPU；功能未开启，真实检索质量、正式QA和R3实体合并仍未验。证据outputs/audit/20261213-r4-vector-fallback/REPORT.md，合同2026-12-13-r4-vector-fallback-contract.md。

## 尚未解决的人工与实验门

- 金标准5篇113条值+材料匹配F1=1，但仅62条全部条件一致；51条记录/70个条件字段待人工裁决。此非原始盲IAA，不能打gold-v1.0。
- 筛选抽查51条human_label、图类型100张human_type、三元组200条correct、benchmark逐题verified/C类rubric必须人工完成。
- 131条benchmark候选仍未冻结（dev28/test103，C类未齐），S0–S4正式实验未跑；旧test抽取B .7992/C .7904/D .7569使用签字修订前gold，须披露。
- R3组成覆盖率修复仍待审计后决定；200条三元组判断、Neo4j真实验收、R3b正则vsLLM同holdout对照、R4端到端效果、R4b留出/案例、视觉对比、GPU LoRA、干净环境CI与完整复现仍待完成。

## 运行与停止

当前后台任务已完成，没有继续运行的抽取守护或finalizer。当前run状态、最终机器审计及资产清单分别在 `outputs/overnight/20261212-185906/status.json`、`audit_final/audit.json` 和 `assets/manifest.json`。R2完成门本轮加固为逐条解析JSONL对象并验证paper_id在manifest范围内；未重跑抽取或改旧test。

使用Python：`/opt/anaconda3/envs/sib-rag-py311/bin/python`。只读进度：

```bash
/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/run_full_extraction.py --status-json
pgrep -fl 'run_research_night|supervise_extraction|run_full_extraction|extract_llm|finalize_research_night'
```

如后续需续跑抽取，先核对当前状态和已存在的STOP标志；本轮manifest累计成本估算为¥139.0994，不等同供应商账单。

## 约束与验证

`.env`不打印/提交；2253语料不增删，不上传MinerU。prompt冻结extract_v2；extract_v3只是未调用的对照合同草案，未切配置。旧test不覆写，不依据test调prompt。人工项不自动代签，不生成论文正文，不声称GPU/Neo4j/VLM实验完成。

最近验证记录：R2 driver/night/finalizer 90项回归通过，且 `scripts/run_full_extraction.py --status-json` 确认1934/1934完成、0剩余、0隔离，费用估算¥139.0994；R5集合/排序合同79项回归及Ruff通过；R5候选机械审计131行结构检查通过、所有verified仍空；R3b全语料正则候选脚本离线重跑、6,733行输出标记及报告SHA核验通过；R4b fail-closed/helper合同、条件与截止回归31 passed。最新全量测试为2007 passed、5 skipped（R4可选向量实体回退离线工程完成后），`make lint`通过；R6隔离版本完整复现输出在`outputs/overnight/20261213-130205/`，独立技术审计22项检查通过，报告`outputs/audit/20261213-r6-reproduce-130205/audit.json`。新增审计位于`outputs/audit/20261213-r3b-regex-corpus-candidates/`、`outputs/audit/20261213-r4b-condition-feasibility/`、`outputs/audit/20261213-r4b-provenance-design/`及`outputs/audit/20261213-r5-candidate-integrity/`。R5数值合同与候选预览报告见`outputs/audit/20261213-r5-numeric-record-v1/`；原候选仍131条未审核。R4b新来源图严格结构审计通过、cache SHA未变，报告`outputs/audit/20261213-r4b-observation-provenance-v2/`。全新环境/远端CI仍待验。其他历史检查见 `outputs/audit/20261213-night-continuation/verification.json`。这些检查不等于干净环境CI。夜间审计只证明文件结构、来源链与分组等技术条件，不证明科学正确率。

<!-- research-night-status:start -->
## 夜间任务实时状态

更新时间：2026-12-13T18:34:19+08:00（北京时间）。
任务状态：`completed_offline_jobs`。
运行记录：`outputs/overnight/20261213-182815-249867-r6-ledger-isolated/status.json`。

| 阶段 | 状态 | 结果日志 |
|---|---|---|
| graph | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/01_graph.log` |
| triple_sample | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/02_triple_sample.log` |
| graph_analysis | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/03_graph_analysis.log` |
| lora_data | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/04_lora_data.log` |
| lora_source_audit | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/05_lora_source_audit.log` |
| ml_specific_capacity_grounded | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/06_ml_specific_capacity_grounded.log` |
| ml_specific_capacity_include_ungrounded | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/07_ml_specific_capacity_include_ungrounded.log` |
| ml_capacity_retention_grounded | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/08_ml_capacity_retention_grounded.log` |
| ml_capacity_retention_include_ungrounded | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/09_ml_capacity_retention_include_ungrounded.log` |
| thesis_assets | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/10_thesis_assets.log` |

当前后处理版本`r2_integrity_v1`：1934/1934篇完整成功，剩余0篇；隔离失败0篇。

人工待办保持开放：金标准51条条件差异、筛选抽检、200条三元组、benchmark题目审核与C类rubric。
三元组抽检仅生成待人工标注表，不自动判定或评分。
未调用QA test或视觉模型，未使用GPU训练LoRA；仅准备CPU蒸馏数据。旧test抽取结果未覆写，prompt未调整。

论文资产收尾：
- 状态：`completed`；原任务状态：`completed_offline_jobs`。
- 产物目录：`outputs/overnight/20261213-182815-249867-r6-ledger-isolated/assets`；manifest：`outputs/overnight/20261213-182815-249867-r6-ledger-isolated/assets/manifest.json`。
- 导出实际退出码：`returncode=0`；资产为现有研究结果快照，不代表人工验收或论文结果最终冻结。
<!-- research-night-status:end -->


2026-12-12 20:00运行快照：350/1934篇完整成功，剩余1584篇，隔离4篇；已落manifest费用12.9221元（不含所有诊断/在途费用）。主守护、caffeinate、finalizer继续后台运行，最新状态以CLI为准。验证记录：outputs/audit/20261212-code-integrity/verification_summary.json。


2026-12-13续跑：用户授权继续按计划，原夜间任务保持运行；P0543相同模型/提示词做2000字分批有界修复。条件覆盖模块取消1C=170mA/g假设，C与mA/g分别分箱，7项回归/Ruff通过；新预览报告outputs/audit/20261213-condition-coverage。详细续跑审计见docs/thesis_planning/2026-12-13-night-continuation.md。


2026-12-13 03:00续跑核查：R2 1672/1934篇，剩262篇，无隔离失败；费用累计估算120.4109元。P0543已用小批成功补齐。R4一次答案重写及R5集合/排序评分已补；条件覆盖按C与mA/g分开。803项相关回归（15.21秒）、make lint/代码空白检查通过。自动验收程序等待原流水线终态并追加报告，完整细节见docs/thesis_planning/2026-12-13-night-continuation.md；验证记录outputs/audit/20261213-night-continuation/verification.json。


2026-12-13T04:12:45+08:00夜间自动验收：

当前版本已选1934/1934篇；grounded记录34942条，带任一条件32188条。
图谱50745节点/112203关系；组成覆盖率48.17%。

本报告核查文件、来源链、训练分组与已记录指标，不替代金标裁决、三元组人工正确率、benchmark人工审核或正式系统实验。完整指标、未通过项与SHA见audit.json。

详细报告：outputs/overnight/20261212-185906/audit_final/audit.json。


2026-12-13 R4b来源链大任务已完成并更新主计划/进展。当前所有主张未验证、对照0，因此不得重开推荐。下一轮继续只做离线工程/准备，不代签人工标签、不启动模型调用/GPU。最终全仓1346 passed、5 skipped，Make lint通过；运行记录和实现SHA在最新审计目录。一次误用uv曾尝试下载依赖后超时停止；后续使用已有Conda Python，不再联网补包。


## 2026-12-13 R6本轮完整复现审计与授权更新

18:09启动的隔离复现`outputs/overnight/20261213-180952-727682-r6-reviewed-offline/`已真实运行完成，Make、finalizer、现场来源总审计退出均为0；1934篇选源、2268/102候选、96432来源检查及四组CPU模型、两份91项资产导出均有证据。但独立6781项审计发现1项合同失败：`analyze_kg.py`隐式向论文数字账本追加659行。因此本轮不能宣称保护约束全部通过或正式收口。原2076行字节未被更改；本次额外内容已完整隔离保存，并以启动前SHA确认的原始字节前缀恢复账本。旧失败报告及原资产完整保留，不改写为成功。恢复证据`outputs/audit/20261213-r6-ledger-isolation-v3/ledger_recovery.json`；原独立结果`outputs/audit/20261213-r6-current-reproduce-v2/independent_result.json`。下一步修复默认写账本行为，再在新目录验收。

用户随后原则授权其他实验，并明确本轮“只用已有本地资源，新增费用前确认”。外部模型实验/GPU训练可继续准备与核查，任何新增付费、云GPU租用仍需先确认；不把模型预审或候选标成真人已签字。历史运行的0 API/0 GPU与未训练标志仍按当时实际范围保留。本次授权记录见`outputs/audit/20261213-r6-ledger-isolation-v3/authorization_update.json`。


## 2026-12-13 千问调用与微调顺序补充

用户进一步明确允许调用千问平台模型，并要求微调等其他任务完成后再做。后续可按项目现有预算限制安排必要的千问实验，超出既有预算/新增未确认费用前须先确认；不因原则授权启动GPU微调或租用云GPU。微调数据/环境预检可以准备，实际训练排在其余任务之后；人工签字不可由模型预审冒充。此次指令覆盖前一条仅本地资源中对千问实验的限制，历史各运行的0 API/未训练事实保留。授权证据：`outputs/audit/20261213-r6-ledger-isolation-v3/authorization_qwen_training_deferred.json`。


## 2026-12-13 R6整条本机离线复现大任务收口（v3）

已完成当前补强代码的真实整条本机复现。新运行 outputs/overnight/20261213-182815-249867-r6-ledger-isolated/ 使用独立图版本；graph→待人工表→分析→R7候选/来源审计→四组CPU模型→资产均完成，Make、finalizer、总审计和独立脚本退出均0。1934篇选源、2268/102候选；现场来源96432项0错，独立脚本6781项0错，最终独立终态复核25项0错。两份各91项资产均final=false，复制SHA及排除清单通过。180保护文件、论文数字账本和教师cache启动前/结束后SHA全部一致。

本轮v2因分析脚本误向数字账本追加659行而未通过合同。已完整保全误写文件与追加内容，并按原SHA恢复2076条原记录；旧失败、旧资产不改写或追认通过。修复后的分析默认不写账本，只有显式--update-ledger才追加。四种真实CLI临时项目组合及runner开关门通过；补丁后全仓2011 passed/5 skipped（R2b新增代码之前）、Make lint通过。

本大任务仅关闭当前本机、冻结选源/缓存的完整复现。干净环境/远端CI、Neo4j、人工正确率、组成85%及正式QA等科学验收仍未完成，不等同整体R6/全计划完成。0 API/0 GPU，候选未认证、未训练。旧13:02与v2四组validation.scores仅7处随机森林浮点差异，最大5.56e-16，无非数值差异；行数/论文数/区间摘要一致，不据此宣称模型提升。

报告与验证：outputs/audit/20261213-r6-ledger-isolation-v3/REPORT.md、validation.json、review.json、sha256.json；合同docs/thesis_planning/2026-12-13-r6-current-reproduce-contract.md。后续推进R2b评测与真实实验准备，用户已允许千问平台调用，微调明确放在其他任务完成之后。


## 2026-12-13 R2b冻结离线评测入口工程收口

R2b离线评测大任务完成：可重复的冻结合同/CLI支持100图和10题计划规模、同候选语料/完整人工qrels及输入SHA绑定，完整gold分类分母和缺排名为0的Recall@5计分；缺审核/不完整qrels、范围外ID、错配SHA等失败关闭，新报告独占原子发布。修复旧图类型helper的交集分母问题；评测包可在python -S执行，不加载模型/工作流。实现报告与schema见outputs/audit/20261213-r2b-eval-entry-v1/REPORT.md、docs/thesis_planning/2026-12-13-r2b-offline-eval-contract.md。

全仓2111 passed/5 skipped、Make lint通过，R2b定向107项通过，独立合同/对抗审计36/36通过，并验证python -S实际fixture CLI零网络。合成fixture仅3图/2题（accuracy 1/3、CLIP 1/4、VLM 1/2），不代表真实结果。100张真实类型表的human_type与annotator仍各0项，SHA不变；需人工填满分类标签、完成冻结候选库/10题完整qrels，再调用千问视觉模型和固定CLIP比较。千问调用已获用户授权，预算沿用项目当前限制；微调最后执行。

2026-12-13续：千问在100图候选集产出99条，F017失败；独立27项结构审计0错但未评准确率。成功token估算¥0.1431591，连同20次已记录/推定失败请求、按每次20k输入+512输出的假设准备金后估算¥0.4908071；此非硬上限/账单，v2预检漏算失败，进一步Qwen付费重试已停止。审计、费用勘误与部分文件SHA见`outputs/audit/20261213-r2b-qwen-pilot-v1/`。

R3b新增固定fit-only五折来源分组候选比较，容量9075/1013组、保持率4574/969组；kNN分别MAE29.5631及14.7232，RF/HistGB更低，均值基线更高，Ridge有明显负R²。不调参，不用校准/test，也不作为新盲测；kNN无样本权重、其他模型有，须披露目标差异。指定Python3.11/sklearn1.8下18专项测试及Ruff通过。独立审计：容量61/61通过；保持率精确JSON字段审计262/262通过，另保留v1的18个子串误报记录并附误报说明。证据`outputs/audit/20261213-r3b-knn-fit-cv-v1/`；合同`docs/thesis_planning/2026-12-13-r3b-knn-fit-cv.md`。

R4又完成真实本地CPU encoder冒烟：既有bge-small快照经生产工厂离线加载，384维编码有限且重复一致；三条查询在固定0.80阈值均0结果。仅验证本地加载/执行链，不能说检索有效，开关默认关闭。72项相关测试通过；0网络/API/GPU。报告`outputs/audit/20261213-r4-real-encoder-smoke/REPORT.md`。

R2b真实sidecar消费者验证完成：99/99文档加载，3条词项查询各返回5条带figure来源的候选；151个数值观察保持numeric_use_allowed/measurement_eligible/numeric_training_allowed=false。99张图片SHA由审计脚本额外逐一核对（消费者本身不重算），0网络/模型加载，4项回归通过。报告`outputs/audit/20261213-r2b-real-description-consumer-smoke/REPORT.md`。

本轮最终项目环境验证：2129 passed、5 skipped；`make PY=/opt/anaconda3/envs/sib-rag-py311/bin/python lint`通过，新kNN CLI纳入lint。默认Python3.13/Ruff0.12与项目Python3.11/Ruff0.15.11规则有差异；不要把默认环境的6条UP038报错记成项目最终验收失败。

R6前端本机发布验证已补：Node25下typecheck、12文件54项测试、Next生产构建、11项真实编译服务器/本机fixture代理检查通过。CI新增frontend job（Node22，锁文件安装→build→typecheck→tests），原backend保留；没有执行远端。独立空目录离线npm ci因缺zwitch-2.0.4.tgz缓存失败，保留失败证据且未联网补包；不能说干净环境或Node22已经通过。Next自动改写next-env.d.ts已恢复，180项保护文件未变。报告`outputs/audit/20261213-r6-frontend-validation/REPORT.md`。


## 2026-12-13 R4查询证据保真完成与下一步

五个Cypher模板优先取SUPPORTED_BY.quote，只有唯一节点引文允许回退；Text2Cypher两个示例共享该投影。查询文档保留数值/单位、六项条件（包括0°C）、measurement/material/publication ID、DOI、grounding/版本信息及已有数值使用限制。公共引用合同保留同篇不同chunk/evidence，缺来源锚点不制造引用；已有普通引用仍按原位置语义保留。

源JSON→Python文档/引用审计覆盖两版图共69826条路径，零差异；不是Neo4j/Cypher执行。专项124 passed/2 skipped、全仓2150 passed/6 skipped（71.61秒），Make lint/新测试Ruff通过，180保护文件及教师cache SHA未变。新增真实Neo4j用例未执行；完整证据`outputs/audit/20261213-r4-query-provenance-v1/REPORT.md`，合同`docs/thesis_planning/2026-12-13-r4-query-provenance-contract.md`。

接续仍可做本地质量核查和验收准备，不把工程通路通过当成科学正确率通过。真实Neo4j/干净环境、人工金标条件裁决/图标签/qrels/三元组/benchmark、正式QA等门未关。用户允许其他工作和千问调用，但新增费用前确认；当前千问补图重试停止，须账单核对/新额度后才能继续，F017仍缺。微调留到其余任务完成后，未租GPU/未训练。


## 2026-12-13 R2b图片内容绑定工程完成

检索端每次返回图描述前核对本地图片SHA；缺失/哈希不符/读取时替换的图拒绝，按排序继续补位。sidecar缓存包含inode/ctime，同论文/图号/模型/提示版本的不同记录整体排除；完全重复去重。纯转换标not_checked，真正搜索核查后标sha256_verified；这不提升模型阅读置信度或数值权限。

真实99/99条校验通过，三条历史冒烟查询排名/ID不变，1处分数尾差约4.44e-16，独立副本损坏拒绝/恢复接受/冲突排除。48相关回归、全仓2168 passed/6 skipped（88.08秒）、Make lint/专项Ruff通过；281保护输入（含原180项、教师cache、sidecar和99图）SHA一致。0 API/0GPU，F017仍缺，图类型/qrels/CLIP/真实QA等门仍开着。报告`outputs/audit/20261213-r2b-image-integrity-v1/REPORT.md`，合同`docs/thesis_planning/2026-12-13-r2b-image-integrity-contract.md`。


## 2026-12-13 R2路由统计及下一轮优先问题

新脚本scripts/audit_routing_footprint.py逐篇重建1934来源/7555批次，原文/manifest/prompt SHA和所有cache key匹配。当前正文字符保留47.5257%，但实际system+user文本101409411字符，额外提示占65.22%。缓存输入28870911/输出11854317 token只累计唯一保留响应；没有全正文API对照，token和费用节省必须null，不改旧运行费/账单。报告outputs/audit/20261213-r2-routing-footprint-v1/REPORT.md，权威结果result_v2；17专项、全仓2185 passed/6 skipped，Make lint和22项独立重算通过，2167保护文件/cache未变，0网络/API/GPU。

**下一项必须先处理的质量问题**：7篇零批次中，P0234/P1537/P1549/P1815/P1824/P1920的MinerU正文前有Acknowledgements标题；当前router.strip_back_matter匹配第一个后记标题就截断，后续真实Abstract/Introduction/Results被丢掉。zero_route_review.json已有标题位置和mAh出现计数；P2182无同类标题需另查。先设计保留legacy模式的显式版本化路由候选，离线比较全1934篇和完整来源链；不能直接改默认router破坏已冻结cache key/复现，也不能在没有费用空间时重抽。不要把字符减少当质量保持的节省或把1934完成任务当正文覆盖通过。


## 2026-12-13 R2章节候选收口与后续边界

最终section_routing.py候选按章节剔除声明、保留后续正文，并保留排在后记/参考文献里的浮动图注、HTML表格和面板标签后的图注。router.py只抽出_route_body共享函数，route_paper默认legacy行为不变；全1934篇7555个冻结key匹配。最终7622批，7450有缓存，172无缓存/115篇均未提交；新增628块、删1条P0732参考文献，恢复六篇原先0批次的输入。没有产生新的测量记录或切换默认。

初版/次版分别误删33/4个有效图注，已否决并保留，必须只读candidate_audit_final.json；SUPERSESSION.json明确指向。20新增/92相关测试、全仓2205 passed/6 skipped（102.80秒）、Make lint及9403项独立复核通过。2167保护项仅router.py预期代码变动，其余2166及原180/cache不变。0网络/API/GPU。报告outputs/audit/20261213-r2-section-routing-v2/REPORT.md。

下一项：P2182摘要已有107/65 mA h g<sup>-1</sup>，但normalize_scientific_text不识别HTML上标，因此剩余零路由。诊断p2182_unit_diagnostic.json。应在候选版本中修单位规范化并接显式版本离线入口，不直接修改公共默认规范化破坏既有缓存/grounding。数据真正回填仍需另行有界重抽及来源审计；Qwen旧费用软上限重试继续停止，微调后置。


## 2026-12-13 R2 section_units_v3 离线收口

unit_markup.py完整单位指数保守转换，routing_policy.py显式选择三版本；preview_routing_policy.py是无API执行路径的离线入口，default/公共规范化/旧路由均未切换。v3共7645候选批、6417缓存匹配、1228缺缓存/592篇，515篇1488处完整单位改写。原7篇都有输入，优先缺缓存25批；所有请求未提交，数据未补齐，不能将v2的172与v3的1228相加。

30新增/67相关、全仓2235 passed/6 skipped（110.86秒）、Make lint通过；9579来源/请求重建通过，2169保护文件/教师cache不变，0网络/模型加载/API/GPU。结果outputs/audit/20261213-r2-unit-routing-v3/preview/，独立核查independent_audit.json，优先范围repair_scope.json；合同docs/thesis_planning/2026-12-13-r2-unit-routing-v3.md。

下一步先核查7篇优先文献的源PDF/解析完整性，尤其P2182的full.md仅5198字符且末尾半句，不能假定“有输入”就等于全文完整。随后才安排来源/版本锁定的补抽，不自动花费；千问旧软费用上限下重试停止，微调后置。


## 2026-12-13 R1源完整性优先核查结论

P2182本地源PDF不是完整文章：严格可读、SHA匹配，但仅ResearchGate封面和文章第一页（页眉1–11，正文末尾半句）；MinerU已覆盖两页，因此不能靠重新解析这个文件补齐全文。逐页渲染证据在outputs/audit/20261213-r1-priority-pdf-coverage/。注册表同DOI/题名/首段、项目PDF文件名未找到完整替代；未联网、未删除或改写原件/注册表。

其余6篇共186页（加P2182共188）页数匹配、解析页索引全覆盖，未见同类页级缺口；非逐字/科学认证。source_gate.json按源SHA锁定P2182阻断，priority_source_blocked_requests.jsonl含1个；priority_no_page_gap_requests.jsonl含其余24个，仍未获费用/质量执行许可。别把旧25批整组自动提交，也别把其余1203批当作已做来源核查。新完整PDF需重新解析与重建key。

2183保护文件/cache未变，0网络/下载/API/GPU，只有审计/文档变更；DATA_CARD已写源完整性限制。下一步继续其它可离线质量任务；P2182需补完整本地源或允许后续获取方案，新增费用前确认，微调后置。


## 2026-12-13 R1全R2来源页数/解析索引核查

冻结1934篇23746 PDF页，PDFium/pypdf宽容模式页数与registry及PDF SHA全部一致。1933篇主content_list每页有内容条目；P1807唯一缺page_idx29，v2清单也明确空页，渲染只见Just Accepted水印，没有正文/图表。647份v2清单8134页也核对。P2182仍是源文件只有封面+文章第一页，不可解除其源阻断。

pypdf strict对P2255/P2260重复MediaBox报错后宽容模式可读，所有警告保留，不宣称严格PDF合规；263篇/954个replacement字符待按内容影响调查。独立8384项重算通过，2183保护输入不变；0网络/下载/API/GPU，无生产代码更改/全仓重跑。报告outputs/audit/20261213-r1-corpus-page-coverage/REPORT.md及independent_verify.json。

全部v3候选无缓存1228批现在有source SHA和页级审查附注（request_source_review.jsonl），仍全not_submitted：P2182源阻断1，旧gold test16保持不重跑，dev4待协议/费用，其余1207待费用/质量。页级检查不是全文语义认证，不能自动给调用许可。下一轮继续具体的离线质量问题或准备工作；新费用前确认，微调后置。


## 2026-12-13 R2替换字符影响核查与接续

263篇954个U+FFFD源字符已存于有效UTF-8；旧路由113篇170块306个。98条当前测量按paper/chunk关联，其中pass92/fail4/partial2，所有37637条预测的字符串字段/引文本身没有该字符。三处源PDF抽看显示δ/π/破折号附近数值仍可见，仅助手局部检查。不要将98条一律删除/认证，source context review队列不是科学标签。R7候选51train/2val输入带112个字符，assistant target全无；53例列r7_input_review，原candidate_data_v2未改，训练仍后置。

重要接续：nonpass_diagnostic.json记录4条fail引文quote_similarity=1.0，但value_in_text漏检of75%、of216以及5.77×10- 12to4.43e-10格式；另外2条partial有引用/标签紧连数值问题。可用合成fixture和明确来源做版本化数字识别候选，严格防Na0.67/标签号等误认，不改默认extract_numbers/旧test或自动将range变测量。原数据/分母保持。

报告outputs/audit/20261213-r2-replacement-character-impact/REPORT.md；说明docs/thesis_planning/2026-12-13-r2-replacement-character-impact.md。独立source/count/行SHA核查通过，2190保护文件/cache未变，0网络/API/GPU，无生产代码变更/全仓重跑。977条fail无chunk_id不在98关联统计，v3的12块未精确页锚定，不可虚填页码。


## 2026-12-13 R2数字漏检来源核查，通用原型已否决

P0795/P0896/P1090共4条预测已绑定行/引文/PDF/content-list SHA、旧chunk和3个源页。75%、216 mAh/g及TMO5范围5.77e-12到4.43e-10在页面可见；P0795引文“after”与源页“over”不同，不得以数字存在认证引文/条件。助手观察非人工签字。

全语料泛化原型176条数字判断变化、165条候选pass仅为被否决探索结果；发现相邻数值拼接、标签误拆、单位大小写问题后，已从backend/scripts/tests执行路径撤回候选文件，旧解析/grounding/记录不变。v1/SUPERSESSION.json明确否决，当前权威是v2/REPORT.md、exceptions.json、verification.json及3张页图。2190保护文件SHA不变，0网络/API/GPU；通用修复、历史重判未完成。不要把旧进度口头167条或原型165条当已修复数量。

后续继续计划离线质量项，必要时先定义窄范围候选协议，按独立材料/条件语义验收。已允许千问但新增费用前确认；微调最后做，不启GPU。说明docs/thesis_planning/2026-12-13-r2-numeric-grounding-review.md。

本项最终验证：74项原有数字规范化/grounding回归、Make lint及审计脚本Ruff/py_compile通过；最终执行路径无生产代码变更，未重复全仓测试。验证记录`outputs/audit/20261213-r2-numeric-grounding-candidate-v2/validation.json`。


## 2026-12-13 R2显式单位数值证据离线候选完成

新增numeric_evidence.py及audit_numeric_evidence.py：数值/单位/原文字符区间用Decimal保存，SI大小写与标量/双值端点角色分离；重复单位范围不会拆成scalar，明确Ah/g→mAh/g才允许×1000。补齐标签/化学式误拆、相邻数字拼指数、单位指数缺失/混用、上下界与不确定度等边界。默认extract_numbers/ground_value、旧预测/金标/训练候选未改，候选只由离线入口调用。

1934篇/37637行核查完成，36660行可定位chunk、977行无chunk（2行同时单位/目标无效，不能只按975个分类行计分母）。23164行有同值同单位的引文/源块字面scalar；此数不是正确率。待复核897行：155行新增精确单位数字匹配（133两侧scalar、20端点、1无source、1仅引文），以及742个旧pass中的双值端点匹配，740个在引文未另有同值scalar。所有旧状态不动；range也可能是条件变化叙述，未判科学错误。

全仓2315 passed/6 skipped（113.32秒），80项新增合同测试；Make lint/专项Ruff/py_compile通过。386项独立合成断言通过；另一脚本不调候选解析器，复核49197个字面匹配/868340项断言，队列和行SHA一致。2190原保护文件与cache SHA不变，0网络/API/GPU，无人工代签。权威结果outputs/audit/20261213-r2-unit-bearing-evidence-v3/result_v4_final/；报告同目录上级REPORT.md；合同docs/thesis_planning/2026-12-13-r2-numeric-evidence-contract.md。中间输出保留并SUPERSESSION指向最终，不使用上一轮被否决原型数字。

下一步把复核队列与R7/图谱来源只读关联，查端点下游暴露；不自动删除、重判、训练。独立语义/人工验收、默认切换与历史重算仍未完成；新增费用前确认、微调后置。


## 2026-12-13 R2→R7/图谱/建模表数值表达暴露审计完成

按来源身份核查897条复核记录与R7全部2370例/10851测量目标。253条目标引用含匹配双值端点：train239条/100例/96篇，val14条/7例/7篇；245条完整规范化引文唯一定位，8条未精确定位，均非科学错误标签。181条目标严格连到当前选定预测，其余72条train目标无完全相同当前行，未按同值猜测身份。候选数据/sidecar/快照5份与最近R6回放逐字节一致，未改数据或训练。

旧v2.0与当前本机复现图各736条复核记录对应731个Measurement；R4b候选图737条对应737节点。5条已有implausible未入图；P0594额外说明旧v2将NMO与NMO/1CeO2同值测量合并，仅保留其中一条关系引文，R4b样品图保留两条。没有改旧图、没有Neo4j运行验收。

四份既有建模表46960行源行核对通过：grounded容量表297行、保持率表95行关联端点复核；include_ungrounded两表同样297/95行，另59/33行关联新增精确匹配。不同表重用来源，不可累加成科学错误数。双值表达也可能是不同条件下的有效观测，不能据此自动删样本。

独立复核336232项通过，四表独立来源重算一致；2255保护文件/上一项审计/cache SHA不变，四张表另核SHA，0网络/API/GPU。审计脚本Ruff/py_compile通过；无生产代码变更，不重复全仓，上一项仍2315 passed/6 skipped。报告outputs/audit/20261213-r2-downstream-numeric-exposure/REPORT.md，说明docs/thesis_planning/2026-12-13-r2-downstream-numeric-exposure.md。107例样本复核清单已另存，下一步准备其原文上下文，8条无精确锚点/72条无当前行继续保留；人工语义审核、费用门及微调后置不变。


## 2026-12-13 R7 107例来源上下文复核包准备完成

已为107个候选样本/253条双值表达目标准备完整输入/目标、条件/引文、来源块、content-list邻接内容、PDF链接和页图。最终入口outputs/audit/20261213-r7-source-context-review-pack/pack_v2/index.html，另有Markdown索引及253行review.csv；human_*字段全部空。245条规范化精确引文定位、8条非精确建议及72条无当前完整身份对应均原样保留，没有改训练数据/重判状态。

抽查纠正页定位呈现：content-list可能只记跨页段落起点，P1097实际数字在下一页8，P1689在下一页3。最终加入邻页与显式数字检索候选，共366个去重PDF页；数字候选不认证科学语义或指数。P1097目标cycle=1/100分别存储，双值未必错误；所有局部观察仅助手记录。初版pack保留，SUPERSESSION指向pack_v2。

独立11209项检查通过，重渲染366页、检查2124本地链接，2486保护文件SHA未变；审计脚本Ruff/py_compile通过。浏览器UI工具本聊天不可用，未声称视觉验收；已静态检查链接和源PDF页，临时localhost服务停止。0外部API/模型/GPU；无生产代码改动，不重复全仓，最近仍2315 passed/6 skipped。说明docs/thesis_planning/2026-12-13-r7-source-context-review-pack.md；报告同审计目录REPORT.md。

下一步可用复核包进行人工来源/条件语义审核，或继续计划中其他离线任务；107例未审核、未批准训练。新增费用前确认，微调后置。


## 2026-12-13 R3来源记录级测量图谱候选完成

新增SourceMeasurementGraphBuilder与独立离线CLI，以预测文件SHA＋1基源行号＋原JSON SHA作为测量身份；每条来源独立保留样品、六条件、完整原记录JSON和关系quote。同一位置同内容幂等，矛盾源内容拒绝。启用样品范围时缓存包含样品大小写/公式，legacy默认不变；新图不写共享DOPED_WITH，未启用推荐或生产图切换。

冻结1934篇/37637预测/7780材料真实构建，原pass且非implausible的34942行全部各有节点，2695排除行未入图。候选graph/共51110节点/106666关系，Material5275/Evidence7919/Publication1934。P0594的NMO与NMO/1CeO2、相同1e-11值和条件现在保留两个节点和各自引文。新增图规模不等于新测量或科学正确率。

249图谱相关回归通过，最终全仓2343 passed/6 skipped（111.79秒），28项新增测试；Make lint/专项Ruff/py_compile通过。独立不导入新builder复算源行/ID及完整路径，1093982项检查通过。3633保护文件、旧图谱/cache/复核材料未变，0网络/API/GPU。报告outputs/audit/20261213-r3-source-measurement-graph/REPORT.md，合同docs/thesis_planning/2026-12-13-r3-source-measurement-contract.md。原科学状态、训练候选和论文数字未改。

新图未导入Neo4j、未切默认；材料与条件语义仍未认证。下一项核查查询端对新样品标签、schema/来源元数据的保真，继续离线测试；新增费用前确认，微调后置。


## 2026-12-13 R4来源记录图谱查询保真完成

本地v2查询按原始样品标签返回，完整来源公式与共享节点归一化成分分开保留，schema/version不再固定为旧版；sample key、来源文件/行号/记录SHA、claim_support传入文档、引用及最终回答。精确样品约束优先于全局缩写，保留大小写/标点并阻止短名匹配修饰样品；公式、家族、论文与属性约束继续生效。精确样品不追加无样品身份的图像，也不使用向量扩大范围；legacy默认和生产开关未变。

真实34942条已入图来源全部逐条投影通过，7919证据位置、5486原始样品标签；独立按冻结原JSON复算身份并检查字段/引文/引用，共1257930项通过。P0594 NMO返回8672/8673/8682，NMO/1CeO2返回8670/8671/8681；两条同为1e-11的数据保留各自样品和专属引文。引用依旧按证据位置去重，不能把参考文献项数量当测量数。

新增25项测试通过；最终全仓2368 passed, 6 skipped in 95.94s (0:01:35)，Make lint/变更Ruff/前端类型检查通过。3660保护文件、旧图谱/cache/复核材料SHA一致，0外部模型/API/GPU，无新增外部费用。图仍为显式候选，未Neo4j导入，未自动确认材料/条件语义或改动范围端点状态。报告outputs/audit/20261213-r4-source-query-fidelity/REPORT.md，合同docs/thesis_planning/2026-12-13-r4-source-query-fidelity.md。

下一步继续核查回答/核验对未认证主张与来源元数据的处理；新增费用前确认，微调后置。


## 2026-12-13 R4核验完整引文与未审核状态传递完成

Judge/反思输入原先只呈现正文前600字符，结构化字段缺完整引文、样品/测量身份与claim_support。现保留短片段并完整传递原文引文、原始公式/归一化成分、sample/measurement/publication ID、来源行/SHA和未审核状态；仅来源行图追加提示，要求依原文区分样品、条件及范围角色，grounding pass不作为独立科学认证。旧文本提示、六条上限及评分阈值未改。

34942条真实来源文档逐条核查，873550项通过。P1689源行27585的829字符引文是唯一未完整进入旧600字符正文截取的记录，新输入保留全文；不据此判抽取错误。新增6项、相关63项测试通过，全仓2374 passed, 6 skipped in 93.65s (0:01:33)，Make lint/变更Ruff通过。3689保护文件、历史查询审计/旧图/数据与cache SHA一致，0模型/API/GPU。

结果仅证明输入传递与工程合同，未认证真实Judge准确率、未人工签字、未训练或改历史标签。报告outputs/audit/20261213-r4-verifier-source-fidelity/REPORT.md，合同docs/thesis_planning/2026-12-13-r4-verifier-source-fidelity.md。下一步盘点R0条件差异与R5候选答案的离线来源复核准备；费用前确认、微调后置。


## 2026-12-13 R0条件差异来源复核包完成

旧70个条件字段已绑定当前gold/现存复标51对原始记录，保留两侧完整行、CSV记录/物理行号及文件/记录SHA。发现其中10对原始样品标签不同（全电池标记或文本写法），在复核页显式呈现，不用宽松材料匹配抹掉。41对精确材料身份绑定，10对按同论文/属性/数值/单位/精确引文和争议字段唯一绑定；不裁决科学身份。

入口outputs/audit/20261213-r0-condition-review-pack/pack/index.html；70行review.csv全部人工栏为空。附5篇83张原PDF物理页，逐条候选位置与前后页、整篇页图和原始notes。102侧引文定位中23为NFKC/空白出现、66为科学排版规范化候选、13无完整匹配只给片段建议；位置与页图不等于正确性认证。

R5已有60条numeric_record候选全部唯一对应当前gold行，9条共享待裁决记录：A010/A012/A013/A016/A029/A043/A049/A052/A057，已标关联但不改参考或verified。独立7777项通过，609本地引用有效，83页重新渲染逐像素相同，7项JSDOM搜索检查通过；实际查看5篇代表页，未声称浏览器视觉验收。3788保护文件/旧结果与cache SHA一致，脚本Ruff/py_compile通过。

无生产代码变更，不重复全仓，最近仍2374 passed/6 skipped。0网络/API/模型/GPU，无人工代签、旧test重跑或gold冻结。报告outputs/audit/20261213-r0-condition-review-pack/REPORT.md，说明docs/thesis_planning/2026-12-13-r0-condition-review-pack.md。后续继续R5其余候选的来源准备及总计划离线缺口审计；费用前确认、微调后置。


## 2026-12-13 R5数值候选来源复核包完成

60道numeric_record独立候选（dev8/test52）绑定21篇来源的原始金标行、原题/参考/条件/引文/notes和CSV/文件/记录SHA，准备92张来源及邻页；9题链接R0未裁决项。入口outputs/audit/20261213-r5-source-review-pack/pack_v3/index.html，全部人审字段和源verified保持空白。

原始引文24条NFKC/空白出现、34条科学排版规范化候选、2条未直接完整定位。P0162的A048/A058夹入辅助表**¶36.**，仅提供去标记建议；建议在内容清单相邻54/55项完整匹配，原始两块和PDF第4页均展示。未改原引文或参考，未作科学裁决。pack/pack_v2保留，SUPERSESSION指定pack_v3。

独立8375项通过，750本地引用有效、92页重渲染像素一致；9组JSDOM搜索检查通过，查看4张代表页，未声称浏览器视觉验收。4547保护文件/旧包/旧数据与cache SHA一致，脚本Ruff/py_compile通过。无生产代码变更，不重复全仓，最近仍2374 passed/6 skipped；0网络/模型/API/GPU，旧test未重跑、题库未冻结、未训练。

报告outputs/audit/20261213-r5-source-review-pack/REPORT.md，说明docs/thesis_planning/2026-12-13-r5-source-review-pack.md。下一步逐项审计总计划剩余离线缺口；人工质量门、费用前确认与微调后置保持。


## 2026-12-14 R4模板回退数值与单位边界修复完成

计划逐项审计发现旧回退会将负倍率/圈数读成正数、传入inf或下溢0、将大圈数转float失真，并可能忽略显式未知单位或抹平单位大小写。现保留符号、检查非负条件/有限值/非零下溢、圈数用64位范围精确int；规范单位大小写及未知/复合单位严格检查，无法完整表达则unsupported且不读库。文本规范化新增显式case_sensitive_units参数，仅模板开启，原默认保持。

新增46项/相关86项通过；最终全仓2420 passed, 6 skipped in 107.07s (0:01:47)，Make lint/变更Ruff通过。独立102条参数矩阵通过，1934篇冻结Markdown共110328348字符的默认规范化结果与旧实现逐字一致；4829保护文件/旧结果/cache SHA不变。无模型/API/GPU/真实数据库调用，不代表Text2Cypher准确率或Neo4j验收。

报告outputs/audit/20261213-r4-template-numeric-fidelity/REPORT.md；合同docs/thesis_planning/2026-12-14-r4-template-numeric-fidelity.md。继续总计划逐项完成度审计，人工/费用门与微调后置保持。


## 2026-12-14 总计划逐项证据审计与下一步收口

对照原计划登记47项要求、77处文件引用，明确工程/产物与人工/科学质量门的差别。独立390项证据复核通过，91份资产源与导出SHA一致、9张图谱分析图及16张SHAP存在。当前有2420 passed/6 skipped全仓证据，另119项护栏/模板/启动检查通过、2项跳过。没有据文件数量或测试数量宣称总计划完成。

R0的51对70字段仍待人工；R1筛选抽检51条、R3三元组200条、R2b图类型100条的人工栏全空；R5原131题和独立60题仍未批准，正式dev/test文件缺。R2历史test最佳.7992未达.80；R3组成48.17%/调用66.57%未达85%，R3b区间门部分未达。1934篇任务中1875篇有预测行，任务/行/样本分母分开记。新R3来源图仍为候选，不能混写旧图数据。

当前Docker服务可达（29.5.3），但镜像/容器为空、Neo4j端口不可达；不沿用早期“Docker服务不可用”的表述，也不说真实库验收通过。README更新本地真实编码器只完成CPU冒烟、固定阈值0命中；PROMPT_CARD同步来源核验追加提示尚无模型效果评测。

报告outputs/audit/20261213-plan-completion-audit/REPORT.md；要求/文件/证据分别存requirements.json、named_file_inventory.json、evidence_bindings.json。说明docs/thesis_planning/2026-12-14-plan-status-audit.md。§10清单按具体范围重写，保留未完成质量门。下一步补齐R1筛选样本与R3三元组的原文复核材料，再评估来源隔离的图像接入；新增费用前确认、微调后置，整体目标继续active。


## 2026-12-14 R3人工抽检表的逐测量引文修复完成

旧抽检脚本把同Evidence的多条引文拼到每个Measurement，且漏低电压/温度和证据身份。现优先关系quote、仅唯一节点引文回退；补充六条件、measurement/evidence/material ID及可用来源字段。新增独立--out-dir，已有抽检表或统计拒绝覆盖。按原图、seed42、n200生成的新样本顺序和测量集合不变，173条引文修正为各自关系quote；新表位于outputs/audit/20261214-r3-audit-row-fidelity/sample/，人工栏全空。

独立5004项/新增10项/相关16项通过，最新全仓2430 passed/6 skipped（81.65秒），Make lint通过。4881保护文件、旧图/样本/cache未变，0模型/API/GPU。此为抽检材料工程修复，未测三元组精度，也不能恢复旧图已丢失的科学身份。报告同目录REPORT.md。R1筛选包构建另发现P038/P041旧编号不在当前注册表，正在核对来源，尚未宣称完整完成。


## 2026-12-14 R2b原100图来源复核包完成

保留原100图/51篇及样本顺序；补齐228张原PDF/邻页、448张同组原图、解析器位置及原始图注/内容清单。99份模型描述和355条观察默认折叠，F017缺失保留；100行图级与355行观察级人工字段全空。每条记录绑定原CSV物理行/记录SHA、注册表与PDF/Markdown/图片SHA；F061/F062图注仅换行差异，两份保留。

独立15246项、1534条本地链接、228页像素、448图SHA和JSDOM搜索/折叠/选中标记通过；实际查看F001/F017/F061/F100原图与论文页，未作真实浏览器视觉验收或科学判定。275保护文件及610输入SHA不变，Ruff/py_compile通过。无生产代码变化，未重跑全仓；最新仍2456 passed/6 skipped。0网络/API/GPU，无新增平台费用。

入口`outputs/audit/20261214-r2b-source-review-pack/pack/index.html`，报告同级上层`REPORT.md`。材料准备完成，人审/10题qrels/CLIP对照/F017/正式图谱导入仍待完成。总剩余清单已同步`docs/thesis_planning/2026-12-14-plan-status-audit.md`；不再重复重建已有复核包。人工审核/GPU训练未授权，新增费用前确认，微调后置。


## 2026-12-14 R3构建侧BGE-M3候选与审核后转换工程完成

原计划缺失的构建侧向量路径已补：本地BGE-M3 CPU对5275材料生成1024维向量，2734未解析来源各最多3个同家族目标，共8202对；543对达预定0.90阈值，涉及215来源。前100候选附双方原文入口和来源测量上下文；全部543行人审栏空白，没有实际合并，组成覆盖率48.17%不变。

受审应用入口默认拒绝未授权调用；须前100项完整接受/拒绝、审核者/带时区时间，接受项含来源论文逐字引文，同源多目标/篡改/冲突均拒绝。应用只写新目录并保留全部非Material节点原字典、测量样品/值/条件/引文/来源SHA，原材料和重定向边落审计。真实数据仅prepare，apply仅合成测试。

新增50项通过，全仓2506 passed/6 skipped（97.53秒），Make lint/变更Ruff/py_compile通过；独立187556项余弦/排名/来源检查，16向量抽样重编码最大差1.58e-7；174保护文件与1952输入SHA不变。0外部调用/GPU/新增费用，未导生产或Neo4j。入口`outputs/audit/20261214-r3-vector-merge/review_bge_m3_v1/index.html`，报告同级上层`REPORT.md`，合同`docs/thesis_planning/2026-12-14-r3-vector-merge-contract.md`。

R3工程缺口收敛，但实体科学身份、前100合并候选人审、200三元组精度与真实库仍未完成。人工审核/GPU训练门未授权，新增费用前确认，微调最后进行。


## 2026-12-14 R5结果绑定、完整配对和离线比较工程完成

发现原比较只核题目ID、汇总可能缩分母，新结果现绑定题集内容/评分合同/逐题/实际系统输入SHA以及题量/位置，保存回答/引用/token和整行SHA；比较拒绝双方同时缺题、同ID变参考、格式漂移或伪造结果。汇总重放确定性评分，旧无绑定结果保留但不进入新比较。

新增只读compare_qa_runs.py，实际运行入口另保存配置白名单/模型与端点SHA/题库/实现/产物SHA，已有目录不覆盖。DirectLLM保留响应token，缺失/不一致为null；工作流嵌套调用总量仍未知，不能作0费用。没有改评分阈值、金标或原候选，没有真实模型调用。

新增51项通过，当前全仓2557 passed/6 skipped（78.77秒），Make lint/Ruff/py_compile通过；实际CLI跑12合成题/24结果，独立462项核查通过，6种CLI反例均拒绝且无输出。246保护文件SHA不变。证据`outputs/audit/20261214-r5-run-comparison/REPORT.md`，合同`docs/thesis_planning/2026-12-14-r5-run-comparison-contract.md`。这些是工具实验，不是正式S0–S4、C类语义或人审校准结果。

继续保留200题冻结、人审、50回答校准、真实模型对照/消融、完整调用成本和失败分析等待办；人工审核/GPU训练未授权，新增费用前确认，微调后置。


## 2026-12-14 注册表检索快照与S1 BM25接线完成

核对正式对照配置时发现默认chunk_preview.jsonl不存在。现从2253主论文注册表导出独立快照：2136篇入检索（1934研究、115综述、87计算），117无关和15重复注册项另列；256944片段覆盖183040原始文本字段，论文/页码/内容项/字段指针/精确字符区间和SHA完整。P2182仍标来源不完整，不把页面清单齐全当全文齐全。

S1接线仅BM25加一次主模型生成，记录实际检索来源；无命中直接拒答，未用的检索文献不计引用，非法引用保留计错。完整真实BM25三条查询各5候选，现有RetrievalService另返回8文档/8引用；本轮生成仅合成，不报告QA准确率。首次全库索引被P1537的V0/0触发除零，已在分词化学词元边界处理，原词保留、无效化学附加词跳过。

新增28项，最终全仓2585 passed/6 skipped（81.01秒），lint/Ruff/py_compile通过。独立4673172项检查通过，2136篇231925内容项页码范围核查通过；6410输入和126保护文件SHA不变。默认配置/向量库未切换，0API/模型/GPU、无新增平台费用。快照`outputs/audit/20261214-retrieval-corpus/snapshot_v1/`；报告同级上层`REPORT.md`；合同`docs/thesis_planning/2026-12-14-retrieval-corpus-contract.md`。

剩余统一dense/sparse/CLIP索引、历史v0.5的S2身份、S3/S4固定配置及真实系统可用性、正式题集人审和对照。不能把当前工作流改名当作历史S2；人工审核/GPU训练未授权，新增费用前确认，微调最后做。
