# AI-R6-002 文档差异（相对第二步开工快照）

--- before/README.md
+++ after/README.md
@@ -790,3 +790,12 @@
 
 论文报数必须同时给“含107条歧义集合”和“排除107条歧义集合”两套，作为敏感性区间，不得只报有利的一套。107是问题ID数，其中92条在当前表内，另15条本已排除；故测量分母为616/524，不能误算成616−107。各实验须按来源ID绑定报告实际命中行数或题数；剔除会缩小分母，指标偏差方向不确定。详见版本内 R0-FREEZE.md、sensitivity_membership.csv 和 decisions.csv。
 
+
+
+### 2026-12-18 R6第二步本机验收（AI-R6-002）
+
+沿用独立环境 /opt/anaconda3/envs/sib-rag-clean-20261218，不换源、不降低依赖约束；安装rc=0，lint rc=0，pytest rc=1，原始统计：1 failed, 3142 passed, 6 skipped, 4 warnings in 112.18s (0:01:52)。
+APFS副本 /Users/houdengke/Downloads/develop/sib_ckg_r6-repro-20261218 内运行原make reproduce，rc=0，preview=False，完成9/9阶段；未在原仓运行。固定快照仍读原仓绝对路径，49个只读输入链接保持冻结manifest身份；外部规则禁止回写原仓及复现联网。
+当前质量门为 outputs/eval/r6-20261218/quality_gates_step2.json；第一步quality_gates.json、verification.*、delivery_manifest.json冻结不覆盖，第二步用_step2后缀。
+GraphML标量引文CR往返的clean环境失败详见OQ-R6-003：声明依赖无lxml时读回LF；旧环境lxml6.1.3保留CR。此步未补装/改代码绕过，未达到全量测试门不提交。缓存复现退出0也不能替代该保真测试。
+候选数据与CPU属性模型复现不是GPU/LoRA训练；训练仍未授权。push、远端CI与v1.0-thesis均未执行，需后续明确确认。
--- before/docs/HANDOFF_CODEX.md
+++ after/docs/HANDOFF_CODEX.md
@@ -1,7 +1,7 @@
 # 当前交接与夜间执行入口
 日期：2026-12-18
-当前批次：6（第一步）（AI-R6-001 全新环境安装与文档一致性；远端 CI 待连通）
-剩余待决项数：23（新增OQ-R6-001/002；本步收尾，不进入第二步）
+当前批次：6（第二步）（AI-R6-002 干净环境重试与独立副本复现；push/远端CI待确认）
+剩余待决项数：22（按实测更新OQ；完成即停，未push/CI/tag）
 
 ## 2026-12-15 当前入口：617测量/112材料工作版（AI-R0-007）
 
--- before/docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md
+++ after/docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md
@@ -1,7 +1,7 @@
 # 系统补强计划 v2：可验证抽取 × 可溯源知识图谱 × 工具增强智能体
 日期：2026-12-18
-当前批次：6（第一步）（AI-R6-001 全新环境安装与文档一致性；远端 CI 待连通）
-剩余待决项数：23（新增OQ-R6-001/002；本步收尾，不进入第二步）
+当前批次：6（第二步）（AI-R6-002 干净环境重试与独立副本复现；push/远端CI待确认）
+剩余待决项数：22（按实测更新OQ；完成即停，未push/CI/tag）
 
 ## 2026-12-15 R0首个整合工作版与19项裁决完成（AI-R0-007）
 
--- before/docs/thesis_planning/2026-12-15-ai-assisted-review-register.md
+++ after/docs/thesis_planning/2026-12-15-ai-assisted-review-register.md
@@ -419,3 +419,13 @@
 质量门：quality_gates.json记录conda创建pass、完整安装/lint/pytest/reproduce为fail、文档一致性pass、remote_CI=not_run（10.12.1.182不可达）、tag状态not_created、R7状态not_started；clean_environment_acceptance=fail，quality_certified=false。新增OQ-R6-001网络安装与OQ-R6-002复现写入边界，待决21→23；原OQ不改。HANDOFF/计划仅状态三行变更，历史段落冻结。
 
 费用与产物：本步模型API=0、GPU=0、模型费用0，历史供应商账单仍unknown，未将未知记0。numbers.csv不动；numbers_detail.csv仅追加本步3行，来源quality_gates.json，前缀与指针见ledger_provenance.json。新产物在outputs/eval/r6-20261218/；仅受保护reproduce状态在outputs/overnight/r6-clean-20261218-ai-r6-001/status.json。复核命令：/opt/anaconda3/bin/python outputs/eval/r6-20261218/verify_r6_step1.py；逐项检查.env、数据/生产代码/旧R4/R5/audit、旧环境不变、无新usage、日志返回码、允许文档差异、账本仅追加与无tag。未运行远端CI/benchmark test/R5/第二步，未调用付费模型。
