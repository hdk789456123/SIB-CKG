# Text2Cypher C1 dev29对照（AI-R4-003）

AI辅助审核；quality_certified=false；plan_acceptance_claimed=false。
预注册：恢复AI-R4-001原提示词和默认JSON重试，保留AI-R4-002契约、显式null与gold公式评分。
仅一次dev29真实组件执行；qwen4-max、只读Neo4j v2.4；无模板回退、R5/test执行。
一次call_json算一个逻辑attempt；内部非对象/非法JSON最多3次API（默认反馈），guard/DB错误可触发第二逻辑attempt。
请求上限按授权设为本轮87次硬门。原生transport重试或第二逻辑attempt可能使单题超过3次，均逐次记录且受总量/预算门约束。
可执行率=ok/29；结果正确率=correct/26；机理3题不适用。

|类别|n|ok|unanswerable|invalid_output|rejected|error|可执行率|正确/适用|正确率|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|overall|29|10|5|14|0|0|0.3448|7/26|0.2692|
|numeric|10|5|0|5|0|0|0.5000|2/10|0.2000|
|aggregate|3|0|2|1|0|0|0.0000|0/3|0.0000|
|multihop|3|0|0|3|0|0|0.0000|0/3|0.0000|
|unanswerable|10|5|0|5|0|0|0.5000|5/10|0.5000|
|mechanism|3|0|3|0|0|0|0.0000|0/0|N/A|

## 预注册判读

```json
{
  "configuration": "C1",
  "recovery_ok_minimum": 15,
  "recovery_correct_minimum": 8,
  "recovered": false,
  "judgment": "保留原值并写理由：未达预注册恢复阈值，登记OQ-R4-002",
  "causal_limit": "单轮同时恢复提示词与重试；支持或不支持组合假设，不能分别识别二者效应，也不能排除模型随机性；不认证泛化质量"
}
```

AI-R4-001：ok18/29、原口径10/26、新口径11/26；AI-R4-002：ok7/29、correct3/26。
三轮逐题与口径差异见comparison_with_AI-R4-001_and_002.csv。旧结果不重跑、不改分；本轮不择优、不在结果出现后改prompt。

## 固定评分口径

- name: AI-R4-002-explicit-null-gold-formula-v1
- numeric: all returned rows must conjoin material/property/value/unit/exact stated conditions and expected paper set; relative tolerance from frozen item
- unspecified_cycle: only cycle_number null accepted, unchanged from AI-R4-001
- accepted_reference_names: norm(reference.material) UNION norm(gold_formula) from ONLY this item's source_record_ids in r0-final; intersect row material/formula/graph-existing aliases
- aliases: existing graph names only, JSONL Material:id and Neo4j _key mapped exactly; no parenthesis parsing or alias edits
- aggregate: unchanged: source pair and difference, or explicit supported difference, with exact expected paper set
- multihop: unchanged: exact expected_items/expected_papers and all rows source-bound to requested records
- unanswerable: only explicit object cypher:null (status unanswerable) or successful empty read (status ok, rows empty); invalid_output is always incorrect
- mechanism: correct=null, excluded from quality denominator (3 of29)
- transport_or_guard_failure: never a correct refusal
- oracle_selection: False

## 用量与预算

```json
{
  "actual_API_requests": 63,
  "known_public_rate_subtotal_CNY": 2.24047,
  "unknown_usage_calls": 0,
  "unknown_usage_reserve_CNY": 0.0,
  "batch_public_rate_total_CNY": 2.24047,
  "batch_planning_total_CNY": 2.24047,
  "vendor_invoice_CNY": null,
  "historical_vendor_invoice_CNY": null,
  "historical_planning_reservation_CNY": 750,
  "previous_AI_R4_001_public_rate_CNY": 1.68946,
  "previous_AI_R4_002_public_rate_CNY": 1.6476,
  "combined_R4_planning_CNY": 5.57753,
  "combined_R4_stop_CNY": 50,
  "global_cap_CNY": 800,
  "global_planning_total_CNY": 755.57753,
  "unknown_invoice_is_not_zero": true
}
```

历史750元为规划预留，不是账单；另计前两轮R4公开价1.68946+1.64760元。R4累计50元及全局800元逐请求硬门。
未知usage保留null并预留上限；vendor_invoice=unknown/null；公开价格估计不冒充账单。

|id|status|attempts|API calls|rows|correct|reason|
|---|---|---:|---:|---:|---|---|
|A007|ok|2|2|1|False|record_mismatch|
|A013|invalid_output|1|3|0|False|execution_failed_or_empty|
|A015|ok|2|2|1|True|all_rows_match_record|
|A017|ok|1|2|50|False|publication_set_mismatch_or_missing|
|A023|invalid_output|1|3|0|False|execution_failed_or_empty|
|A025|invalid_output|1|3|0|False|execution_failed_or_empty|
|A037|ok|1|1|1|True|all_rows_match_record|
|A045|ok|1|1|0|False|execution_failed_or_empty|
|A056|invalid_output|1|3|0|False|execution_failed_or_empty|
|A057|invalid_output|1|3|0|False|execution_failed_or_empty|
|B004|unanswerable|1|1|0|False|execution_failed_or_empty|
|B013|invalid_output|1|3|0|False|execution_failed_or_empty|
|B014|unanswerable|1|1|0|False|execution_failed_or_empty|
|C001|unanswerable|1|1|0|None|mechanism_not_applicable|
|C002|unanswerable|1|1|0|None|mechanism_not_applicable|
|C003|unanswerable|1|1|0|None|mechanism_not_applicable|
|D001|invalid_output|1|3|0|False|no_valid_refusal|
|D002|ok|1|2|0|True|null_cypher_or_empty_success|
|D003|ok|1|1|0|True|null_cypher_or_empty_success|
|D004|invalid_output|1|3|0|False|no_valid_refusal|
|D005|invalid_output|1|3|0|False|no_valid_refusal|
|D006|ok|1|1|0|True|null_cypher_or_empty_success|
|D007|invalid_output|1|3|0|False|no_valid_refusal|
|D008|invalid_output|1|3|0|False|no_valid_refusal|
|D009|ok|1|3|0|True|null_cypher_or_empty_success|
|D010|ok|1|1|0|True|null_cypher_or_empty_success|
|E012|invalid_output|1|3|0|False|execution_failed_or_empty|
|E013|invalid_output|1|3|0|False|execution_failed_or_empty|
|E018|invalid_output|1|3|0|False|execution_failed_or_empty|

局限：提示词开发使用同一dev；金标歧义、图谱缺失与严格评分保留。单轮对照不能证明独立因果或泛化性能。
mentions数组提示本轮不加回，是否再次修改由用户另行授权。
停止原因=None；未运行题=[]。
完成即停，不进入批次6。
