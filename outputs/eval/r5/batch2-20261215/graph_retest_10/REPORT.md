① 做了什么：采纳单记录参数模板、256-token无thinking查询改写和dev19隔离；保留图原值，排除本轮作为图门通过或正式QA。
② 命令与原始输出：
`/opt/anaconda3/envs/sib-rag-py311/bin/python -u scripts/run_r5_graph_retest.py` → 退出0；run_manifest原文：`"status": "completed_with_operational_errors"`。
`/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/summarize_r5_graph_retest.py`：
`graph_unique_bound_rows=A007:1, A013:0, B004:0, B013:0, C001:0, C002:0, D001:0, D002:0, E012:0, E013:0`
`quantitative_accuracy=3/8=0.3750; numeric_record_accuracy=0/2`
`per_question_public_list_estimate_CNY=0.10272734000000001; total_public_list_estimate_CNY=1.0272734000000001; vendor_invoice=unknown`
`graph_acceptance=False; full_run_authorized=false; unknown_usage=0; degraded_questions=2`
`audit_directories=84; audit_files_unchanged=7873; previous_eval_files_unchanged=341; env_unchanged=1`
`LANGCHAIN_TRACING_V2=false LANGSMITH_TRACING=false make test`：`TEST_PYTHON=/opt/anaconda3/bin/python (3.13.5)`；`2995 passed, 14 skipped, 7 warnings in 86.09s (0:01:26)`。
`/opt/anaconda3/envs/sib-rag-py311/bin/python -m pytest -q`（5个相关测试文件，见targeted_py311.log）：`100 passed in 3.33s`。
`make lint PY=/opt/anaconda3/envs/sib-rag-py311/bin/python`：`All checks passed!`；基础环境`make lint`原文`Found 9 errors.`（旧Ruff的9个UP038，原文件未改，日志保留）。
③ 文件：backend/infrastructure/tools/{query_templates.py,graph_tool.py,factory.py}；backend/infrastructure/eval/graph_query_binding.py；backend/workflows/research/nodes/rewrite.py；4个测试文件。
脚本：scripts/{check_r5_graph_lookup.py,run_r5_graph_retest.py,summarize_r5_graph_retest.py}；派生题库：data/benchmark/v2/dev_ablation_19.{jsonl,item_review.json,review.json,provenance.json}。
记录：本目录原始run/、judge_responses/、per_call.csv、per_question.csv、summary.json、graph_binding_smoke.json、RUN_DISPOSITION.json及日志；../execution_protocol_v3.json；outputs/thesis/numbers{,_detail}.csv。
文档：docs/thesis_planning/{2026-12-15-r5-evaluation-design-v2.md,OPEN_QUESTIONS.md,2026-12-15-ai-assisted-review-register.md}；HANDOFF/计划/状态文档只更新原三行，历史不变。
④ 与上一版差异：调用42→33（−9），token163013→119833（−43180），定量成功2/8→3/8，严格数值记录0/2→0/2；图返回唯一行0→1，但90目标命中仍0。
查询改写输出16734→314 token（4次，均值78.5），本轮2题重复改写降级，原样保留；dev29→19，排除A007/A013/B004/B013/C001/C002/D001/D002/E012/E013，计划736→646，未执行。
Git相对4313d22：100文件，新增10656行/删除20行（含真实JSON/日志）；其中AI辅助源码及测试新增508行/删除5行，登记AI-R5-004。原始日志空白保持，代码/文档/数据的diff --check为0。
⑤ 没做完：A007返回45/50圈而非90起始容量；A013窗口null，P089温度及部分窗口null；B004另有限定返回0.1C的序列语义未被固定模板支持。绑定核验不等于目标命中或科学认证。未用gold/题目参数补值。
未运行：正式test95、dev19消融、R2 test重跑、GPU/微调；未知账单未记0。图门未达标，不因费用降低而放量。
⑥ 需要用户决策：OQ-R5-001（图输入版本/全语料修复范围）、OQ-R5-002（完整条件的来源继承证据）；本轮三态处置已给，不为此新建审核包。全量仍须图门验收后另行授权，预算上限¥139不变。