+
+
+## AI-R6-002 — 干净环境安装重试与APFS独立副本复现（2026-12-18）
+
+结论：采纳真实安装/隔离复现证据，保留测试失败并写理由，排除未达门的通过与质量认证主张。review_method=AI辅助审核，review_entry=AI-R6-002；不是人工标注。原生产代码/数据/评分/题库/图谱/.env不改，第一步所有文件冻结，新的同名验收文件统一_step2后缀。完成即停，push/远端CI/tag未执行。
+安装：同一sib-rag-clean-20261218环境，原源、原约束、原pip install -e '.[dev,research]'命令；尝试1次，rc=0，耗时448.9秒。make lint rc=0，全量软件pytest rc=1；原始统计“1 failed, 3142 passed, 6 skipped, 4 warnings in 112.18s (0:01:52)”。关键版本和完整freeze随日志保留，未修改旧sib-rag-py311环境。GraphML边标量CR往返失败、clean缺lxml与旧环境lxml6.1.3的合成探针对照另登记OQ-R6-003；不补装不改代码绕过，不重跑测试挑结果。
+隔离：cp -cR创建/Users/houdengke/Downloads/develop/sib_ckg_r6-repro-20261218；其中原make reproduce使用原仓冻结1934篇快照sha720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a及新NIGHT_OUT。49个只读来源链接保留冻结source_manifest绝对身份，APFS输入副本另存；原editable安装未改，clone cwd/脚本PROJECT_ROOT/sys.path优先加载副本backend。生产代码逐字同SHA；外部规则拒绝写原仓、两侧audit及全部网络。新的图、状态块、LoRA候选/来源审计、4组CPU属性模型和资产全部留副本，仅拷回status、阶段日志和摘要。
+实际复现rc=0、status=completed_offline_jobs、preview=False、完成9/9阶段；来源审计technical_pass=True，计数={"source_batches": 7433, "train_examples": 2268, "material_targets_source_located_claim_unassessed": 5051, "measurement_targets_value_grounded_semantics_unassessed": 10851, "native_empty_targets": 57, "val_examples": 102}。R7只有候选准备/出处完整性核对，不是材料学认证或训练批准；quality_certified=false、training_authorized=false。模型API=0、GPU=0、模型费用=0；旧账单仍unknown，不将未知记0。R2/R5 test未重跑。
+验收前置：仅安装/lint/pytest与reproduce全过才允许本地commit；否则不提交。现态详见quality_gates_step2.json；第一步失败保留。OQ-R6-001/002按本步证据追加处理，新缺口OQ-R6-003另记，待决22；HANDOFF/计划只改状态三行。numbers.csv不变，numbers_detail.csv仅追加本轮可回溯数字和0模型调用费用，来源SHA/指针见ledger_provenance_step2.json。
+产物：outputs/eval/r6-20261218/的clean_env_install_retry.log、clean_env_versions_retry.txt、clean_env_freeze_retry.txt、clean_env_lint_retry.log、clean_env_test_retry.log、clone_creation_status.json、clone_source_path_bindings.json、reproduce_isolated.log、reproduce_isolated_status.json、isolated_reproduce_logs/、step2_guard.json、verify_r6_step2.py、verification_step2.*、delivery_manifest_step2.json。只读校验：/opt/anaconda3/bin/python outputs/eval/r6-20261218/verify_r6_step2.py。
--- before/docs/thesis_planning/OPEN_QUESTIONS.md
+++ after/docs/thesis_planning/OPEN_QUESTIONS.md
@@ -841,9 +841,21 @@
 处理：仍以新环境实际执行make lint与python -m pytest -q，分别因No module named ruff/pytest返回2/1；检查器/测试未实际加载，无通过统计。原始sib-rag-py311环境不动，本轮模型API=0、GPU=0、模型费用0。
 后续决策范围：恢复该机包仓库网络，或另行指定可访问且不改变依赖约束的包源/完整离线wheel来源后，方可另批继续安装验收。本步不改变网络配置或依赖基线，继续文档核对并停止于第一步。
 
