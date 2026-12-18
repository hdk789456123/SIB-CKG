# R5 图查询路由与数值匹配诊断

conditions_stated_match 仅检查题面明确写出的约束是否与返回行匹配，不是准确率。
answer_value_match 比较返回原始行与 expected_value、单位及题目容差；它也不是完整问答准确率。

before 为任务A开始前的固定路由模板；下面追加的上一验收版对照才是本次修正的直接基线。

| 阶段 | split | routed | with_rows | conditions_stated_match | answer_value_match |
|---|---|---:|---:|---:|---:|
| before | dev | 9/29 | 2/29 | 2/29 | 1/13 |
| before | test | 48/95 | 19/95 | 14/95 | 14/54 |
| after | dev | 22/29 | 4/29 | 4/29 | 3/13 |
| after | test | 68/95 | 25/95 | 22/95 | 14/54 |

## 与上一验收版对照

| 版本 | split | routed | with_rows | conditions_stated_match | answer_value_match |
|---|---|---:|---:|---:|---:|
| 上一验收版 | dev | 22/29 | 5/29 | 5/29 | 3/13 |
| 上一验收版 | test | 68/95 | 27/95 | 23/95 | 15/54 |
| 本次修正 | dev | 22/29 | 4/29 | 4/29 | 3/13 |
| 本次修正 | test | 68/95 | 25/95 | 22/95 | 14/54 |

A007：原45 mAh/g、50圈，现0行；dev原命中A015/A023/A025均保留。test减少的值匹配是A047，因题面未给圈数而其原行是500圈。指定圈数与未指定圈数规则不因答案而调整。

题面未指定cycle_number的精确记录仅返回NULL圈数行，没有则不答。真实Cypher对两组模板谓词检查未指定/50/0圈共6项均符合规则；只操作参数内存映射，不写图。比较题继续返回原始测量，本值匹配指标不计算差值。

验收命令：`make test`；解释器原始行：`TEST_PYTHON=/opt/anaconda3/bin/python (3.13.5)`。原始末行：`3025 passed, 14 skipped, 6 warnings in 80.58s (0:01:20)`，原日志make-test.log。项目3.11环境make lint及三改动Python文件专项Ruff：`All checks passed!`。

原始图/题库SHA不变；受保护文件232个SHA一致。模型/付费调用0，图写入0；没有执行QA/Judge/10题复测或正式放量。第一次用基础Python直连因缺neo4j报ModuleNotFoundError，未执行查询，随后使用已有项目3.11环境。
