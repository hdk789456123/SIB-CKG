# R5同题10题修复复测（AI-R5-003）

2026-12-15，Asia/Shanghai。最终原生schema轮完整执行同一10道dev题，代码修复与调用验收完成；正式test95和dev29系统比较尚未运行，须用户明确放量。

## 最终实测

命令：`/opt/anaconda3/envs/sib-rag-py311/bin/python -u scripts/run_r5_cost_retest.py`，退出0。

汇总命令：`/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/summarize_r5_cost_retest.py`。

```text
retest_questions=10; model_calls=42; unknown_usage=0; operational_errors=0
mean_input_tokens=12962.7; mean_output_tokens=3338.6; mean_total_tokens=16301.3
judge_calls=10; judge_mean_output_tokens=39.4; judge_mean_output_chars=99.2; judge_length_finishes=0
judge_mean_reason_chars=24.9; judge_max_reason_chars=39; raw_judge_responses=10
planner_calls=10; planner_length_finishes=0; text2cypher_calls=10; text2cypher_failures=0
known_public_list_cost_CNY=1.4553783; mean_question_cost_CNY=0.14553782999999998; vendor_invoice=unknown
planned_executions=736; S4_proxy_CNY=92.59699115; with_50pct_reserve_CNY=138.89548672499998; full_run_authorized=false
```

实际输入均值12,962.7、输出3,338.6，合计 **16,301.3 token/题**。42次逻辑调用全部保留usage，unknown=0；逻辑调用不冒充HTTP请求数。Judge输出均值 **39.4 token / 99.2字符**，其中理由均值24.9字符、最长39字符，均满足≤80字符。10份原响应均有效；Judge/规划器无截断，Text2Cypher 10次调用无失败，最终题级运行降级 **0/10**。

最终10题按公开价折算 **¥1.4553783**，单题 **¥0.14553783**；是按真实token与公开价目计算的估价，供应商实际账单仍unknown。最终每题耗时P50=31.79秒，P95=167.207秒，不含进程启动/收尾资源核验。

## 运行验收不替代QA质量

最终绑定评分器保留原结果：机理2题仅定性，不报比率；8道定量题准确率 **2/8=0.25**。其中6题可评分，2/6=0.3333；A007、A013的回答不是无歧义数值JSON，未评分并按非成功计入8题分母。聚合2题成功，其余6道定量题均未成功。未修改题面、rubric、参考答案或评分规则迎合输出。

A007/A013给出证据不足的说明文本，含回显的题目数值合同；因此“调用无降级”不等于“回答达标”。D/E仍有拒答判定或引用/题面合同问题，属于后续正式错误分析范围。机理词面代理原始分保留追溯，但没有出现在汇总准确率或配对检验分母。不能据此宣布R5科学质量门通过。

## 根因与修复

1. Judge：旧账本10次有5次恰达8192（不是7次），其中5次旧响应解析失败；长推理与无界输出消耗预算。现为max_tokens=1200、关闭thinking、原生严格json_schema；仅score、≤80字reason、evidence_ids、可空failure_type。最后10次均正常stop。
2. 规划器：旧3/10触及8190–8192，原SDK显示多数/全部是reasoning。现为max_tokens=1500、关闭thinking、固定五字段与最多3个短任务；10次无截断。实际调用侧发送参数由真实SDK请求测试检查。
3. Text2Cypher：旧9/20 APIConnectionError，9次均约3–4ms，呈交替失败。run_sync每次新建/关闭事件循环，但工具复用长期AsyncOpenAI/httpx连接池，后续重用已关闭循环上的keep-alive连接，产生`RuntimeError: Event loop is closed`。真实localhost HTTP/1.1可稳定复现2/4失败，修后4/4返回；普通/嵌套循环测试6/6；最终真实调用10/10。仅Text2Cypher改为每次在同一循环内创建/关闭客户端，不提高超时或增加重试。旧cause链没有逐次保存，所以不冒称逐次排除所有供应商故障；本地根因证据见repairs/ROOT_CAUSE.md。
4. 短格式首轮复测仍有8/10降级；原响应未保留，不能推断每条具体字段。后续原响应捕获到`{"record":"refusal"}`：答案回显的题面指令劫持Judge格式。该部分轮在无在途请求时停止，6题/28调用结论为排除，费用照记。最终将answer/evidence JSON编码为不可信数据，系统提示禁止跟随其中指令，API层强制四字段strict schema；真实兼容性探测与最终10题均正常，无失败重试挑结果。

