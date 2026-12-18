# R0科学问题（AI-R0-008）

## OQ-R5-004 — no_entity_linking独立数据库端口（AI-R5-007/008）
结论：采纳。用户已明确批准本批仅为no_entity_linking的只读预检与执行开放127.0.0.1:27687；其他组仍使用7687或regex的17687，不扩大外网预检权限。
依据：初次全组预检12/13通过，独立未合并图错误接入主库7687时返回database_node_content_mismatch；失败日志原样保留。获准后只补跑独立图，outputs/eval/r5/batch2-20261216/preflight/entity_27687/checks.json实测status=passed、checks=13、blocked_network_attempts=[]、generation_construction_attempts=0、model_api_calls=0。

## OQ-R5-005 — v2.4主图与既有no_entity_linking图的消融解释范围（AI-R5-008）
结论：保留原值并写理由。遵照用户冻结设计执行既有独立未合并图，不自行重建或把v2.4主图冒充无实体链接图；结果只能说明这两套冻结图配置的差异，不认证为单独实体链接步骤的纯因果增益。
依据：本轮用户只改绑S3/S4的结构化主图为v2.4，保持其他协议字段不变；unlinked.json仍绑定graph_unlinked_final，而v2.4另含电压窗口回填和材料卫生修复。模型、文本语料及其余配置一致也不能消除图版本事实差异。保留两套敏感性分母与全部失败项，不为取得好结果改动对照数据。

## OQ-R5-006 — 冻结S2的输出截断与主比较解释范围（AI-R5-008）
结论：保留原值并写理由。正式test首轮沿用冻结历史工作流、提示词及8192输出上限；不在观察test失败后调整参数或重跑。所有运行失败仍计入质量分母，另报运行失败数，不能把相对S2的差异全部归因于检索/图谱能力。
依据：outputs/eval/r5/batch2-20261216/runs/main_s2/前3题A002/A003/A004的历史fast调用均返回LengthFinishReasonError，真实usage显示output_tokens=8192、reasoning_tokens=8192、finish_reason=length；回答检查点保留SystemOperationalError: historical_workflow_failed。最终失败总数以首轮完整run_manifest与结果文件为准，不用当前3题推算全组数字。

2026-12-17 dev对照补充：保留原值。dev_s0_common/E018的qwen4-max调用返回finish_reason=length，output_tokens=8192、reasoning_tokens=8192、output_text_chars=0；SDK未抛异常，冻结答案为空且评分失败。该例说明“运行错误数=0”不能代表无截断或有效回答，需同时披露长度耗尽与空答案，不在看到dev/test结果后改thinking或输出限额。证据为对应model_usage/q0019/c0001.json与error_analysis_dev_s0_ai.jsonl（AI辅助审核，AI-R5-008）。

## OQ-R5-007 — 反证引用计入多跳精度分母（AI-R5-008）
结论：保留原值并写理由。正式评测保持冻结引用解析及多跳判分，不因看到test样例调整评分；报告须说明“提到其他来源作为反证”也可能被算作额外引用，严格引用集合得分不等于逐句来源断言的正确率。
依据：main_s1/E015正确定位P054，但用P1546作反证，冻结citation_precision=0.5；E020主体与数值定位P0107，末句“No other retrieved excerpt reports this value [E3][E4][E5][E6]”把4个反证来源也收入引用集合，precision=0.2、recall=1.0，冻结correct=false。对应traces/0091.json、0095.json及error_analysis_s1_ai.jsonl保留原文；仅做AI辅助错误解释，不改原答案或得分。

## OQ-R5-008 — 本批未知用量触发139元投影上限（AI-R5-008）
结论：保留原值并写理由。保留预算上限139元和首轮全部失败项；已完成4组380题次，S4与dev合计266题次不启动、不重跑既有test。继续付费执行须先取得可核对的缺失用量/账单，按原算法重算可在上限内执行，或由用户明确决定新的预算约束；“继续”不解释为放宽上限。
依据：2026-12-16 22:13:35（Asia/Shanghai）formal_status.json为stopped_budget_projection。784次调用中743次有真实用量，已知公开价小计19.4993429元；41次未知预留101.4394624元，剩余266题次×0.1455元=38.703元，合计投影159.6418053元。未知41次中36次错误链为APIConnectionError/ConnectError/ConnectError/gaierror，日志原文[Errno 8] nodename nor servname provided, or not known；另5次为PlanSchema子任务超80字的ValidationError。无HTTP响应不能认定供应商故障，也不能把未知账单写0。
证据：outputs/eval/r5/batch2-20261216/{formal_status.json,formal_execution.log,operational_diagnostics.json,per_call.csv}。此处159.64是预算情景而非实付；全局累计供应商账单仍unknown。需要用户决策/提供信息：核对41次调用的真实用量或账单；在此之前保留预算停止。

