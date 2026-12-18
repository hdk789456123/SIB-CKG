# R3b共同留出对照（AI-R3B-001）

结论：排除并写理由；当前不能估计可信的正则vsLLM预测差异。quality_certified=false，exploratory=true。

同一1934篇Markdown的SHA逐篇核对；两侧排除全部30篇金标。616全量与524排歧口径均保留，107为问题编号，其中92行在冻结表内。
全6733条正则候选training_eligible=false、formula_value_binding未建立且unit为空；未改标记、未猜单位、未从邻文补配。
模型契约已在batch4_protocol.json固定，但正则门失败，两侧均未拟合；MAE/R²和逐论文误差留空，不制造零误差。

|任务|源|排除金标后行|解析式行|满足技术过滤行（非认证）|
|---|---|---:|---:|---:|
|specific_capacity|regex|825|252|0|
|specific_capacity|llm|14992|14992|13044|
|capacity_retention|regex|5788|1897|0|
|capacity_retention|llm|7444|7444|5097|

|口径|任务|源|金标分母|单位+材料+数值+条件匹配|金标特征可构建|匹配且特征可构建|MAE/R²|
|---|---|---|---:|---:|---:|---:|---|
|all_616|specific_capacity|regex|377|0|202|0|未运行|
|all_616|specific_capacity|llm|377|84|202|49|未运行|
|all_616|capacity_retention|regex|150|0|71|0|未运行|
|all_616|capacity_retention|llm|150|39|71|27|未运行|
|exclude_ambiguity_524|specific_capacity|regex|326|0|182|0|未运行|
|exclude_ambiguity_524|specific_capacity|llm|326|66|182|43|未运行|
|exclude_ambiguity_524|capacity_retention|regex|125|0|60|0|未运行|
|exclude_ambiguity_524|capacity_retention|llm|125|31|60|23|未运行|

全6733正则行training_eligible=false且单位空；不能用parser可解析冒充绑定成功。
LLM数值grounded不代表材料、条件已科学认证；覆盖率是冻结规则的机械对照，不是重算R2历史分数。
两模型均未拟合，MAE/R²为null；缺失不能写为0，不能仅比较各自交叉验证。
六条件全等且缺失模式相同；缺失不当通配；块级未验证字段只作为未认证诊断。
共同特征为预固定解析器元素全集及六个测试条件；不从两池分别挑选，不推断结构或掺杂。

逐论文覆盖与未估计误差见holdout_per_paper.csv；逐行见holdout_coverage.csv。
OQ-R3B-001记录解除门的必要条件；本轮不启动重抽或伪造训练标签。