+处理结果追加（2026-12-18，AI-R6-002）：采纳。沿用sib-rag-clean-20261218、原包源、原约束与原命令 python -m pip install -e '.[dev,research]'，首次重试rc=0，耗时448.9秒；网络下载阻断在本次实测范围内解除，本条原失败日志保留不改。lint rc=0，pytest rc=1，原始统计“1 failed, 3142 passed, 6 skipped, 4 warnings in 112.18s (0:01:52)”。安装恢复不等于全量测试通过；新发现的GraphML后端差异另见OQ-R6-003。依据：outputs/eval/r6-20261218/clean_env_install_retry.log、clean_env_versions_retry.txt、clean_checks_retry_status.json。
+
 ## OQ-R6-002 — reproduce入口写入范围与第一步只读/R7边界冲突（AI-R6-001）
 
 结论：保留原值并写理由。保留原入口及受保护运行的实际失败；排除复现完成和preview主张，不擅改脚本、数据或历史状态，不开展R7数据准备。
 依据：Makefile的reproduce与scripts/run_research_night.py的save_state/main；outputs/eval/r6-20261218/clean_env_reproduce.log、clean_env_reproduce_status.json及reproduce_readonly.sb。已冻结快照为outputs/overnight/20261213-182815-249867-r6-ledger-isolated/lora_data/input_snapshot.jsonl，sha256=720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a（1934篇）；新NIGHT_OUT=outputs/overnight/r6-clean-20261218-ai-r6-001。
 处理：以新环境真实执行未修改make reproduce，子进程树禁止联网，项目内仅允许写新NIGHT_OUT。首次save_state写既有outputs/overnight/latest.json即被文件保护拒绝，PermissionError，make返回2、底层Error1，完成阶段0、preview=false；不能把make的通用错误码2冒充部分覆盖preview。未到达建图、LoRA候选/来源审计或CPU模型阶段。即使网络安装恢复，原入口仍会写data/kg/、四份历史状态块及R7候选，NIGHT_OUT不隔离这些副作用。README已明确该真实行为和冻结快照路径。
 后续决策范围：第二步需明确允许的隔离工作副本/入口改造范围，以及R7准备是否获准；本步不改生产入口或解除文件保护。远端CI仍not_run（10.12.1.182不可达），未创建v1.0-thesis。
+
+处理结果追加（2026-12-18，AI-R6-002）：采纳。用户授权APFS副本/Users/houdengke/Downloads/develop/sib_ckg_r6-repro-20261218，其中执行原make reproduce返回0、非preview、完成9/9阶段；原仓写入与全部网络被外部规则拒绝。冻结1934篇快照原字节保留（sha720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a），49个只读来源链接保留原始manifest绝对身份，APFS输入副本另存未丢弃，代码/评分未改。新图、latest、状态块、候选数据与来源审计、CPU属性模型和资产均留副本，只有日志/状态/摘要拷回本轮证据目录。来源审计technical_pass=True；R7仅候选准备，quality_certified=false、training_authorized=false、GPU=0。本条写入边界冲突按授权隔离方案解除，不授权原仓裸跑或训练；第一步失败证据不改。依据：outputs/eval/r6-20261218/reproduce_isolated_status.json、isolated_reproduce_logs/、clone_source_path_bindings.json、reproduce_isolated.sb。
+
+
+## OQ-R6-003 — 声明依赖下GraphML标量CR往返不保真（AI-R6-002）
+
+结论：保留原值并写理由。保留真实全量pytest失败，不修改生产代码、测试、依赖声明或临时补装未声明lxml来绕过；排除干净环境验收通过主张，按前置门不创建本地commit、不push、不运行CI、不打tag。
+依据：outputs/eval/r6-20261218/clean_env_test_retry.log、graphml_failure_diagnostic.json、graphml_environment_comparison.json和graphml_failed_test_fixture/。全量失败仅tests/infrastructure/graph/test_kg_v2.py::test_graphml_replaces_xml_illegal_controls_but_preserves_raw_jsonl_and_non_bmp。节点JSON嵌套与非法控制符检查通过，标量边quote末尾预期codepoint[9,10,13]，读回[9,10,10]；即CR被标准XML读取归一为LF，非BMP保留。独立合成标量探针显示同为NetworkX3.6.1：clean环境无lxml，写原始CR后读回LF；旧环境含lxml6.1.3，写CR字符实体并保真。本次仅只读失败产物与合成探针，没有重跑pytest、安装lxml或修改旧环境。
+处理：原JSONL原值未改，副本reproduce的退出码与阶段状态另行如实记录；即使返回0也不替代失败的引文保真门。安装和lint成功不代表完整clean gate通过。
+需决策：另批授权将保真XML后端纳入声明依赖，或修复通用GraphML序列化路径；不得靠放宽测试、静默改变证据原文或冒称与旧环境一致。当前按授权边界停止，未选定修复方案。
