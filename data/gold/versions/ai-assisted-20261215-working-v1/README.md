# AI 辅助审核数据工作版

版本：ai-assisted-20261215-working-v1；登记：AI-R0-007；状态：已整合，未冻结。

- measurements.csv：617条测量，dev116/test501，保留100条既有未定记录。
- materials.csv：112条具体样品/电极配方；未展开2系列组见material_inventory.json。
- cohort_dispositions.csv、candidate_dispositions.csv：完整572条旧记录与79条候选的去向，含14条未加入数据表的未定候选。
- exclusion_decisions.json：19条排除/替换/重复的AI辅助裁决；原记录保存在excluded_or_replaced.jsonl与base_snapshot/。
- measurement_lineage.jsonl：逐条来源、审核状态和实际整合记录；material_issues.csv保留17问题的当前裁决与12开放/部分开放项。
- REPORT.md：方法、计数、限制与验证；manifest.json为版本状态；verification.json及artifact_sha256.json为一致性检查结果和文件摘要。

本版供继续裁决和数据整合使用。正式评测前完成未定项、全篇漏标复查及明确冻结；默认data/gold/文件与历史实验不变。原审核文件中的applied=false描述当时提案未应用，本版的实际整合另由本版manifest和lineage记录，不能把整合称为全量批准。
