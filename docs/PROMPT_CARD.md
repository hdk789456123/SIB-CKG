# Prompt card

| Prompt | File | Purpose | Tuned on |
|---|---|---|---|
| extract_v1 | `backend/infrastructure/ingestion/llm_extraction/prompts/extract_v1.md` | historical extraction baseline | gold **dev** split only |
| extract_v2 | `backend/infrastructure/ingestion/llm_extraction/prompts/extract_v2.md` | frozen teacher measurement extraction | gold **dev** split only; test A–D already executed, no test-driven prompt tuning |
| screen_v1 | `.../prompts/screen_v1.md` | research / review / off-topic classification | spot-check sample |
| figure_v1 | `.../prompts/figure_v1.md` | 图表理解：图类型、坐标轴、数据点读数 | 100张图类型已有AI辅助标签（AI-R2B-001）；不是人工标注，读数未认证 |
| Text2Cypher C1 | `backend/infrastructure/tools/text2cypher.py` SYSTEM_PROMPT/FEW_SHOT + ontology schema | 单组件只读查询；固定2条例子 | 仅dev29开发；AI-R4-003/004，不用于重跑R5/test |

Every output row records `model` and `prompt_version`; the response cache key includes both, so
changing a prompt can never silently reuse old results. Known failure modes are appended here
after each error analysis.

`r2_integrity_v1` is a separate **postprocessing** version, not a prompt revision. The
2026-12-12 batch completeness, source-number grounding and significant-digit deduplication
fixes replay cached teacher responses without changing the prompt or cache key. Old test
metrics remain stored under their original gold/processing assumptions; any corrected
offline scoring must be written to a new run and disclosed.

Known limits: grounding checks lexical/numeric support, not material/condition attribution.
The optional figure-description index exists; it has not replaced the production default.
Figure-type and triple scores now have AI-assisted review evidence (88/100 and 148/200);
independent human-reviewed precision and figure numeric-reading accuracy remain uncertified.

## 当前 Text2Cypher C1（2026-12-18，AI-R6-001 核对）

SYSTEM_PROMPT SHA256: `339b69ea300d34fd3d90e2d478b15c43603aecd483e2410283f32c944f312f28`。
来源：`outputs/eval/r4/repeat-20261218/text2cypher_execution_freeze.json`；
文件内code SHA绑定生产组件、ontology与评分器。模型为`qwen4-max`，temperature=0.0，
disable_thinking=true，max_output_tokens=4096，max_repairs=1；配置与AI-R4-003相同。
C1恢复AI-R4-001原提示词、2条few-shot和原schema文本（未写mentions数组提示），
保留AI-R4-002的invalid_output契约、显式null和来源限定gold formula评分。

已识别失败模式：模型返回JSON数组/结果行而非含cypher键的单一对象；
call_json默认最多2次JSON重试耗尽后记invalid_output，不能当正确拒答。
仅对象`{"cypher": null}`才为显式unanswerable；成功查询无行另按冻结评分规则核对。
一次call_json计一次逻辑attempt，内部API重试另逐请求记用量，两个计数不能混报。
Material.mentions为数组但C1提示未说明，直接toLower数组的Neo4j类型错误仍是已知限制；
本步不据此调整提示。五轮结果用均值±样本SD与逐轮明细，不择优、不据单轮归因；
见`outputs/eval/r4/repeat-20261218/repeat_summary.json`及OQ-R4-002。

以下2026-12-14段落是当日工程记录；当时的“未评测/待冻结”不覆盖批次2和AI-R4-004的后续证据。


## 2026-12-14 查询与核验说明

Text2Cypher与模板的共同输出现要求来源行身份、SHA、原始记录、claim_support、data_origin及training_eligible；
空/false/未知状态保持原值。受控执行在既有修复循环内核对返回行与绑定图，失败信息只含字段合同错误代码。
查询文档从原始行恢复样品标签/公式，另存归一化成分；整段原始JSON不进入生成提示。候选来源/未审核状态
在结构化证据和引用中保留，不把grounding pass解释成人工通过。合同
`docs/thesis_planning/2026-12-14-graph-query-row-binding-contract.md`。

