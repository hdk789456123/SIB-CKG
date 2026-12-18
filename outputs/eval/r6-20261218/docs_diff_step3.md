# AI-R6-003：仅本步差异

依赖声明新增2行，生产代码/测试/数据本步0改；登记表与OQ仅追加，计划/HANDOFF只更新顶部三行。

```diff
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -47,6 +47,7 @@
   "PyMySQL>=1.1.2,<2.0.0",
   # ── 知识图谱 ──────────────────────────────────────────────
   "networkx>=3.6.1,<4.0",
+  "lxml>=6.1,<7",
   # ── RAGAS 评测 ─────────────────────────────────────────────
   "ragas>=0.4.3,<0.5",
   "datasets>=4.8.4,<4.9",
```

```diff
--- a/requirements.txt
+++ b/requirements.txt
@@ -62,6 +62,7 @@
 #  知识图谱（GraphRAG 社区发现 + D3.js 导出）
 # ────────────────────────────────────────────────
 networkx>=3.6.1,<4.0
+lxml>=6.1,<7
 
 # ────────────────────────────────────────────────
 #  RAGAS 评测
```

```diff
--- a/docs/HANDOFF_CODEX.md
+++ b/docs/HANDOFF_CODEX.md
@@ -1,7 +1,7 @@
 # 当前交接与夜间执行入口
 日期：2026-12-18
-当前批次：6（第二步）（AI-R6-002 干净环境重试与独立副本复现；push/远端CI待确认）
-剩余待决项数：22（按实测更新OQ；完成即停，未push/CI/tag）
+当前批次：6（第三步）（AI-R6-003 声明lxml依赖与干净环境复测；仅本地提交，不push/CI/tag）
+剩余待决项数：21（OQ-R6-003按实测结案；完成即停）
 
 ## 2026-12-15 当前入口：617测量/112材料工作版（AI-R0-007）
 
```

```diff
--- a/docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md
+++ b/docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md
@@ -1,7 +1,7 @@
 # 系统补强计划 v2：可验证抽取 × 可溯源知识图谱 × 工具增强智能体
 日期：2026-12-18
-当前批次：6（第二步）（AI-R6-002 干净环境重试与独立副本复现；push/远端CI待确认）
-剩余待决项数：22（按实测更新OQ；完成即停，未push/CI/tag）
+当前批次：6（第三步）（AI-R6-003 声明lxml依赖与干净环境复测；仅本地提交，不push/CI/tag）
+剩余待决项数：21（OQ-R6-003按实测结案；完成即停）
 
 ## 2026-12-15 R0首个整合工作版与19项裁决完成（AI-R0-007）
 
```