2026-12-17用户决定：采纳本批总上限180元（不是新增180元）。用户对“先免费连通性检查，通过后只续未运行266题；原380题不重跑、未知账单不记0、全局800元不变”的审批项回复“我确认”。本条预算停止条件据此改为180元，旧139元停止记录与已执行结果保留；授权附录见outputs/eval/r5/batch2-20261216/resume_authorization_20261217.json。

2026-12-17续跑实测：已按180元授权完成S4首轮，原380题次未重跑；现共475/646，dev的171题次未启动。1115次调用中1046次有usage、69次未知；已知公开价小计25.0634683元，未知预留218.6951936元，剩余预估24.8805元，总投影268.6391619元。预算按冻结策略在组结束时检查，S4运行期间未知预留上升，组末再次停止，不能把投影说成实付或声称180元约束已经解除。未知69次含50次DNS解析失败及19次规划结构失败。事后免费TLS复查3/3通过且与冻结端点一致，只说明当时可连，不代表间歇问题根治。保留180元上限和停止状态；下一步优先核对未知账单，不默认继续加预算。

2026-12-17免费对账诊断（AI辅助审核，AI-R5-008）：采纳69行逐次清单unknown_usage_reconciliation.csv，含时间、模型、题号、错误链、原始usage文件SHA和冻结预留；真实用量追回0。50次DNS错误预留203.074944元，19次结构校验错误预留15.6202496元，均为预算情景，不是已付账单。已安装SDK在结构校验异常的response字段附HTTP响应；冻结记录器仅读取completion。真实SDK加MockTransport的离线复现：模拟响应40 token，记录器仍为unknown；模拟数值不补入真实账本，也不能证明19份原响应均有usage。现存回调响应在69次调用时间区间内均无候选，且未保存供应商request_id，不能本地恢复对账。保留原值：不得为继续实验修改冻结后端或把未知费用归零。

同次免费网络观察：系统DNS/TLS为12/12；直接查询192.168.0.1曾超时、192.168.1.1正常，随后两者UDP各3/3、TCP各1/1正常。该现象只支持当前曾有一次解析器超时，不证明历史50次错误的责任方或故障已解决。证据为usage_reconciliation.json和dns_resolver_comparison.json；未修改系统DNS、.env或请求配置。排除“仅凭连接成功即可解除预算停止”。下一步需供应商用量/账单对照69行清单，或用户另行明确预算；现仍保留180元上限、dev171题次未运行。

2026-12-17用户再次明确决定：采纳“批准本批总上限 ¥300，继续剩余 171 题次”。本批总上限由180改为300元，全局800元不变，不是另加300元；未知用量和预留算法保持，仍按原组边界预算门停止。原475题次逐文件冻结，全部test不重跑；只续dev_reference及8个dev变体。授权与原停止快照见dev_authorization_300_20261217.json、pre_dev_resume_status_20261217.json，独立入口scripts/resume_r5_dev.py不改旧runner或后端。免费DNS/TLS3/3及三库整库投影均匹配，预检API/HTTP/图写入均0；实际执行量以后续formal_status.json为准，不把本次授权记成171题次已执行。

300元授权执行结局：采纳。原计划646/646题次、14/14组均已执行；本次仅新增dev171题次和584次调用，原475题次的2628文件及主表字节不变。最终1699次调用中1623次有真实usage，76次unknown（50次历史DNS错误、26次规划结构校验失败）；已知公开价小计35.3537447元，未知预留224.4500224元，剩余0，总预算投影259.8037671元≤300。实际/历史供应商账单仍unknown，不把投影当实付；费用对账问题保留，但不再把本批执行状态写成预算阻塞。正式结果与dev消融均保持冻结分母，24项配对检验均运行；全部dev Holm p=1.0不构成等效认证。证据为dev_final_report.log、dev_final_verification.json和formal_status.json。