正则数据消融沿用S4的模型和提示，只替换结构化图谱输入；原有核验提示中的“model-extracted observations”
统一改为“automatically extracted observations”，以同时覆盖LLM和正则候选。两类来源均不因ID/SHA自动获得语义认证；
正则grounding_status为空、claim_support=not_assessed，不伪标pass。没有给正则组单独放宽引用或评分规则，
没有根据gold/test调整正则、提示或参考答案。

逐次用量记录不改生成/核验/查询提示。受控Planner现用同一结构化输出接口的include_raw模式，
取得响应用量后继续返回parsed的PlanSchema；正常服务未启用记录时保持原调用方式。
所有调用只保存输入消息SHA，不把参考答案、密钥、推理内容或供应商异常消息写入用量账本。
回答节点实际会传入流式回调，已同时记录stream和invoke；流式失败后的原有invoke回退独立计次，
流式usage缺失仍保留未知，不通过切换生成方式制造可比性。
实际文本2Cypher的JSON重问和Cypher修复分别记请求，提示沿用现有逻辑。
合同 `docs/thesis_planning/2026-12-14-model-usage-ledger-contract.md`。

S0/S1受控入口分别保留原计划qwen-plus与共同primary直接问答控制组；S0只发送runner生成的问题及格式合同，
不附参考答案或检索证据。S1沿用单次生成的BM25证据提示，仅回答实际使用的[E#]映射为来源，
未知编号保留unresolved，JSON-only优先。正常响应文本块按顺序拼接，reasoning/thinking不作为回答评分；
不再将列表的Python表示当正文。正式跨系统模型/输出协议仍未冻结，未做真实模型遵循率或QA效果结论。
合同 `docs/thesis_planning/2026-12-14-s0-s1-controlled-baseline-contract.md`。

原版S2受控适配也给回答及Self-RAG反思追加同一论文marker格式约定，保留原版原始提示和PlanSchema；模型调用传输/结构化接口适配显式记录。回答按实际8条文档、反思按实际6条证据映射；旧图只观察原生可见关系的真实Publication端点，不扫描引文裸ID/社区标签。原版Judge先于反思，未补一次v2核验，不能把原判定说成修订后的认证。当前只做替身工程联调，无真实模型遵循率/QA结论；合同`docs/thesis_planning/2026-12-14-s2-controlled-runtime-contract.md`。

受控S3/S4评测另加`explicit_paper_markers_v1`引用合同：用`[[paper:P0101]]`并逐条映射正文/图谱段中的局部证据编号，实际完整消息SHA及来源映射逐题留存。只计最终回答显式使用的论文，检索到未引用不计；未知ID保留unresolved进入精度分母，普通[1]/年份不推断。JSON-only题仍以原格式优先。该提示仅用于受控适配器，普通API提示未改；没有真实模型遵循率/引用质量结论，正式跨系统输出协议仍须冻结。详见`docs/thesis_planning/2026-12-14-r5-controlled-runtime-contract.md`。

抽取教师prompt仍为既有extract_v2；此轮没有基于test改提示或调用真实模型。
Text2Cypher示例/投影优先逐测量SUPPORTED_BY.quote，避免把Evidence.quotes聚合列表当作每条测量的证据。
Judge与反思适配器遇到source_row_measurement_v1时追加来源限制：ID/SHA仅证明来源链，
grounding pass不认证样品/条件/范围角色；完整引文、原始样品和未审核状态传递给评判。
该追加内容已通过本地模拟和34942条来源格式化核查，未测真实模型遵循率或质量改善。

参数化模板的case_sensitive_units只作用于查询数值解析，不是extract_v2或默认grounding的新版本。
模板拒绝负条件、非有限/下溢数及未知单位，不把不支持的条件静默丢掉。
当前R5正式结果与R4 dev五轮诊断均已有冻结证据；AI辅助评价和开发集诊断仍不构成独立人工认证。原test结果和旧缓存保留。