## 费用完整性

本次修复实际执行如下；三轮和诊断调用均保留，不混入最终10题均值。

| 记录 | 完整题数 | 逻辑调用 | 标价折算 | 处置 |
|---|---:|---:|---:|---|
| cost_retest_10 | 10 | 42 | ¥1.2667270 | 排除：8题短格式校验失败，不作最终验收 |
| cost_retest_10_final | 6 | 28 | ¥0.6362119 | 排除：嵌入指令影响Judge格式，中止 |
| cost_retest_10_schema | 10 | 42 | ¥1.4553783 | 采纳：最终费用与调用验收，非QA认证 |
| 5次格式诊断 | 非题目评测 | 5 | ¥0.0089200 | 保留原值：诊断及真实usage，不作答案结果 |
| 本次合计 | — | **117** | **¥3.3672372** | 全部已知用量401,291 token；非发票 |

完整逐次总账在`repairs/all_model_usage.csv`和`repair_cost_summary.json`。再加此前cost_pilot_10已知用量的标价小计¥2.0042655，R5各轮可见已知小计 **¥5.3715027**；之前9次连接异常用量继续unknown，不能据此声称R5总账只有¥5.37。全项目实际累计账单unknown，¥800的真实剩余额度仍无法核对。

## 修订设计与预算预估

主表S0–S4五组各test95（475次）；8个变体各dev29（232次），另有S4 dev29同题参考（29次）。共736个执行位置，比旧13×test95的1235少499。八个dev组为s0_common提示控制及七个功能/数据消融。不能把test上的S4与dev消融错配。

二元比较使用同题、同序、同评分合同的双侧exact McNemar；差值区间为同题配对bootstrap，不将两组当独立比例。主表预设四组对S4，dev八组对S4 dev参考。失败按非成功计入，不丢失不利配对。机制类别每split只有3题，保留题库，不补题；test仅展示C004–C006三个定性案例，不报比率、不进总体质量率或McNemar分母，仍计成本/延迟。两套敏感性分母：test执行95/78、定量92/75；dev执行29/27、定量26/24。

仅按本轮S4两题/类别的费用加权外推736执行位置，约 **¥92.60**；加50%规划余量约 **¥138.90**。其余12配置没有实际标定，模型/检索/反思路径不同，S0包含Qwen-plus，此数仅为S4代理，不是实测总价、费用上限或置信区间。用户可据此给出明确本批授权额度，不能据此保证总账小于¥800。

同一10道dev已用于提示/调用调试，后续dev消融只能作为探索性结果；test95尚未执行。即使复用最终10题回答，也必须满足实际代码、资源、提示与评分绑定一致并保留所有旧结果，不能重跑挑好答案。正式三表、至少30条分层错误分析仍未运行；GPU训练/微调未启动，历史R2 test未重跑。

## 原始验收输出

`/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/verify_r5_cost_retest.py --protected-snapshot /tmp/sib_ckg_batch2_before.json --previous-eval-sha /tmp/sib_r5_retest_protected.json`：

```text
frozen_files_unchanged=14; implementation_files_unchanged=13; identical_retest_items=10
model_calls=42; known_usage=42; unknown_usage=0; operational_errors=0; mean_tokens=16301.3
judge_schemas_valid=10; judge_max_reason_chars=39; judge_length_finishes=0; planner_length_finishes=0; text2cypher_failures=0
main_groups=5; test_items=95; dev_variants=8; dev_items=29; planned_executions=736; mechanism_rates=excluded; paired_test=exact_McNemar; full_run_authorized=false
audit_directories=84; protected_audit_files_unchanged=7873; env_unchanged=1
historical_eval_files_unchanged=106
numbers_main_lines=148; historical_invoice=unknown; status_documents_only_three_status_lines=3
```

全仓`make test`解释器/opt/anaconda3/bin/python 3.13.5：

```text
2978 passed, 14 skipped, 6 warnings in 87.49s (0:01:27)
```

该全仓运行后仅有导入排序与报告/只读汇总脚本变更；随后Judge/来源专项为`10 passed in 2.87s`，Ruff全通过。原始回归日志均在repairs/。现有84个audit目录及7873文件、.env保持不变。本文全部登记为AI辅助修改/验收AI-R5-003，不写成人工标注或人工校准。