## OQ-R5-009 — 冻结拒答检测漏识别及中文模板回显（AI-R5-008）
结论：保留原值并写理由。保留首次评分和题面，不在test后修改拒答正则或把语义判断覆盖到主表；错误分析明确区分未拒答与检测器漏识别，不能把固定拒答分数直接当作语义幻觉率。
依据：S2/D020、D021及S3/D014、D016、D025均有明确无目标证据/不给目标数值的表述，但固定检测未识别；S3/A006、A034、A035证据门输出中文拒答并回显问题，不满足冻结JSON记录契约。见error_analysis_s2_s3_ai.jsonl及相应原始traces。审阅仅用于解释，score_changes=0。后续若修检测器需新版本和新设计，不能静默覆盖本批数字。

## OQ-R5-010 — S4冻结改写降级门影响端到端分数（AI-R5-008）
结论：保留原值并写理由。按用户已批准的冻结首轮继续执行，保留所有运行失败，不观察test后调低降级门或改写提示词，也不重跑。最终报告须把运行错误与知识/检索回答错误分开披露，不能把S4原始分数单独解释为图谱质量。
依据：180元授权续跑的S4前14题检查点均为运行失败；抽查第1/5/10/14题的traces记录failure_code=required_component_degraded，degradations为query_rewriter/ineffective_rewrite，相关改写模型调用返回而非连接失败。另有2次planner ValidationError。当前14题仅为首批事实，不外推整组；最终数量以完整首次run_manifest及绑定结果为准。
证据：outputs/eval/r5/batch2-20261216/runs/main_s4/{answer_checkpoints.jsonl,traces/}。此条只解释冻结执行口径，不改变题面、rubric、参考、评分或图谱。

完整S4首轮结论：95题中49题运行错误；37次ineffective_rewrite、14次planner结构失败、5次流式连接失败与4次planner连接失败是可重叠的诊断事件。数值记录0/43；定量含/排除歧义15/92与13/75。保持原分，不把统计完成视为系统质量认证。

补充：S4图工具148次调用，28/95题至少返回1行，返回行含重复计85，绑定失败0；图已被调用但数值记录仍0/43，不能用图命中率代替端到端准确率。

## OQ-R5-011 — 冻结HyDE变体的生成长度耗尽（AI-R5-008）
结论：保留原值并写理由。保留dev_hyde_on的19题首次失败，不改thinking/输出限额、不重跑；该消融只能报告此冻结实现的端到端结果，排除把它解释为HyDE方法本身无效的科学结论。
依据：2026-12-17该组19/19题有运行错误、定量0/18；80次component=hyde调用全部status=returned、finish_reason=length、output_tokens=120、reasoning_tokens=120、output_text_chars=0，轨迹记录hyde/empty_generation并触发冻结降级门。真实usage已记录，不能把空输出说成0费用。另有其他可重叠降级事件，不将全部错误只归因于检索质量。
证据：outputs/eval/r5/batch2-20261216/runs/dev_hyde_on/{model_usage/,traces/,run_manifest.json}；本条为AI辅助审核+AI-R5-008的诊断，不改评分或认证原论文。修复只能另行新版本实验，不能覆盖当前冻结结果。

## OQ-R5-012 — S2历史基线绑定v2.2主图与主比较解释范围（AI-R5-008）
结论：保留原值并写理由。S2为冻结历史工作流，`outputs/eval/r5/batch2-20261216/protocols/s2.json`的`common.graph_nodes/graph_edges`仍指向`outputs/audit/20261213-r3-source-measurement-graph/graph_final/`（v2.2），nodes SHA256为`e62fd2ace5057433e97f1ddfcbc1c11f75f28b709ace9a1d81f170daad2685c9`，edges SHA256为`07e827d9e38367fb66c462f268bf0cf07e5ccd1522abc62922a71391433997ca`。`outputs/eval/r5/batch2-20261216/protocols/common.json`（S3/S4及使用该协议的dev工作流组）已绑定`data/kg/v2.4-material-hygiene/`，nodes SHA256为`67e8a055217a337802c8843033194795348b12d8c957f8a5b60007976a271059`，edges SHA256为`375768a5b45c8d7a809cc9f1431c989c6f87b56b3d6a5e13328894e0b60cacc4`；四份数据文件实际SHA均与协议相符。
依据：`outputs/eval/r5/batch2-20261216/runs/main_s2/run_manifest.json`的`protocol_file_sha256=b31479e7f092c281d1457fa4af67bd4623048a0f2b9e2c8268de499d51f6b3d0`，与2026-12-15 v3冻结的`outputs/eval/r5/batch2-20261215/protocols/s2.json`及本批`s2.json`实际SHA相同，协议未改；`system_metadata.native_settings.graph_retrieval_enabled=True`。`outputs/eval/r5/batch2-20261216/runs/main_s4/run_manifest.json`的`protocol_file_sha256=a41aec6ae76f558e7702cb5db937aeac91fdc9b4b54687e473f498775520c0d3`，与本批`common.json`实际SHA相同。
解释范围：S2 vs S4的配对比较同时混有系统差异与图版本差异，不能把差异全部归因于检索/图谱能力。按冻结设计不重跑、不换图；论文与报告必须注明此混杂因素。本条与OQ-R5-005（unlinked图版本差）同类但对象不同，针对S2历史基线；AI辅助审核登记编号为AI-R5-008。本次仅补披露与账本，score_changes保持原值。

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

