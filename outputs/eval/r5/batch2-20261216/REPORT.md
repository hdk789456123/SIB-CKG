① 做了什么
按用户批准的本批总上限¥300完成剩余dev171题次；现646/646、14/14组均为首次执行，批次2执行验收收尾，停止于本批。
② 命令 + 原始输出关键行
`/opt/anaconda3/envs/sib-rag-py311/bin/python -u scripts/resume_r5_dev.py --execute`
`"formal_status": "completed", "groups": 14, "model_calls": 1699, "completed_questions": 646, "remaining_questions": 0`
`/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/report_r5_formal.py --batch-dir outputs/eval/r5/batch2-20261216`
`formal_groups=14/14; question_executions=646/646; status=completed`
`tables=main_results.csv,ablation_results.csv,cost_latency.csv; paired_contrasts=24/24; Holm_families=4,8`
`/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/verify_r5_formal_results.py`
`bound_results=646; run_artifacts_sha_ok=3902; previous_475_unchanged=True`
`paired_contrasts=24/24; McNemar_Holm_bootstrap_recount=matched; paired_bootstrap_iterations=10000`
`AI_review_cases=99; unique_questions=66; score_changes=0; new_model_calls=0`
`make test`：`TEST_PYTHON=/opt/anaconda3/bin/python (3.13.5)`；`3059 passed, 14 skipped, 6 warnings in 82.99s (0:01:22)`。
新入口、验收脚本、报告与测试专项Ruff：`All checks passed!`；此后只运行离线验收和更新产物，未重复全量测试。
③ 新增/修改文件路径
scripts/resume_r5_dev.py、verify_r5_formal_results.py、report_r5_formal.py；tests/infrastructure/eval/test_r5_dev_resume.py。
本目录：dev_authorization_300_20261217.json、dev_resume_inputs_20261217.json、pre_dev_resume_status_20261217.json、dev_resume_preflight_20261217.json、9个dev运行目录、三表、paired_statistics.csv、per_call.csv、unknown_usage_final.csv、dev_final_verification.json及原始日志。
错误分析新增error_analysis_dev_{reference,s0,variants,final}_ai.jsonl并合并99条；OPEN_QUESTIONS、AI登记更新，计划/HANDOFF仅顶部状态三行更新。
④ 与上一版的差异计数
新增171题次、584次调用、17条AI辅助分析；原475题次2628文件和main_results.csv字节不变。36保护文件、7873审计文件/642目录不变；题面/rubric/gold/.env修改0，test重跑0。
三表为10/16/28行；test95/78（质量92/75）、dev19/18（质量18/17）双口径均报告。24个机理案例仅定性，不报比率。
S4 test仍15/92、13/75，数值0/43；dev参考2/18、2/17。八变体正确数按s0_common/no_judge/no_rerank/no_entity_linking/regex_data/hyde_on/no_sparse/no_rewrite为2/0/0/3/0/0/1/3，双口径分母18/17；dev全部Holm p=1.0，不认证显著增益或等效。
最终1623次有真实usage，76次未知（50 DNS、26结构校验）；已知公开价35.3537447元+未知预留224.4500224元=预算投影259.8037671元≤300。实际及历史供应商账单仍unknown，投影不是实付。
⑤ 没做完的项及原因
批次2规定题次、三表、配对统计和≥30条分层错误分析均已产出；系统科学质量未认证。HyDE19/19运行失败，80次调用均120推理token/正文0；保留首轮结果，不据此否定方法。批次3、R7未运行，按本批停止要求执行。
⑥ 需要用户决策的项（编号）
OQ-R5-008：平台账单仍需对账；OQ-R5-011：采纳“保留当前结果、限制HyDE方法结论”，未来修复须另行新版本实验。本批无需追加预算。
