# Text2Cypher dev29修复验证（AI-R4-002）

AI辅助审核；quality_certified=false；plan_acceptance_claimed=false。
四项修复及评分规则冻结后，真实chat_primary=qwen4-max连接只读Neo4j 127.0.0.1:7687的v2.4。
仅一次dev29组件执行；每题至多2次逻辑attempt，各attempt只调用一次SDK；无模板回退、R5/test执行。
可执行率=ok/29（含成功0行）；结果正确率=correct/26，机理3题不适用。

|类别|n|ok|unanswerable|invalid_output|rejected|error|可执行率|正确/适用|正确率|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|overall|29|7|5|17|0|0|0.2414|3/26|0.1154|
|numeric|10|4|0|6|0|0|0.4000|2/10|0.2000|
|aggregate|3|0|2|1|0|0|0.0000|0/3|0.0000|
|multihop|3|2|0|1|0|0|0.6667|0/3|0.0000|
|unanswerable|10|1|0|9|0|0|0.1000|1/10|0.1000|
|mechanism|3|0|3|0|0|0|0.0000|0/0|N/A|

旧结果只应用gold公式口径离线重评分：仅A017错→对，10/26→11/26，0 API；见old_result_rescore.json。
新旧逐题差异见comparison_with_AI-R4-001.csv，同时列旧原分、旧同口径分、新分，避免把评分口径变化算成系统改进。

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

## 实际用量与费用

```json
{
  "actual_API_requests": 47,
  "known_public_rate_subtotal_CNY": 1.6476,
  "unknown_usage_calls": 0,
  "unknown_usage_reserve_CNY": 0.0,
  "batch_public_rate_total_CNY": 1.6476,
  "batch_planning_total_CNY": 1.6476,
  "vendor_invoice_CNY": null,
  "historical_vendor_invoice_CNY": null,
  "historical_planning_reservation_CNY": 750,
  "previous_AI_R4_001_public_rate_CNY": 1.68946,
  "combined_R4_planning_CNY": 3.33706,
  "combined_R4_stop_CNY": 50,
  "global_cap_CNY": 800,
  "global_planning_total_CNY": 753.3370600000001,
  "unknown_invoice_is_not_zero": true
}
```

750元为沿用的历史规划预留，不是实测已花；旧R4公开价1.68946元另计，R4累计停止门50元及全局800元逐请求检查。
平台账单未知保持unknown/null；公开价沿用既有冻结价格快照，不宣称实时询价或账单认证。未知usage保留null并按请求输入/输出上限预留，不记0。

## 逐题

|id|status|attempts|rows|correct|reason|
|---|---|---:|---:|---|---|
|A007|invalid_output|2|0|False|execution_failed_or_empty|
|A013|invalid_output|2|0|False|execution_failed_or_empty|
|A015|invalid_output|2|0|False|execution_failed_or_empty|
|A017|ok|1|0|False|execution_failed_or_empty|
|A023|ok|1|1|True|all_rows_match_record|
|A025|ok|2|17|False|publication_set_mismatch_or_missing|
|A037|ok|1|1|True|all_rows_match_record|
|A045|invalid_output|2|0|False|execution_failed_or_empty|
|A056|invalid_output|2|0|False|execution_failed_or_empty|
|A057|invalid_output|2|0|False|execution_failed_or_empty|
|B004|unanswerable|1|0|False|execution_failed_or_empty|
|B013|invalid_output|2|0|False|execution_failed_or_empty|
|B014|unanswerable|1|0|False|execution_failed_or_empty|
|C001|unanswerable|1|0|None|mechanism_not_applicable|
|C002|unanswerable|1|0|None|mechanism_not_applicable|
|C003|unanswerable|1|0|None|mechanism_not_applicable|
|D001|invalid_output|2|0|False|no_valid_refusal|
|D002|invalid_output|2|0|False|no_valid_refusal|
|D003|invalid_output|2|0|False|no_valid_refusal|
|D004|invalid_output|2|0|False|no_valid_refusal|
|D005|invalid_output|2|0|False|no_valid_refusal|
|D006|invalid_output|2|0|False|no_valid_refusal|
|D007|invalid_output|2|0|False|no_valid_refusal|
|D008|invalid_output|2|0|False|no_valid_refusal|
|D009|invalid_output|2|0|False|no_valid_refusal|
|D010|ok|1|0|True|null_cypher_or_empty_success|
|E012|ok|1|0|False|execution_failed_or_empty|
|E013|invalid_output|2|0|False|execution_failed_or_empty|
|E018|ok|1|2|False|items_or_source_binding_mismatch|

局限：同一dev用于提示词开发与验证，非盲测；29题单轮不代表泛化性能。数组输出如仍出现计invalid_output，保留失败不择优重跑。
金标科学歧义、图谱缺失及既有严格评分限制保留；query运行成功并不等于结果正确。
执行停止原因=None；未运行题=[]。

本批完成即停，不进入批次6。