## OQ-R5-003 — 只补Evidence引文中的电压，无法达到联合覆盖60%（AI-R5-005）
结论：保留原值并写理由；没有可定位同一测量引文的完整窗口就保持空值，排除本轮达到覆盖门和正式放量。不给缺失测量创建答案节点、不跨实验继承窗口。
依据：v2.1-condition-backfill仅安全补3条/6字段（保持率2条、首次CE1条）；specific_capacity的倍率且完整电压窗口仍6129/19880=30.82998%，未到60%。838条有显式窗口候选中38条窗口多值或已有端点冲突，原值不改；冲突率38/838=4.53461%。文件内逐条支持边、原文JSON pointer、物理页、片段及哈希见data/kg/v2.1-condition-backfill/{backfill_decisions,conflicts}.jsonl。
科学边界：引文里的平均/中点电压衰减、平台和截止电压变化不是测试窗口。首轮规则查出6个这种反例，已排除且增加反例测试；未发布到最终图。最终补值全部3条已AI复核，另抽47条已有窗口，20条作AI辅助核查，不能称为“50条回填的人工核查”。
需决策：若后续要达到60%或补A007的90起始节点，必须另行授权扩大到统一的上下文条件归属或源记录修复。本轮按禁止重抽/新测量的范围停止扩展，不启动正式全量。继续完成同10道dev的一次复测，并保留全部失败，不筛选重跑。


## OQ-R3B-001 — 正则训练绑定与共同金标对照不可估计（AI-R3B-001）
结论：排除并写理由。排除本批“正则vsLLM下游预测性能已完成或已认证”的结论，保留现有候选和所有旧模型原值，不将training_eligible=false改为true，不把缺失MAE/R²记作0。
依据：outputs/eval/r3b/regex_vs_llm_holdout.json及batch4_protocol.json。同1934篇Markdown的SHA逐篇核对后，6733条正则全部无canonical单位且块级公式/数值绑定not_established；排除30篇金标后，比容量825条（可解析式252）、保持率5788条（可解析式1897），可合法训练均0。LLM排除对应金标234/99行后为14992/7444行；相同技术过滤后13044/5097行，但文本grounded仍非独立科学认证。
处理：616/524两套口径的抽取覆盖、特征覆盖和逐论文明细均照实落盘；两侧模型拟合未运行，MAE/R²均null。新的共同留出覆盖读取不改ADR-10历史R2 test分数，不调用提取模型。
需决策：若要解除这一科学前置缺口，需另行确定如何获得逐条可核验的正则公式—目标—条件绑定与canonical单位；同意直接训练未认证块级候选不能替代绑定证据。本批停止该性能主张，继续其余项，不等待或建audit包。

## OQ-R4B-001 — 时间留出缺乏已认证策略及明确基线（AI-R4B-001）
结论：排除并写理由。排除本批可信Hit@3/5与推荐就绪主张；推荐入口保持关闭。候选观察、出处及现有图谱原值保留，不把无dopants当未掺杂对照。
依据：outputs/eval/r4b/holdout_hit_at_k.json与case_studies.json。指定v2.1-r4b-provenance-20261213-v2共25382条观察，17602 candidate_only、7780 legacy_unverified，dopant_support_status全部not_assessed，ControlObservation=0。cutoff固定2023，候选和基线同样仅允许year<2023；留出为2023–2026，未知与未来年份均排除。有效早期策略0、明确基线0、有效留出目标0，Hit@3/5是0/0未定义，不能报0%。
处理：时间分布、未认证目标签名和三个要求的案例已输出；案例中的后来论文只用于描述目标，不泄漏到早期排序。样品基体、策略支持、同条件对照未成立时不生成排名，也不以共同家族替代共同基体。
需决策：若要产生可信命中率，需另行确定并核验paper/sample限定的基体—策略身份、明确未改性对照、精确条件以及留出策略真值。本批不重抽、不改图、不开放recommend()。


