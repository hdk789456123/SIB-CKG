# Text2Cypher真实dev执行（AI-R4-001）

review_method=AI辅助审核；quality_certified=false；plan_acceptance_claimed=false。
真实生产chat_primary=qwen4-max；真实只读bolt://127.0.0.1:7687、v2.4图；冻结dev29逐题一次，无模板回退。
可执行率=status=ok/29（成功查询0行也计ok）；结果正确率排除机理3题，分母26。
材料、属性、单位、容差内值和题面条件须在同一返回行满足，额外不相关行不作oracle挑选。
不可答须真实返回显式null cypher或成功查询0行；非对象/非法JSON被组件叫作unanswerable时仍计错。

|类别|总题数|ok|可执行率|正确/适用|结果正确率|
|---|---:|---:|---:|---:|---:|
|overall|29|18|0.6207|10/26|0.3846|
|numeric|10|7|0.7000|2/10|0.2000|
|aggregate|3|0|0.0000|0/3|0.0000|
|multihop|3|3|1.0000|0/3|0.0000|
|unanswerable|10|8|0.8000|8/10|0.8000|
|mechanism|3|0|0.0000|0/0|N/A|

|题号|原生status|attempts|返回行|correct|评分依据|
|---|---|---:|---:|---|---|
|A007|unanswerable|1|0|False|execution_failed_or_empty|
|A013|ok|2|0|False|execution_failed_or_empty|
|A015|ok|2|1|True|all_rows_match_record|
|A017|ok|1|1|False|record_mismatch|
|A023|ok|1|0|False|execution_failed_or_empty|
|A025|ok|1|0|False|execution_failed_or_empty|
|A037|ok|1|1|True|all_rows_match_record|
|A045|ok|1|0|False|execution_failed_or_empty|
|A056|unanswerable|1|0|False|execution_failed_or_empty|
|A057|unanswerable|1|0|False|execution_failed_or_empty|
|B004|unanswerable|1|0|False|execution_failed_or_empty|
|B013|unanswerable|1|0|False|execution_failed_or_empty|
|B014|unanswerable|1|0|False|execution_failed_or_empty|
|C001|unanswerable|1|0|None|mechanism_not_applicable|
|C002|unanswerable|1|0|None|mechanism_not_applicable|
|C003|unanswerable|1|0|None|mechanism_not_applicable|
|D001|ok|1|0|True|null_cypher_or_empty_success|
|D002|ok|2|0|True|null_cypher_or_empty_success|
|D003|ok|1|0|True|null_cypher_or_empty_success|
|D004|unanswerable|1|0|False|native_unanswerable_from_nonobject_or_invalid_payload|
|D005|ok|1|0|True|null_cypher_or_empty_success|
|D006|ok|1|0|True|null_cypher_or_empty_success|
|D007|ok|1|0|True|null_cypher_or_empty_success|
|D008|ok|2|0|True|null_cypher_or_empty_success|
|D009|ok|1|0|True|null_cypher_or_empty_success|
|D010|unanswerable|1|0|False|native_unanswerable_from_nonobject_or_invalid_payload|
|E012|ok|1|0|False|execution_failed_or_empty|
|E013|ok|1|45|False|publication_set_mismatch_or_missing|
|E018|ok|1|2|False|items_or_source_binding_mismatch|

预算与真实用量摘要：`{"actual_API_requests": 49, "known_public_rate_subtotal_CNY": 1.6894600000000006, "unknown_usage_calls": 0, "unknown_usage_reserve_CNY": 0.0, "batch_planning_total_CNY": 1.6894600000000006, "batch_public_rate_total_CNY": 1.6894600000000006, "historical_vendor_invoice_CNY": null, "vendor_invoice_CNY": null, "historical_planning_reservation_CNY": 750, "global_cap_CNY": 800, "batch_stop_CNY": 50, "global_planning_total_CNY": 751.68946}`。

历史750元是保守规划预留，不是实测余额；本批50元停止门与全局800元门逐请求检查。平台历史及本批账单均unknown，不能证明实际累计账单未越线。
usage/逐请求保留真实token、finish_reason、延迟和公开价估算；questions/保留原始状态、草稿、错误和Neo4j读取；没有题级重试。
原始执行摘要见native_component_summary.json；评分修正显式null判据与Material:id/原生_key身份映射，不改status/attempts/rows/模型输出，差异见scoring_correction.json。
材料匹配仅使用图中既有label/formula/mentions别名。A017的NVP(γ=0)不在别名表中，按当前契约计错；不临时拆括号或以答案补别名。

同一已用于开发的dev29；非盲评、非正式R5系统重跑。
status=ok为查询实际执行成功，含0行，不等于答对。
实际生产组件保留原有JSON/修复重试；无题级重跑或挑选。
历史与本批平台账单未知；费用为冻结公开单价估算及显式未知预留。
评分为AI辅助确定性核对；机理3题不进入结果正确率分母。
结果正确率要求材料/属性/值/单位/条件和来源，非只看数值或纸面Cypher。

stop_reason=None; 未运行=[]。
