# 任务A：查询路由验收（AI-R5-006）

结论：采纳查询层修复；90/124达到路由目标。保留34题unsupported并逐题写理由。路由覆盖不是问答准确率，也不是图谱科学质量。

| 免费指标 | before | after | 差异 |
|---|---:|---:|---:|
| routed |57/124（45.97%）|90/124（72.58%）|+33|
| 至少1返回行 |21|32|+11|
| conditions_stated_match |16|28|+12|
| answer_value_match |15/67|18/67|+3|

conditions_stated_match只校验题面明确写出的约束，不是准确率。answer_value_match在只读查询返回后对照expected_value、单位及题目容差；本版dev为3/13、test为15/54。原始CSV/日志保留当时字段名；本说明更正其解释。圈数修正后的新结果见../query-routing-task-a-20261216/REPORT.md，本页数值是上一验收版。

before是修改前source_record_fallback/template_fallback的真实参数与模板，冻结于before_routes.jsonl及query_templates_before.py；after是当前GraphQueryTool(None, reader)；两边直连相同37687隔离Neo4j及v2.1快照，全部返回行通过BoundGraphRowAttestor。124题只读取ID/题面/split，未读取参考答案或rubric作匹配，没有调用QA、Judge、模型，不重跑test split的QA分数。这是本轮明确授权的全题查询诊断。

before 56 source_lookup、1 top_materials、67 unsupported；拒绝原因48关键词/12缩写/6数字/1统计，实测复现用户分布。旧C006机理题误入top_materials，已取消。after各模板见summary.json。路由数包含30条原本不可答的化学式题；这些是合法精确零行查询，不能把72.58%写成正确回答覆盖。它们只匹配Material.label/formula原字面，不跨论文猜缩写。

四类修复：
- 比较：两个独立条件map保留30°C、电压、倍率等；返回原始测量，不在Cypher内算差。B004的“返回0.1C点”额外绑定该支持边原引文的returns/returned/returning to 0.1C，不将初始0.1C混入。若条件缺数据，仍0行。
- 反向出版：新publication_by_measurement模板，单位精确，值绝对容差1e-8（原单位），六条件逐项精确，返回43字段含Publication和Evidence。不能先用目标值消歧材料。
- 缩写：只用候选论文自身已连Material的label/formula/mentions；共享Material的mention必须在本篇Evidence或支持引文中出现。每篇多候选拒绝，反向查出版若多个不同Material也拒绝。不添加任何别名、不替换NFMPP/NMFPP、不把全电池退成主体。
- 关键词：精确语法先隔离标题、材料与条件；coated/doped/comparison在标题或材料里不会作为求解词误杀。其余未表达的过滤/机理仍拒绝。修复原解析将“between...after...”吞进材料名的漏洞；新增首次CE/能量密度/after开头等语法。
- 显式三条列表：B021/B023逐条绑定自己的论文/材料/条件，返回原测量，不在查询层计算排序；缺任一条不记conditions_stated_match。

完整条件定义：所有明确字段在同一返回行逐项相等；比较须两组均有不同测量ID对应，列表须每条都有自己的完整匹配。未知null不匹配指定值。标题仅统一连字符/NBSP及大小写；不删除科学条件。只给窗口且无倍率/电流/圈数/温度按本轮反例拒绝。多行额外限制不得丢失，只允许逐字匹配评测器既有格式后缀。

说明：早期宽松alias版本94/124被排除，因共享mentions可能串篇；收紧后88，再加完整显式列表成为90。所有免费中间结果留pre_*，最终只取根目录文件；没有靠付费调用或挑QA结果提高数字。

## 四题实际结果

- B004：rows=0；原始行内容=[]。

- B013：rows=0；原始行内容=[]。

- E012：rows=0；原始行内容=[]。

- E013：rows=0；原始行内容=[]。

B004/B013/E012已绑定全部请求但数据条件缺口仍为0。E013的MnHCF反向候选不唯一，因此unsupported；不因某候选恰好130.2就选它。完整返回行见rows.jsonl。

## 回填脚本复原
仅恢复scripts/backfill_kg_conditions.py，未改data/kg或回填规则模块。默认只读自检，任何新导出先过逐行/顺序/字节一致门；任意一行漂移即抛错，不发布。实际在正常诊断目录产出reproduction/backfill_decisions.jsonl，与冻结文件cmp一致：838条、3采纳，SHA636e3af49b097c966bdd8c8aea37ffdefa621ac19243690d857d6c5f9b7bee86。没有把决策计数一致当作逐行一致。

命令：/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/backfill_kg_conditions.py --check-reference --decisions-out outputs/eval/r5/query-routing-task-a-20261215/reproduction/backfill_decisions.jsonl
原始输出：decisions=838 adopted=3 line_equal=838 byte_equal=True
原始输出：api_calls=0; source_unchanged=True; export_written=False

## 保真度基线（用户新增工具，原样保留）
scripts/audit_kg_gold_fidelity.py SHA见integrity.json。只读r0-final 616条：matched_full244/39.6%、value_only269/43.7%、wrong_material59/9.6%、missing44/7.1%。作为第四章的保真度基线保留，不用路由修复掩盖；工具没有修改。原始日志fidelity_baseline.log及JSON同时保留。

## 剩余unsupported（逐题，全部保留原值并写理由）

- **A013**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A017**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **B014**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **C001**：题目要求机理解释，单记录模板无法表达；不能退化为top_materials。
- **C002**：题目要求机理解释，单记录模板无法表达；不能退化为top_materials。
- **C003**：题目要求机理解释，单记录模板无法表达；不能退化为top_materials。
- **E013**：未给论文时，该缩写对应多个不同Material；不按目标数值反选材料。
- **A004**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A005**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A006**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A008**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A009**：同一论文中该缩写映射到多个Material节点，不能选一个冒充唯一材料。
- **A010**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A014**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A018**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A024**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A030**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A032**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A035**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A042**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A050**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **A051**：只给电压窗口、无倍率/电流/圈数/温度识别项；按用户反例要求拒绝。
- **B010**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **B018**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **C004**：题目要求机理解释，单记录模板无法表达；不能退化为top_materials。
- **C005**：题目要求机理解释，单记录模板无法表达；不能退化为top_materials。
- **C006**：题目要求机理解释，单记录模板无法表达；不能退化为top_materials。
- **E002**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **E006**：未给论文时，该缩写对应多个不同Material；不按目标数值反选材料。
- **E009**：未给论文时，该缩写对应多个不同Material；不按目标数值反选材料。
- **E015**：未给论文时，该缩写对应多个不同Material；不按目标数值反选材料。
- **E016**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。
- **E017**：反向题列出两个材料，当前值到出版物合同只支持一个材料；不丢弃其中一个。
- **E020**：请求名称未出现在该论文可安全使用的label/formula/mentions中；共享节点的mentions无本篇引文定位也不借用。

拒绝理由分布：{"material_alias_absent_in_requested_publication": 21, "source request requires mechanism or unsupported operation": 6, "ambiguous reverse material across publications": 4, "ambiguous material alias within one publication": 1, "window alone has no rate, current, cycle or temperature discriminator": 1, "multiple materials require a separate publication contract": 1}。