## OQ-R4-001 — Text2Cypher真实dev的输出契约与结果质量缺口（AI-R4-001）
结论：保留原值并写理由。保留本批29题真实原始运行与全部49请求，不在批次5修生产提示词/代码，不重调模型；排除组件已就绪、可执行等于正确及质量认证主张。
依据：outputs/eval/r4/text2cypher_dev_execution.{json,md}、text2cypher_execution_freeze.json、questions/、usage/与scoring_correction.json。真实v2.4 Neo4j可用，status=ok 18/29，但正确10/26；numeric 2/10、aggregate 0/3、multihop 0/3、unanswerable 8/10，mechanism不适用。49响应中21个不是Cypher对象；D004/D010连续非对象输出被原组件当unanswerable，不能算正确拒答。4次查询把Material.mentions数组传给toLower导致Neo4j类型错误；题内原生修复保留，不以模板遮盖。A015通过现有γ=1别名及_key映射计对；A017的NVP(γ=0)没有现有匹配别名，按当前契约计错。E013返回45行混杂数据，E018两行中存在未匹配材料，不能挑行美化。
预算边界：本批49次usage全部已知，公开价估算1.68946元；平台累计与本批实际账单仍unknown。历史750元规划预留非实测消费，规划未越800不等于已取得账单认证。
需决策：若要解除此项，需另行授权修复组件JSON契约/显式null判断、数组条件与来源绑定，并确定后续独立开发评价及别名核对口径；冻结题库与本次结果不回改、不择优重跑。平台账单如用于论文实际费用或全局实际累计，须与真实账单对账。本批完成即停，不进入批次6。

处理结果追加（2026-12-18，AI-R4-002）：用户已授权的四项修复及一次真实dev29证据收齐，本条在此范围结案，结论为采纳修复、保留原始及下降结果并写理由、排除组件质量认证主张。历史正文和旧AI-R4-001证据不改。
JSON数组/非法格式明确记invalid_output，显式null独立识别，逻辑至多2次且逐请求记用量；mentions按字符串数组写Cypher；gold公式仅用于source_record_ids限定的评分，旧结果仅A017错→对（10→11/26，0API）。运行前freeze记录全部SHA，原dev/test/gold/图谱/.env/旧R4/audit/r2b-batch5均由fix_guard绑定。
新一轮29题实际结果：ok7/unanswerable5/invalid_output17/rejected0/error0；可执行7/29，正确3/26（机理3题不适用），没有因下降重跑。47请求真实用量全知、估价1.64760元，旧R4另1.68946，平台账单unknown。35响应仍为数组，格式遵循和科学结果质量不能据本次改动认证；本条结案只表明授权四项与单轮验证完成，不代表达到质量门。后续改进不属于本次授权，不继续扩围或自动进入批次6。
依据新增：outputs/eval/r4/fix-20261218/{text2cypher_dev_execution.json,text2cypher_dev_execution.md,text2cypher_execution_freeze.json,fix_guard.json,old_result_rescore.json,comparison_with_AI-R4-001.csv,verification.json}；脚本与运行方式登记AI-R4-002。剩余待决项数21→20；平台实际账单未知仍如实披露，不替代对账认证。


## OQ-R4-002 — C1未恢复后的提示词/重试、契约层与模型随机性证据缺口（AI-R4-003）

结论：保留原值并写理由。用户预注册C1恢复AI-R4-001提示词及默认重试，保留AI-R4-002契约和评分；单轮dev29实际ok=10/29、correct=7/26，未同时达到ok≥15与correct≥8。全部失败与状态原样留存，不重跑、不追加prompt改动；排除“已恢复”和“已证明根因”的主张。

证据边界：prompt已与001同SHA，call_json默认JSON重试恢复；契约层仍将非法输出归为invalid_output。本轮同时改变提示词和重试，且仅一次开发集执行；无法区分提示词/重试改动、契约层及模型随机性各自影响。不能据此把某一个因素确定为下降根因。