```diff
--- a/docs/thesis_planning/2026-12-15-ai-assisted-review-register.md
+++ b/docs/thesis_planning/2026-12-15-ai-assisted-review-register.md
@@ -429,3 +429,12 @@
 实际复现rc=0、status=completed_offline_jobs、preview=False、完成9/9阶段；来源审计technical_pass=True，计数={"source_batches": 7433, "train_examples": 2268, "material_targets_source_located_claim_unassessed": 5051, "measurement_targets_value_grounded_semantics_unassessed": 10851, "native_empty_targets": 57, "val_examples": 102}。R7只有候选准备/出处完整性核对，不是材料学认证或训练批准；quality_certified=false、training_authorized=false。模型API=0、GPU=0、模型费用=0；旧账单仍unknown，不将未知记0。R2/R5 test未重跑。
 验收前置：仅安装/lint/pytest与reproduce全过才允许本地commit；否则不提交。现态详见quality_gates_step2.json；第一步失败保留。OQ-R6-001/002按本步证据追加处理，新缺口OQ-R6-003另记，待决22；HANDOFF/计划只改状态三行。numbers.csv不变，numbers_detail.csv仅追加本轮可回溯数字和0模型调用费用，来源SHA/指针见ledger_provenance_step2.json。
 产物：outputs/eval/r6-20261218/的clean_env_install_retry.log、clean_env_versions_retry.txt、clean_env_freeze_retry.txt、clean_env_lint_retry.log、clean_env_test_retry.log、clone_creation_status.json、clone_source_path_bindings.json、reproduce_isolated.log、reproduce_isolated_status.json、isolated_reproduce_logs/、step2_guard.json、verify_r6_step2.py、verification_step2.*、delivery_manifest_step2.json。只读校验：/opt/anaconda3/bin/python outputs/eval/r6-20261218/verify_r6_step2.py。
+
+
+## AI-R6-003 — 声明GraphML保真依赖、干净环境复测与本地提交（2026-12-18）
+
+结论：采纳。review_method=AI辅助审核，review_entry=AI-R6-003；不是人工标注。仅pyproject.toml正式dependencies在networkx旁增加lxml>=6.1,<7，requirements.txt同步一行；没有修改生产代码、测试、数据、评分、图谱、题面或.env。此前第一/二步82个R6文件冻结不覆盖。
+方法与实测：沿用sib-rag-clean-20261218，执行原命令 pip install -e '.[dev,research]'，install rc=0；实际lxml=6.2.1，属于授权范围，不宣称与旧环境6.1.3版本完全相同。make lint rc=0；全量软件pytest rc=0，原始统计“3143 passed, 6 skipped, 4 warnings in 81.96s (0:01:21)”，原GraphML标量CR测试通过；未改sib-rag-py311。准确命令见clean_env_status_step3.json。
+复现：只引用AI-R6-002的reproduce_isolated_status.json（rc=0、非preview、9/9阶段）；本步未重跑make reproduce、R2/R5 test或任何评测组。R7仍candidate-only，quality_certified=false、training_authorized=false，无GPU/LoRA训练。模型API=0、GPU=0、模型费用0；历史未知供应商账单仍unknown。
+登记与限制：OQ-R6-003末尾追加结案结果，待决22→21；HANDOFF/计划仅顶部状态三行更新，README/DATA_CARD/PROMPT_CARD本步不改。numbers.csv不动，numbers_detail.csv仅追加可追溯数字，指针与前后SHA见ledger_provenance_step3.json。只有install/lint/pytest三门全过才提交本步与此前未提交的变更；凭据扫描、提交哈希/统计/本地缓存待推送列表见local_commit_status_step3.json。远端CI=not_run、tag=not_created；未push，完成即停。
+产物：outputs/eval/r6-20261218/*step3*；只读复核命令 /opt/anaconda3/envs/sib-rag-clean-20261218/bin/python outputs/eval/r6-20261218/verify_r6_step3.py。证据完整性不等于全部科学质量门认证。
```

```diff
--- a/docs/thesis_planning/OPEN_QUESTIONS.md
+++ b/docs/thesis_planning/OPEN_QUESTIONS.md
@@ -859,3 +859,5 @@
 依据：outputs/eval/r6-20261218/clean_env_test_retry.log、graphml_failure_diagnostic.json、graphml_environment_comparison.json和graphml_failed_test_fixture/。全量失败仅tests/infrastructure/graph/test_kg_v2.py::test_graphml_replaces_xml_illegal_controls_but_preserves_raw_jsonl_and_non_bmp。节点JSON嵌套与非法控制符检查通过，标量边quote末尾预期codepoint[9,10,13]，读回[9,10,10]；即CR被标准XML读取归一为LF，非BMP保留。独立合成标量探针显示同为NetworkX3.6.1：clean环境无lxml，写原始CR后读回LF；旧环境含lxml6.1.3，写CR字符实体并保真。本次仅只读失败产物与合成探针，没有重跑pytest、安装lxml或修改旧环境。
 处理：原JSONL原值未改，副本reproduce的退出码与阶段状态另行如实记录；即使返回0也不替代失败的引文保真门。安装和lint成功不代表完整clean gate通过。
 需决策：另批授权将保真XML后端纳入声明依赖，或修复通用GraphML序列化路径；不得靠放宽测试、静默改变证据原文或冒称与旧环境一致。当前按授权边界停止，未选定修复方案。
+
+处理结果追加（2026-12-18，AI-R6-003）：采纳。用户授权将lxml>=6.1,<7写入pyproject.toml正式dependencies并同步requirements.txt；干净环境sib-rag-clean-20261218按原pip命令复装rc=0，实际lxml=6.2.1（满足约束，未钉死旧环境6.1.3），make lint rc=0，全量软件pytest rc=0，原始统计“3143 passed, 6 skipped, 4 warnings in 81.96s (0:01:21)”。原GraphML CR往返测试通过；生产代码、测试与证据原文未改，未改旧环境。OQ-R6-003按声明依赖方案结案，待决22→21；原失败与诊断证据保留。复现沿用AI-R6-002副本rc=0/非preview/9阶段证据，本步未重跑reproduce、R2/R5 test或任何模型。API=0、GPU=0、模型费用0。依据：outputs/eval/r6-20261218/clean_env_install_step3.log、clean_env_versions_step3.txt、clean_env_lint_step3.log、clean_env_test_step3.log；本地提交身份与完整性核验见local_commit_status_step3.json和verification_step3.json，未push/远端CI/tag。
```

