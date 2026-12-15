# Prompt card

| Prompt | File | Purpose | Tuned on |
|---|---|---|---|
| extract_v1 | `backend/infrastructure/ingestion/llm_extraction/prompts/extract_v1.md` | historical extraction baseline | gold **dev** split only |
| extract_v2 | `backend/infrastructure/ingestion/llm_extraction/prompts/extract_v2.md` | frozen teacher measurement extraction | gold **dev** split only; test A–D already executed, no test-driven prompt tuning |
| screen_v1 | `.../prompts/screen_v1.md` | research / review / off-topic classification | spot-check sample |
| figure_v1 | `.../prompts/figure_v1.md` | 图表理解：图类型、坐标轴、数据点读数 | 未调优（需先人工标注 100 张图的类型与读数） |

Every output row records `model` and `prompt_version`; the response cache key includes both, so
changing a prompt can never silently reuse old results. Known failure modes are appended here
after each error analysis.

`r2_integrity_v1` is a separate **postprocessing** version, not a prompt revision. The
2026-12-12 batch completeness, source-number grounding and significant-digit deduplication
fixes replay cached teacher responses without changing the prompt or cache key. Old test
metrics remain stored under their original gold/processing assumptions; any corrected
offline scoring must be written to a new run and disclosed.

Known limits: grounding checks lexical/numeric support, not material/condition attribution;
figure descriptions are not yet integrated into the production index; visual accuracy and
human triple precision have not been measured.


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
所有prompt效果结论仍待独立的人工/模型评测；原test结果和旧缓存保留。