依据：outputs/eval/r4/fix2-20261218/text2cypher_execution_freeze.json、text2cypher_dev_execution.json、comparison_with_AI-R4-001_and_002.csv、questions/、usage/；旧001/002原证据只读保留。审核方式=AI辅助审核，登记编号AI-R4-003，quality_certified=false、plan_acceptance_claimed=false。

需要用户决策：后续是否授权新的独立诊断设计；本轮不开展、不等待、不进入批次6。剩余待决项数20→21。


处理结果追加（2026-12-18，AI-R4-004）：保留原值并写理由。C1固定配置五轮重复采样的观察结果为：完整轮5/5，执行题次145/145；round-01 ok=15/29、correct=6/26；round-02 ok=13/29、correct=10/26；round-03 ok=13/29、correct=6/26；round-04 ok=14/29、correct=7/26；round-05 ok=14/29、correct=7/26。ok计数均值=13.8、样本SD=0.8366600265340756、范围=13–15；correct计数均值=7.2、样本SD=1.6431676725154984、范围=6–10。5轮ok范围未同时覆盖AI-R4-001的18/29与AI-R4-002的7/29；如实保留，不作额外因果结论。仅n=5描述性统计，不能证明根因，OQ-R4-002未撤。
范围对照只依预注册口径如实记录，不把波动归因于任何单一因素；没有改变prompt、契约或评分。依据：outputs/eval/r4/repeat-20261218/repeat_summary.{json,md}及各round-XX/summary.json、questions/、usage/。本条未撤，剩余待决21；完成即停，不进入批次6。


## OQ-R6-001 — 干净环境构建依赖下载被网络阻断（AI-R6-001）

结论：保留原值并写理由。保留本轮安装及验证失败，不降低依赖约束、不修改代码、不借用旧环境测试结果；排除本机干净环境已验收主张。
依据：outputs/eval/r6-20261218/clean_env_install.log、install_status.json及clean_env_versions.txt。独立conda环境sib-rag-clean-20261218创建成功，Python3.11.18、pip26.2.2；按README运行python -m pip install -e '.[dev,research]'，pypi.org:443连接超时，5次默认重试后构建依赖setuptools>=72下载失败，pip返回1。日志中的No matching distribution来自不可达索引，不能据此判断包版本不存在。
处理：仍以新环境实际执行make lint与python -m pytest -q，分别因No module named ruff/pytest返回2/1；检查器/测试未实际加载，无通过统计。原始sib-rag-py311环境不动，本轮模型API=0、GPU=0、模型费用0。
后续决策范围：恢复该机包仓库网络，或另行指定可访问且不改变依赖约束的包源/完整离线wheel来源后，方可另批继续安装验收。本步不改变网络配置或依赖基线，继续文档核对并停止于第一步。

处理结果追加（2026-12-18，AI-R6-002）：采纳。沿用sib-rag-clean-20261218、原包源、原约束与原命令 python -m pip install -e '.[dev,research]'，首次重试rc=0，耗时448.9秒；网络下载阻断在本次实测范围内解除，本条原失败日志保留不改。lint rc=0，pytest rc=1，原始统计“1 failed, 3142 passed, 6 skipped, 4 warnings in 112.18s (0:01:52)”。安装恢复不等于全量测试通过；新发现的GraphML后端差异另见OQ-R6-003。依据：outputs/eval/r6-20261218/clean_env_install_retry.log、clean_env_versions_retry.txt、clean_checks_retry_status.json。

## OQ-R6-002 — reproduce入口写入范围与第一步只读/R7边界冲突（AI-R6-001）

结论：保留原值并写理由。保留原入口及受保护运行的实际失败；排除复现完成和preview主张，不擅改脚本、数据或历史状态，不开展R7数据准备。
依据：Makefile的reproduce与scripts/run_research_night.py的save_state/main；outputs/eval/r6-20261218/clean_env_reproduce.log、clean_env_reproduce_status.json及reproduce_readonly.sb。已冻结快照为outputs/overnight/20261213-182815-249867-r6-ledger-isolated/lora_data/input_snapshot.jsonl，sha256=720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a（1934篇）；新NIGHT_OUT=outputs/overnight/r6-clean-20261218-ai-r6-001。
处理：以新环境真实执行未修改make reproduce，子进程树禁止联网，项目内仅允许写新NIGHT_OUT。首次save_state写既有outputs/overnight/latest.json即被文件保护拒绝，PermissionError，make返回2、底层Error1，完成阶段0、preview=false；不能把make的通用错误码2冒充部分覆盖preview。未到达建图、LoRA候选/来源审计或CPU模型阶段。即使网络安装恢复，原入口仍会写data/kg/、四份历史状态块及R7候选，NIGHT_OUT不隔离这些副作用。README已明确该真实行为和冻结快照路径。
后续决策范围：第二步需明确允许的隔离工作副本/入口改造范围，以及R7准备是否获准；本步不改生产入口或解除文件保护。远端CI仍not_run（10.12.1.182不可达），未创建v1.0-thesis。

