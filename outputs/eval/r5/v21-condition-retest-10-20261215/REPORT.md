# 原10道dev / v2.1图复测（AI-R5-005）

结论：排除作为图门通过或正式QA认证；保留这次完整10题结果、费用、失败轨迹，不换题、不改rubric、不筛选重跑。全量仍未授权。

- 图唯一行数：A007=1；A013/B004/B013/C001/C002/D001/D002/E012/E013=0。
- 定量口径3/8=37.5%；严格数值记录0/2。C001/C002为定性机理案例，不进准确率分母。
- Judge平均输出40.6 token，共10次；原始回复在judge_responses/。
- 单题公开价折算¥0.08295014，总计¥0.82950140；33次调用102185 token，0未知用量。发票和历史9次未知用量仍unknown，费用不能记0。
- A007/A013因重复查询改写标operational_error；2题降级照计分母，不再运行补考。

原始命令：
LANGCHAIN_TRACING_V2=false LANGSMITH_TRACING=false /opt/anaconda3/envs/sib-rag-py311/bin/python scripts/run_r5_graph_retest.py --out-dir outputs/eval/r5/v21-condition-retest-10-20261215 --graph-protocol outputs/eval/r5/v21-condition-retest-10-20261215/protocols/common.json --neo4j-uri bolt://127.0.0.1:37687 --review-entry AI-R5-005

第一次预检因相对审核路径不满足绝对路径绑定而退出，没有run目录或模型请求，日志preflight_relative_path_failure.log保留；解析路径后实际10题仅运行一次。未关闭审核检查。原题库benchmark.jsonl与cost_pilot_10字节相同；item_review沿用原AI-R5-001审核声明，未虚构新的人工验收。

图的真实冒烟与完整43字段绑定见graph_binding_smoke.json，四题行内容如下：

A007: rows=1，measurement_id=443128a64c85ba07，P058，Material=Na4MnV(PO4)3（mentions含γ=1），specific_capacity=45.0 mAh/g，1C，2.75–4.2V，50圈，evidence_id=P058:ef3a79a1598eb466。
原引文：“capacities of γ=0.75 and 1 cathodes rapidly decay from 90 to 75 and 45 mAh/g at 1C rate at the end of 50 cycles”。绑定核验true；目标90未命中，不能把末容量45称作起始90。
A013: rows=0，行内容=[]；98/1C/100圈节点有，但缺明确电压窗口。
B004: rows=0，行内容=[]；精确模板不能表示返回倍率时间顺序；LLM也未得到满足条件的绑定行。
B013: rows=0，行内容=[]；P089温度等请求条件缺失，本轮只补电压，未用题目参数冒填。

同一v2.1图在Neo4j实算average_voltage聚合881条，行绑定通过；多证据不重复扩大测量分母。图查询“有绑定行”只证明快照一致，不证明科学支持或问答目标正确。

查询改写仍256 token/thinking=false；Planner1500/Judge1200，SDK max_retries=0。原7687实例没有导入v2.1，使用37687隔离实例；common协议哈希绑定v2.1文件，检索语料/索引/模型目录与原轮一致。

本轮前后：受保护194文件（含.env、gold、题库和v2.0）SHA不变；84个audit目录7873文件大小/mtime不变，原418个R5文件不变。测试make test在/opt/anaconda3/bin/python 3.13.5下：3003 passed, 14 skipped, 7 warnings in 102.66s；支持环境针对测试110 passed in 2.92s，make lint输出All checks passed!。

剩余：OQ-R5-001/002/003；没有达到≥3/4图命中、A007目标90或specific_capacity联合覆盖≥60%。只改查询和专属引文空电压无法补出缺失测量、温度、样品时间顺序。需另行授权更广泛统一修复，当前停止，不运行正式/消融、test split或GPU训练。
