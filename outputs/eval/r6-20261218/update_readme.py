"""Correct README state and spell out actual Makefile replay side effects."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];p=ROOT/'README.md';s=p.read_text()
replacements={
'当前99图候选/105窗口只通过离线来源与检索通路核验，F017、100图人审和CLIP/VLM正式对照仍未完成；':'既有描述含99图/105窗口，F017缺预测且未补调；100图类型与图注配对、10题CLIP/VLM对照已按AI-R2B-001/002留存于`outputs/eval/r2b/`。qrels与标签为AI辅助，非人工认证；',
'两种S0分别命名，配置字符串未验证在线可用性。':'两种S0分别命名；后续正式配置与真实执行证据以`outputs/eval/r5/batch2-20261216/`为准。',
'正式生成额外要求显式执行旗标、题库及来源绑定的人工审核声明，':'正式生成额外要求显式执行旗标、题库及来源绑定的审核声明（AI辅助须披露并登记），',
'当前只有本地和合成生成验证，\n无正式QA或检索质量结论；快照不代表dense/sparse/CLIP索引完成。':'该入口早期只有本地和合成生成验证；后续批次2正式结果已冻结，完成执行不表示科学质量认证。',
'这只是准备入口：统一稠密/稀疏索引正在CPU编码，全量资源尚未就绪；受控执行另见下节。\nS2源码身份与受控运行工程见后文；真实全量资源/模型验证、正式模型/输出协议冻结、正则数据消融与人审实验仍待完成。\n完整实体链接消融的独立图与受控接线已备，其正式实验仍未执行。':'这是配置准备入口；统一稠密/稀疏索引现已完成。S2及各消融真实执行已收齐，来源协议、资源预检与结果见`outputs/eval/r5/batch2-20261216/`，质量限制按该报告披露。',
'早期真实S3/S4检查因完整索引manifest缺失退出2，无评分输出。2026-12-15全文索引已完成，来源/正则专用Neo4j已验收；后续须重新运行完整资源预检。':'早期真实S3/S4检查因索引manifest缺失退出2。后续全文索引、来源/正则专用Neo4j及批次2资源预检已留存；新执行仍须按对应冻结协议预检。',
'人工/GPU门未授权，微调后置。':'AI辅助审核已有用户授权及登记；GPU/LoRA训练未授权，保持后置。',
'也没有跑正式S2问答。不能用当前工作流关开关后改名替代它。':'该早期探测本身没有跑正式S2问答；后续main_s2已冻结，不能用当前工作流关开关后改名替代它。',
'dense/Hybrid与原版问答的执行工程另见下述入口，真实资源及正式评测仍待验。':'dense/Hybrid与原版问答入口如下；其正式main_s2证据现位于批次2目录。',
'冻结源码不改；接共同评分器/显式引用/逐题记录及后验检查。真实默认入口当前仍因全量索引缺失退出2。':'冻结源码不改；接共同评分器/显式引用/逐题记录及后验检查。早期索引缺失退出2的记录保留；后续正式执行见批次2，勿重跑冻结结果。',
'此为离线工程准备，实际检查仍因完整索引未就绪停止，无正式QA/消融分数。':'该早期工程检查因索引未就绪停止；后续no_entity_linking正式分数已保存在批次2，图版本限制见OQ-R5-005。',
'当前真实256944片段任务仍在运行；工程fixture通过不等于全量索引或QA效果完成。':'全量256944片段索引已完成，位置为`outputs/indices/20261214-registry-bge-m3-v1/index/`（manifest.status=complete）；完成索引不等于QA效果认证。',
'当前候选题表不等于已审核、可正式跑分的benchmark。':'冻结v2题库已由131候选裁决为124题（dev29/test95，verified=1），题面/参考/rubric不可改；批次2已完成646题次，此处命令不授权重跑。',
'model-generated query and domain QA evaluation remain pending.':'later model-generated query/dev diagnostics and formal QA are retained in outputs/eval/r4/ and outputs/eval/r5/batch2-20261216/; these engineering checks alone do not certify scientific quality.',
'R0第一轮70字段意见与分歧已保存，尚未改gold或冻结题库。':'R0后续以r0-final冻结；R5 v2已冻结124题并完成批次2，早期意见不是当前未完成状态。'
}
for a,b in replacements.items():
 assert a in s,a[:60];s=s.replace(a,b)
s=s.replace('旧 R2/test 结果保留为人工签字修订金标准之前的历史结果，快照不会把它们标为当前金标准的最终成绩。','旧R2/test结果仅保留历史口径，不因后续AI辅助金标修订变为当前冻结版最终成绩；不重跑ADR-10历史test。')
s=s.replace('''make reproduce LORA_INPUT_SNAPSHOT=/absolute/path/to/input_snapshot.jsonl''','''make lint
python -m pytest -q
make reproduce \\
  LORA_INPUT_SNAPSHOT="$PWD/outputs/overnight/20261213-182815-249867-r6-ledger-isolated/lora_data/input_snapshot.jsonl" \\
  NIGHT_OUT=outputs/overnight/<全新目录名>''',1)
s=s.replace('''缺失或无效快照会在任何阶段启动前退出。''','''缺失或无效快照会在任何阶段启动前退出。上述本机已有冻结快照SHA256为
`720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a`；
快照内含本机绝对来源路径，换机器须保持相同来源与哈希，不能仅替换成任意JSONL。
尖括号是目录占位符，运行前替换为尚不存在的名称。

| Make target | 实际行为与边界 |
|---|---|
| `lint` | `$(PY) -m ruff check $(LINT_PATHS)`，只检Makefile列出的计划v2模块，不代表全仓所有文件 |
| `test` | 打印解释器后执行`$(PY) -m pytest -q`；软件测试不等于重跑R2/R5 benchmark test |
| `status` | `run_full_extraction.py --status-json`，只读既有抽取状态 |
| `assets` | `export_thesis_assets.py`，复制既有资产到新目录；`ASSETS_OUT`可指定位置 |
| `reproduce` | 原night入口加`--skip-extraction --unique-version`；缓存建图/分析、LoRA候选与来源审计、4组CPU属性模型，成功后导出assets |

`environment.yml`的安装仅含dev；上述研究验证还需显式安装`.[dev,research]`。
可用`make lint PY=/absolute/new-env/bin/python`、`make test PY=...`与`make reproduce PY=...`
绑定同一个新环境，避免make使用其它Python。依赖失败不得借旧环境测试数替代。

**写入范围**：`NIGHT_OUT`不隔离所有写入。原reproduce还会新建`data/kg/v2.0-reproduce-*`，
更新`outputs/overnight/latest.json`，改写HANDOFF/主计划/2026-12-12审计文档及experiment_log的历史状态块，
并进入`lora_data`和`lora_source_audit`。因此在数据只读、历史状态冻结且R7数据准备留待下一步的
AI-R6-001边界下，不能在原仓无保护执行。受保护运行的真实退出码与阻塞以
`outputs/eval/r6-20261218/clean_env_reproduce_status.json`为准；返回2还须区分preview与执行失败，
不能仅凭make返回2宣称preview或复现完成。''')
# Make the literal placeholder safe to copy as a string argument.
s=s.replace('NIGHT_OUT=outputs/overnight/<全新目录名>','NIGHT_OUT="outputs/overnight/<全新目录名>"')
p.write_text(s)
print(f'README_state_replacements={len(replacements)}; make_targets_checked=5')