处理结果追加（2026-12-18，AI-R6-002）：采纳。用户授权APFS副本/Users/houdengke/Downloads/develop/sib_ckg_r6-repro-20261218，其中执行原make reproduce返回0、非preview、完成9/9阶段；原仓写入与全部网络被外部规则拒绝。冻结1934篇快照原字节保留（sha720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a），49个只读来源链接保留原始manifest绝对身份，APFS输入副本另存未丢弃，代码/评分未改。新图、latest、状态块、候选数据与来源审计、CPU属性模型和资产均留副本，只有日志/状态/摘要拷回本轮证据目录。来源审计technical_pass=True；R7仅候选准备，quality_certified=false、training_authorized=false、GPU=0。本条写入边界冲突按授权隔离方案解除，不授权原仓裸跑或训练；第一步失败证据不改。依据：outputs/eval/r6-20261218/reproduce_isolated_status.json、isolated_reproduce_logs/、clone_source_path_bindings.json、reproduce_isolated.sb。


## OQ-R6-003 — 声明依赖下GraphML标量CR往返不保真（AI-R6-002）

结论：保留原值并写理由。保留真实全量pytest失败，不修改生产代码、测试、依赖声明或临时补装未声明lxml来绕过；排除干净环境验收通过主张，按前置门不创建本地commit、不push、不运行CI、不打tag。
依据：outputs/eval/r6-20261218/clean_env_test_retry.log、graphml_failure_diagnostic.json、graphml_environment_comparison.json和graphml_failed_test_fixture/。全量失败仅tests/infrastructure/graph/test_kg_v2.py::test_graphml_replaces_xml_illegal_controls_but_preserves_raw_jsonl_and_non_bmp。节点JSON嵌套与非法控制符检查通过，标量边quote末尾预期codepoint[9,10,13]，读回[9,10,10]；即CR被标准XML读取归一为LF，非BMP保留。独立合成标量探针显示同为NetworkX3.6.1：clean环境无lxml，写原始CR后读回LF；旧环境含lxml6.1.3，写CR字符实体并保真。本次仅只读失败产物与合成探针，没有重跑pytest、安装lxml或修改旧环境。
处理：原JSONL原值未改，副本reproduce的退出码与阶段状态另行如实记录；即使返回0也不替代失败的引文保真门。安装和lint成功不代表完整clean gate通过。
需决策：另批授权将保真XML后端纳入声明依赖，或修复通用GraphML序列化路径；不得靠放宽测试、静默改变证据原文或冒称与旧环境一致。当前按授权边界停止，未选定修复方案。

处理结果追加（2026-12-18，AI-R6-003）：采纳。用户授权将lxml>=6.1,<7写入pyproject.toml正式dependencies并同步requirements.txt；干净环境sib-rag-clean-20261218按原pip命令复装rc=0，实际lxml=6.2.1（满足约束，未钉死旧环境6.1.3），make lint rc=0，全量软件pytest rc=0，原始统计“3143 passed, 6 skipped, 4 warnings in 81.96s (0:01:21)”。原GraphML CR往返测试通过；生产代码、测试与证据原文未改，未改旧环境。OQ-R6-003按声明依赖方案结案，待决22→21；原失败与诊断证据保留。复现沿用AI-R6-002副本rc=0/非preview/9阶段证据，本步未重跑reproduce、R2/R5 test或任何模型。API=0、GPU=0、模型费用0。依据：outputs/eval/r6-20261218/clean_env_install_step3.log、clean_env_versions_step3.txt、clean_env_lint_step3.log、clean_env_test_step3.log；本地提交身份与完整性核验见local_commit_status_step3.json和verification_step3.json，未push/远端CI/tag。
