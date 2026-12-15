# R5：10题费用标定（AI-R5-002）

日期：2026-12-15（Asia/Shanghai）。结论：10题执行结束，8题运行降级；保留结果，不重跑。正式95题 × 13配置尚未执行。用户本次仅授权10道dev题标定，完整评测须另行确认。

## 数据与执行范围

- R0修正：119条依据类型改为PDF原文；34条排除具备文件、物理页和原文锚点；133条依据摘要。测量值与裁决不变。107个科学歧义ID中92个仍在616行内，故敏感性分母616/524；15个本来已排除。
- 原131道候选逐条裁决：采纳118、排除13；加6道既有机理模板的来源化题目，冻结124题（未凑200）。dev=29，test=95；排除歧义关联题后dev=27、test=78。审核登记AI-R5-001，不冒充人工标注。
- 标定预选A007、A013、B004、B013、C001、C002、D001、D002、E012、E013，A–E各2题，仅用dev。题目、rubric、模型角色、检索资源在执行中未改。
- 运行代码版本a24d0f6；具体实现、资源和题目SHA见run/run_manifest.json、../frozen_input_sha256.json；协议见protocol.json和../execution_protocol.json。
- 命令：`/opt/anaconda3/envs/sib-rag-py311/bin/python -u scripts/run_r5_cost_pilot.py`，exit=0。exit=0只表示程序收尾成功，质量状态为completed_with_operational_errors。
- 52次可观测逻辑调用，不等于后台HTTP请求数；未授权的全量、GPU和历史R2 test均未运行。

## 原始用量与费用

```text
pilot_questions=10; model_calls=52; known_usage=40; unknown_usage=12; operational_errors=8
mean_input_tokens=None; mean_output_tokens=None; mean_total_tokens=None
known_mean_tokens_lower_bound=25688.9; recovered_calls=3; still_unknown_calls=9
pilot_public_list_estimate_CNY=None; vendor_invoice=unknown
S4_test95_weighted_estimate_CNY=None; all13_S4_proxy_CNY=None; with_50pct_reserve_CNY=None
all13_known_subtotal_projection_CNY=224.97385494999997; all13_unknown_call_ceiling_projection_CNY=18938.854494950003; healthy_run_forecast=not_certified
hypothetical_mean_tokens=27524.981818181815; hypothetical_all13_CNY=267.53296540454545; hypothetical_with_50pct_reserve_CNY=401.2994481068182
```

原始52条记录中40条返回了用量、12条未知；其中3条LengthFinishReasonError在原始SDK异常中携带计数，按调用顺序逐条对应恢复。恢复后43条已知、9条APIConnectionError仍未知；原始model_usage文件没有改写。恢复证据含日志行号与SHA，见exception_usage_recovery.json。

已知输入125,391、输出131,498、合计256,889 token。按全部10题为分母，**单题token均值至少25,688.9**（输入至少12,539.1、输出至少13,149.8）；完整实测均值仍为unknown，不能把缺失调用记作0。

已知调用按公开标价折算小计 **¥2.004265**；这是标价口径的已知部分，不是实付账单或实付下界。完整本批账单、历史累计、¥800总预算的剩余额度均unknown。费用未扣缓存、免费额度或活动优惠。

## 有条件的预算场景（不能据此认证正常运行成本）

为了提供可比较的预算数，另列假设：9次未知调用各按本轮同模型、同组件的11次已知text2cypher调用均值填入；实测列仍为空，不伪装实测。连接失败不满足随机缺失假设，此场景可能高估或低估。S4在每类仅2题，不代表其他12配置的实际调用路径。

| 口径 | 数字 | 限制 |
|---|---:|---|
| 假设单题token均值 | 27524.98 | 非完整实测均值 |
| 假设本轮10题标价总额 | ¥2.2140 | 不含账单确认 |
| 按冻结test类别权重推算S4的95题 | ¥20.58 | S4样本外推 |
| 将同一S4估价乘13配置 | ¥267.53 | 不是逐配置实测 |
| 再加50%规划余量 | ¥401.30 | 非置信上界，非费用保证 |

只外推已知部分得到的¥224.97同样不是未来费用下界。summary.json还保留将未知调用输入取公开1M上下文、输出取8192的极宽逻辑调用压力场景；它不是合理期望值或账单上界，不作为预算申请数字。无法以以上场景断言总账单低于¥800。

## 逐题状态（不是正确率）

| 题号 | 类别 | 状态 | 调用数 | 用量未知调用 | 已知token | 耗时秒 |
|---|---|---|---:|---:|---:|---:|
| A007 | numeric | operational_error | 9 | 2 | 28090 | 243.15 |
| A013 | numeric | operational_error | 10 | 3 | 28633 | 224.08 |
| B004 | aggregate | operational_error | 5 | 1 | 26191 | 95.10 |
| B013 | aggregate | operational_error | 5 | 1 | 27214 | 103.29 |
| C001 | mechanism | operational_error | 3 | 0 | 17436 | 91.18 |
| C002 | mechanism | completed | 3 | 0 | 22742 | 94.84 |
| D001 | unanswerable | completed | 5 | 1 | 21758 | 92.95 |
| D002 | unanswerable | operational_error | 6 | 1 | 25497 | 107.77 |
| E012 | multihop | operational_error | 3 | 0 | 29520 | 137.49 |
| E013 | multihop | operational_error | 3 | 0 | 29808 | 107.97 |

P50=105.53s，P95=234.57s（题内耗时，不含启动和收尾校验）。3次规划器输出截断，5次judge响应无法解析；两者造成8题降级。另有9次text2cypher连接异常，调用失败可由后备路径继续，因此D001的completed也不代表全链路无故障。没有将运行状态当成答案正确率。

## 验收与后续边界

- 题库和资源预检完成；正式主结果表、消融表、成本延迟表与至少30条分层错误分析均**未运行/未产出**。这里的10题表仅为费用标定，不能替代正式三表。
- 建议先修复规划器截断、judge解析与连接异常，再在明确小额上限下复测；不建议据此直接放行95×13题。复测和全量均尚未授权，不自动重试失败题。
- 后续即使获得全量授权，也必须同时给含歧义/排除歧义两套结果；机理AI rubric不能作为人工校准的语义认证。
- 运行时代码未因本轮结果修改；新汇总脚本只读原始运行文件。无新建/扩写audit目录，无.env改动。

## 公开价格来源

prices.json记录2026-12-15核对的百炼北京/全球原价，人民币每百万token：Qwen4-Max输入10/输出30；Qwen3.8-Flash输入0.8/输出2.7；DeepSeek-V4.1-Flash忙时2/8、闲时1/4，按响应结束时间判定。本轮结束于忙时；没有使用折扣或缓存命中价。

- https://help.aliyun.com/zh/model-studio/qwen4-max
- https://help.aliyun.com/zh/model-studio/qwen3-8-flash
- https://help.aliyun.com/zh/model-studio/deepseek-v4-1-flash

## 本地验证

`make test`：解释器/opt/anaconda3/bin/python（3.13.5），原始最后一行见make_test.log：

```text
2969 passed, 14 skipped, 6 warnings in 89.08s (0:01:29)
```

`/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/verify_r5_batch2.py`的输出见dataset_verification.log；汇总勾稽、SHA与受保护路径检查见integrity.log。测试不调用付费模型，也不重跑历史R2 test。
