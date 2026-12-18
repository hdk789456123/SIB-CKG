# C1 dev29五轮固定配置重复采样（AI-R4-004）

AI辅助审核；quality_certified=false；plan_acceptance_claimed=false；OQ-R4-002保留，剩余待决21。
C1配置与AI-R4-003完全相同；qwen4-max、temperature=0.0、disable_thinking=true、max_output_tokens=4096、max_repairs=1。
固定原题序，各轮独立；一次call_json计一个逻辑attempt，内部恢复默认JSON重试。逐请求记录usage；无模板回退、test/R5运行。
总请求硬门435；每轮沿用C1的87请求硬门；原生DB/transport修复均在门内。预算停止保留部分轮次，不补跑。

|轮次|题数|ok/29|correct/26|API|input|output|公开价CNY|
|---|---:|---:|---:|---:|---:|---:|---:|
|round-01|29|15/29|6/26|54|119859|26625|1.9973400|
|round-02|29|13/29|10/26|57|121652|22051|1.8780500|
|round-03|29|13/29|6/26|61|131777|22925|2.0055200|
|round-04|29|14/29|7/26|57|123597|24281|1.9644000|
|round-05|29|14/29|7/26|59|128258|25024|2.0333000|

|指标|n|均值|样本SD (ddof=1)|min|max|
|---|---:|---:|---:|---:|---:|
|ok|5|13.8|0.8366600265340756|13|15|
|executable_rate|5|0.47586206896551725|0.02885034574255434|0.4482758620689655|0.5172413793103449|
|correct|5|7.2|1.6431676725154984|6|10|
|result_accuracy|5|0.27692307692307694|0.06319875663521148|0.23076923076923078|0.38461538461538464|

仅n=5描述性统计，不做显著性检验，不证明根因；不挑最好轮。若用于论文dev测度，采用5轮均值±样本SD并附全部逐轮明细。
5轮ok范围未同时覆盖AI-R4-001的18/29与AI-R4-002的7/29；如实保留，不作额外因果结论

|既有单轮|ok/29|原口径correct|固定新口径correct/26|
|---|---:|---:|---:|
|AI-R4-001|18/29|10|11/26|
|AI-R4-002|7/29|3|3/26|
|AI-R4-003|10/29|7|7/26|

机理3题不进正确率分母。001原始与新口径分数并列，不改旧报告/分数。
轮间未查看结果调整，未改prompt/代码/题面/rubric/gold/图谱；没有新增轮或重跑单题。
历史750是规划预留，不是实测消费；前3轮R4公开价5.57753另计。平台账单未知保持null/unknown，不记0。
```json
{
  "actual_API_requests": 288,
  "known_public_rate_subtotal_CNY": 9.87861,
  "unknown_usage_calls": 0,
  "unknown_usage_reserve_CNY": 0.0,
  "batch_public_rate_total_CNY": 9.87861,
  "batch_planning_total_CNY": 9.87861,
  "vendor_invoice_CNY": null,
  "historical_vendor_invoice_CNY": null,
  "historical_planning_reservation_CNY": 750,
  "previous_R4_public_rate_CNY": {
    "AI-R4-001": 1.68946,
    "AI-R4-002": 1.6476,
    "AI-R4-003": 2.24047
  },
  "previous_R4_public_rate_total_CNY": 5.57753,
  "combined_R4_planning_CNY": 15.456140000000001,
  "combined_R4_stop_CNY": 50,
  "global_cap_CNY": 800,
  "global_planning_total_CNY": 765.45614,
  "maximum_API_requests": 435,
  "unknown_invoice_is_not_zero": true
}
```

旧verify_fix2在本轮开始前只读运行通过。其全R4目录清单和精确账本末尾断言不支持新增repeat目录/追加行/新状态行；新校验器保留原检查失败原因并独立证明旧代码、冻结产物和旧账本前缀未变，旧verifier/快照不改。
停止原因=None；完整轮=5/5；本轮完成即停，不进入批次6。
