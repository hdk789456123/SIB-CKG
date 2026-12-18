# 批次5执行结果（2026-12-18）

结论：采纳本批固定10题离线检索、100图配对AI审核与一次真实dev29组件测量；保留失败项。已停止，不进入批次6。quality_certified=false；plan_acceptance_claimed=false。

## 结果

|项目|原始测量|说明|
|---|---|---|
|CLIP宏平均Recall@5|0.1799206349206349|固定100图、同一英文10题、CPU缓存模型|
|VLM描述索引宏平均Recall@5|0.5241269841269841|既有99描述，F017缺失仍保留相关图分母|
|图注配对|93/100=0.9300|Wilson95% [0.8625048526092651,0.9656807389327273]|
|Text2Cypher真实可执行率|18/29=0.6206896551724138|status=ok，含成功返回0行|
|Text2Cypher结果正确率|10/26=0.38461538461538464|机理3题不计分母|
|真实API请求/未知用量|49/0|真实输入103810、输出21712 token|
|本批公开价估算|1.6894600 CNY|vendor_invoice_CNY=unknown，非平台实际账单|

Recall@5按每题命中相关图数/该题全部相关图数，再对10题宏平均，缺排名记0。qrels SHA256 `f65125bbb77f0d6e8ab8f1b669591c761444ff2fc10fe9b4acdd56eeca73b643`，排名前已冻结；没有改题、补正例、调排名或重试F017。
AI-R2B-002：qrels与配对结论均为AI辅助审核，不是人工qrels/独立盲审。两侧同一英文文本；中文CLIP语言适配和VLM既有索引包含图注/论文上下文影响可比性，不能将差值全部归因于视觉能力。详细排名、每题分母与局限见[检索对比](retrieval_comparison.md)。配对父图/面板标准与7个错误见[图注报告](../caption_pairing_ai_review.md)，100条原图SHA与理由见同名CSV。原有图类型标签未改。

AI-R4-001：生产chat_primary=qwen4-max、真实只读Neo4j 127.0.0.1:7687（v2.4节点51091、边106626、测量34942）。只跑dev29组件，无模板回退，无题级重跑，保留生产原有JSON重试和一次Cypher修复。49响应中21个不满足Cypher对象格式，4次Neo4j数组/字符串类型错误保留在errors中。D004/D010的非法对象输出被组件叫作unanswerable，按冻结的显式null/成功0行规则计错；A015的JSONL Material:id/Neo4j_key映射修正后用既有γ=1别名计对，不新增别名或改数据。原始问题/调用文件均未改；三处计分差异及两阶段摘要保留在[scoring_correction.json](../../r4/scoring_correction.json)。A017的NVP(γ=0)无现有匹配别名，计错且披露，不从答案反填别名。分层与逐题表见[组件报告](../../r4/text2cypher_dev_execution.md)。缺口以“保留原值并写理由”登记OQ-R4-001，未授权修复或补跑。

预算：所有49请求真实usage可知，平台历史与本批实际账单仍unknown。协议采用历史750元保守规划预留和本批50元逐请求停止门；规划总额751.68946≤800。750不是实测累计费用，规划门不能认证真实累计账单。没有将未知账单记0，公开价沿用R5冻结快照，不代表新查询的现行报价。

## 实际命令与日志

```sh
/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/eval_r2b_retrieval.py
python -m scripts.score_caption_pairing
/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/eval_text2cypher_dev.py
python -m scripts.score_text2cypher_execution
python scripts/append_batch5_ledger.py
make test
python -m ruff check scripts/eval_r2b_retrieval.py scripts/eval_text2cypher_dev.py scripts/score_caption_pairing.py scripts/score_text2cypher_execution.py scripts/append_batch5_ledger.py scripts/verify_batch5.py tests/infrastructure/eval/test_batch5_metrics.py
make lint
python -m scripts.verify_batch5
```

以上执行/计分命令已运行并冻结；重新运行会拒绝覆盖，不应为复现分数再调模型。最后一条为只读校验，可重跑，不调用模型/编码器/数据库。用量及软件验证日志在本目录与outputs/eval/r4/；CLIP/Text2Cypher解释器为现有py311的3.11.15，make test使用/opt/anaconda3/bin/python 3.13.5（bare pytest）。

离线检索：
```text
clip: status=ok; macro_Recall@5=0.179921; ranked_queries=10/10
vlm_description: status=ok; macro_Recall@5=0.524127; ranked_queries=10/10
candidate_images=100; description_images=99; queries=10; API_calls=0; blocked_network_attempts=0
```

图注配对：
```text
caption_pairing: reviewed=100; correct=93/100; accuracy=0.9300; Wilson95=[0.862505,0.965681]; incorrect=7; API_calls=0
```

账本：
```text
ledger: main_added=4; detail_added=470; main_data_rows=149; main_physical_lines=150; historical_rows_changed=0
```

新代码Ruff：
```text
All checks passed!
```

真实组件最终计分：
```text
Text2Cypher scored: executed=29/29; ok=18/29; correct=10/26; invalid_null_corrections=2; material_id_corrections=1; API_calls=49; unknown_usage=0; public_rate_CNY=1.6894600; vendor_invoice=unknown
```

make test：
```text
3106 passed, 14 skipped, 6 warnings in 84.07s (0:01:24)
```

保留原值并写理由：make lint有9个既有UP038问题，涉及settings.py、extraction_io.py、historical_runtime.py、historical_runtime_child.py、kg_store.py、research/retrieval.py、audit_research_snapshot.py，均不是本批修改文件；不将全仓lint称为通过。实际末行如下，完整定位见project_ruff.log。
```text
Found 9 errors.
No fixes available (9 hidden fixes can be enabled with the `--unsafe-fixes` option).
make: *** [lint] Error 1
```

## 差异与边界

- 新增6个离线/真实运行/计分/账本/验证脚本、1个测试模块（25项测试）；不改生产组件。
- 新增冻结10题与两路top5、100条图注判定、真实dev29与49请求记录；没有新模型训练或GPU任务。
- 主账本仅追加4行，为149数据行/150物理行；明细仅追加470行。批次3图类型88/100与CI、R2错误38/44/13/5，批次4覆盖84/377、66/326、39/150、31/125，SHAP42/12及R4b 3243/21269/870均从既有outputs/eval产物读入，没有重做评测。source_command/source_file/date/status及来源字段与SHA见ledger_append_provenance.json，null指标保留unknown。
- AI登记新增AI-R2B-002、AI-R4-001；OPEN_QUESTIONS新增OQ-R4-001，剩余20→21。主计划与HANDOFF仅允许顶部三行状态变化，历史冻结。
- 保护清单4854文件无变；audit 7873文件/642目录无变；gold/benchmark/.env/图谱及所有旧R5产物不变，frozen_question_changes=0、rubric_changes=0、R5_test_reruns=0。详见verification.json/log。
- 需要用户决策项：OQ-R4-001所列后续组件修复、别名口径与账单对账。本批原始分数保留，不等待、不补跑，不进入批次6。
