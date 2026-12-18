# AI-R6-001 文档差异（相对本步开工快照）

仅修README/DATA_CARD/PROMPT_CARD现态，登记/OQ仅追加，HANDOFF/主计划仅三行。
安装和复现失败原样披露；文档一致性不意味着环境验收。

- `README.md`: +46 / -23
- `docs/DATA_CARD.md`: +39 / -9
- `docs/PROMPT_CARD.md`: +26 / -5
- `docs/HANDOFF_CODEX.md`: +2 / -2
- `docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md`: +2 / -2
- `docs/thesis_planning/2026-12-15-ai-assisted-review-register.md`: +15 / -0
- `docs/thesis_planning/OPEN_QUESTIONS.md`: +15 / -0

```diff
--- before/README.md
+++ after/README.md
@@ -457,7 +457,7 @@
 ```
 
 若需要绑定抽检分母，还须同时提供`--candidate-catalog`、`--predictions`、`--figure-types`、`--run-manifest`。
-当前99图候选/105窗口只通过离线来源与检索通路核验，F017、100图人审和CLIP/VLM正式对照仍未完成；
+既有描述含99图/105窗口，F017缺预测且未补调；100图类型与图注配对、10题CLIP/VLM对照已按AI-R2B-001/002留存于`outputs/eval/r2b/`。qrels与标签为AI辅助，非人工认证；
 不代表替换CLIP或生产图谱已验收。详情见`docs/thesis_planning/2026-12-14-r2b-figure-index-contract.md`。
 
 ### 构建侧材料近邻审核
@@ -499,10 +499,9 @@
 ```
 
 `s0_plan` 保留原计划的 qwen-plus；`s0_common` 与 `s1` 使用共同协议的 primary，
-两种S0分别命名，配置字符串未验证在线可用性。S1仅使用BM25和一次生成，不调用图谱、向量检索、
-重排、HyDE或核验器；无命中直接本地拒答。正式生成额外要求显式执行旗标、题库及来源绑定的人工审核声明，
-并须先获得费用授权。每题原子留存，末尾重验代码/输入/题库SHA，失败题不丢弃。当前只有本地和合成生成验证，
-无正式QA或检索质量结论；快照不代表dense/sparse/CLIP索引完成。
+两种S0分别命名；后续正式配置与真实执行证据以`outputs/eval/r5/batch2-20261216/`为准。S1仅使用BM25和一次生成，不调用图谱、向量检索、
+重排、HyDE或核验器；无命中直接本地拒答。正式生成额外要求显式执行旗标、题库及来源绑定的审核声明（AI辅助须披露并登记），
+并须先获得费用授权。每题原子留存，末尾重验代码/输入/题库SHA，失败题不丢弃。该入口早期只有本地和合成生成验证；后续批次2正式结果已冻结，完成执行不表示科学质量认证。
 详见 `docs/thesis_planning/2026-12-14-s0-s1-controlled-baseline-contract.md`。
 旧 `run_qa_eval.py` 仍保留历史接口，默认会生成回答，不承担正式受控实验入口。
 
@@ -516,9 +515,7 @@
 协议示例与9组候选在`outputs/audit/20261214-r5-workflow-protocol/`，合同见
 `docs/thesis_planning/2026-12-14-r5-workflow-protocol-contract.md`。S3只关闭图工具、保留GraphRAG；
 环境不能覆盖已编译配置。输出不会含凭据明文，模型目录/源文件记录SHA。
-这只是准备入口：统一稠密/稀疏索引正在CPU编码，全量资源尚未就绪；受控执行另见下节。
-S2源码身份与受控运行工程见后文；真实全量资源/模型验证、正式模型/输出协议冻结、正则数据消融与人审实验仍待完成。
-完整实体链接消融的独立图与受控接线已备，其正式实验仍未执行。
+这是配置准备入口；统一稠密/稀疏索引现已完成。S2及各消融真实执行已收齐，来源协议、资源预检与结果见`outputs/eval/r5/batch2-20261216/`，质量限制按该报告披露。
 
 ### 正则结构化数据消融
 
@@ -566,11 +563,11 @@
   --recipe s3 --out-dir /absolute/path/new-check
 ```
 
-早期真实S3/S4检查因完整索引manifest缺失退出2，无评分输出。2026-12-15全文索引已完成，来源/正则专用Neo4j已验收；后续须重新运行完整资源预检。S4要求真实专用Neo4j内容与绑定图完全相符；
+早期真实S3/S4检查因索引manifest缺失退出2。后续全文索引、来源/正则专用Neo4j及批次2资源预检已留存；新执行仍须按对应冻结协议预检。S4要求真实专用Neo4j内容与绑定图完全相符；
 离线捕获导入行的验证不算真实数据库通过。显式引用只计回答使用的来源，组件降级留为失败题，逐题记录写入失败停止后续调用。
 实际生成另需显式执行旗标和题库审核声明，并先满足费用授权；工具不代签审核，声明不独立认证身份。
 嵌套已返回token已接逐次记录，缺失用量/内部HTTP重试/金额仍未知，不记0。
-人工/GPU门未授权，微调后置。本项最初35新增/当时全仓2717通过、6跳过，仅证明软件合同。
+AI辅助审核已有用户授权及登记；GPU/LoRA训练未授权，保持后置。本项最初35新增/当时全仓2717通过、6跳过，仅证明软件合同。
 说明：`docs/thesis_planning/2026-12-14-r5-controlled-runtime-contract.md`；报告：`outputs/audit/20261214-r5-controlled-runtime/REPORT.md`。
 
 ### S2 公开版v0.5源码基线
@@ -585,7 +582,7 @@
 
 默认锁定2026-09-19提交49c7089的335文件及完整Git树；不切换或修改当前工作区，已有目录拒绝覆盖。
 探测禁止模型构造和联网，原版49项工作流测试已通过；没有恢复旧私有模型/数据配置，
-也没有跑正式S2问答。不能用当前工作流关开关后改名替代它。
+该早期探测本身没有跑正式S2问答；后续main_s2已冻结，不能用当前工作流关开关后改名替代它。
 合同：`docs/thesis_planning/2026-12-14-s2-historical-source-contract.md`。
 
 原版还需要旧式抽取输入。可将共同来源语料准备到新目录，再通过未修改的旧版BM25/GraphRAG做本地读取检查（禁止联网/模型构造）：
@@ -598,7 +595,7 @@
 
 实际完整文本为2136篇/256944片段；旧式图输入34942来源测量/1872篇有测量论文，原字段/条件/引文保留。
 旧版不读的字段和原键聚合单独列出，未改源码使其获得v2能力。这只完成共同输入/原生本地组件阶段，
-dense/Hybrid与原版问答的执行工程另见下述入口，真实资源及正式评测仍待验。说明：`docs/thesis_planning/2026-12-14-s2-input-compatibility-contract.md`；
+dense/Hybrid与原版问答入口如下；其正式main_s2证据现位于批次2目录。说明：`docs/thesis_planning/2026-12-14-s2-input-compatibility-contract.md`；
 证据：`outputs/audit/20261214-r5-s2-inputs/REPORT.md`。没有恢复历史私有语料或模型配置。
 
 S2原生受控入口默认只检查资源，不生成回答：
@@ -609,7 +606,7 @@
 ```
 
 原版九节点/Planner/BM25/RRF/GraphRAG/Verify通过明确的共享存储、CPU重排和模型传输适配运行，
-冻结源码不改；接共同评分器/显式引用/逐题记录及后验检查。真实默认入口当前仍因全量索引缺失退出2。
+冻结源码不改；接共同评分器/显式引用/逐题记录及后验检查。早期索引缺失退出2的记录保留；后续正式执行见批次2，勿重跑冻结结果。
 替身执行有独立名称，联调不算正式QA；真正生成须显式开关、来源绑定的人审声明及费用授权。
 说明：`docs/thesis_planning/2026-12-14-s2-controlled-runtime-contract.md`；报告：`outputs/audit/20261214-r5-s2-runtime/REPORT.md`。
 
@@ -623,7 +620,7 @@
 ```
 
 最终图保持34942条原来源测量，每条独立Material，原ID/条件/引文不改；材料sidecar丰富关系不参与。
-此为离线工程准备，实际检查仍因完整索引未就绪停止，无正式QA/消融分数。
+该早期工程检查因索引未就绪停止；后续no_entity_linking正式分数已保存在批次2，图版本限制见OQ-R5-005。
 合同：`docs/thesis_planning/2026-12-14-full-entity-linking-ablation-contract.md`；报告：`outputs/audit/20261214-r5-entity-ablation/REPORT.md`。
 
 ### 本地双路索引的断点构建
@@ -644,7 +641,7 @@
 ```
 
 显式BOUND_HYBRID_INDEX_DIR可接入该索引，默认关闭；BM25语料与两路模型必须匹配。
-当前真实256944片段任务仍在运行；工程fixture通过不等于全量索引或QA效果完成。
+全量256944片段索引已完成，位置为`outputs/indices/20261214-registry-bge-m3-v1/index/`（manifest.status=complete）；完成索引不等于QA效果认证。
 进展、自动落盘/功能检查/文档收尾与边界见`docs/thesis_planning/2026-12-14-bound-index-progress.md`。
 
 ### 研究结果复现（计划 v2）
@@ -660,16 +657,42 @@
 `status` 只读查询当前后处理版本下的研究论文抽取覆盖、剩余数与已记录费用。
 `assets` 不调用模型，复制已有数字账本、评测表、最新图谱统计和分析图、模型卡及解释图到
 `outputs/thesis/assets/<时间>/`；`manifest.json` 记录来源、SHA256和数字口径。
-旧 R2/test 结果保留为人工签字修订金标准之前的历史结果，快照不会把它们标为当前金标准的最终成绩。
-
-```bash
-make reproduce LORA_INPUT_SNAPSHOT=/absolute/path/to/input_snapshot.jsonl
+旧R2/test结果仅保留历史口径，不因后续AI辅助金标修订变为当前冻结版最终成绩；不重跑ADR-10历史test。
+
+```bash
+make lint
+python -m pytest -q
+make reproduce \
+  LORA_INPUT_SNAPSHOT="$PWD/outputs/overnight/20261213-182815-249867-r6-ledger-isolated/lora_data/input_snapshot.jsonl" \
+  NIGHT_OUT="outputs/overnight/<全新目录名>"
 ```
 
 `LORA_INPUT_SNAPSHOT` 必须指向已冻结的逐篇来源快照，含原始manifest/Markdown SHA、教师模型、
 提示词版本和各篇分批预算；入口从快照读取教师配置，禁止用全局分批设置代替精确回放。
 可用 `NIGHT_OUT=outputs/overnight/<新目录名>` 指定新运行目录；已存在目录和符号链接会被拒绝。
-缺失或无效快照会在任何阶段启动前退出。
+缺失或无效快照会在任何阶段启动前退出。上述本机已有冻结快照SHA256为
+`720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a`；
+快照内含本机绝对来源路径，换机器须保持相同来源与哈希，不能仅替换成任意JSONL。
+尖括号是目录占位符，运行前替换为尚不存在的名称。
+
+| Make target | 实际行为与边界 |
+|---|---|
+| `lint` | `$(PY) -m ruff check $(LINT_PATHS)`，只检Makefile列出的计划v2模块，不代表全仓所有文件 |
+| `test` | 打印解释器后执行`$(PY) -m pytest -q`；软件测试不等于重跑R2/R5 benchmark test |
+| `status` | `run_full_extraction.py --status-json`，只读既有抽取状态 |
+| `assets` | `export_thesis_assets.py`，复制既有资产到新目录；`ASSETS_OUT`可指定位置 |
+| `reproduce` | 原night入口加`--skip-extraction --unique-version`；缓存建图/分析、LoRA候选与来源审计、4组CPU属性模型，成功后导出assets |
+
+`environment.yml`的安装仅含dev；上述研究验证还需显式安装`.[dev,research]`。
+可用`make lint PY=/absolute/new-env/bin/python`、`make test PY=...`与`make reproduce PY=...`
+绑定同一个新环境，避免make使用其它Python。依赖失败不得借旧环境测试数替代。
+
+**写入范围**：`NIGHT_OUT`不隔离所有写入。原reproduce还会新建`data/kg/v2.0-reproduce-*`，
+更新`outputs/overnight/latest.json`，改写HANDOFF/主计划/2026-12-12审计文档及experiment_log的历史状态块，
+并进入`lora_data`和`lora_source_audit`。因此在数据只读、历史状态冻结且R7数据准备留待下一步的
+AI-R6-001边界下，不能在原仓无保护执行。受保护运行的真实退出码与阻塞以
+`outputs/eval/r6-20261218/clean_env_reproduce_status.json`为准；返回2还须区分preview与执行失败，
+不能仅凭make返回2宣称preview或复现完成。
 
 `reproduce` 使用现存本地解析、当前版本下逐篇完整成功的抽取输出和教师响应缓存，执行离线建图、
 图谱分析、性能模型训练、蒸馏数据准备及结果快照；无需模型API密钥，也不会下载或调用远端模型。
@@ -704,7 +727,7 @@
 ```
 
 正式test必须显式传入对应题集及`SPLIT=test`，并遵守文档中的冻结与单次评测约定。
-当前候选题表不等于已审核、可正式跑分的benchmark。
+冻结v2题库已由131候选裁决为124题（dev29/test95，verified=1），题面/参考/rubric不可改；批次2已完成646题次，此处命令不授权重跑。
 新QA结果记录题集/评分合同/实际输入SHA、完整引用与已知token用量；缺失用量保留未知。
 每次运行写新目录并保存`run_manifest.json`，已有输出目录拒绝覆盖。
 对两套完整新结果可以离线复算并比较，不会调用模型：
@@ -754,13 +777,13 @@
 
 ### 2026-12-15 graph aggregate provenance
 
-Fixed family statistics now retain complete measurement membership and separate units. Controlled evaluation additionally checks every returned member against the bound graph snapshot; ordinary application results are labelled as self-consistent query results without a complete snapshot claim. Graph-derived statistics use separate aggregate citations and do not automatically credit all contributing publications. Arithmetic/membership and native workflow fixture checks passed. On 2026-12-15, dedicated source and regex Neo4j instances also passed exact whole-graph, restart persistence, all-measurement projection, aggregate membership and fixed-template execution checks; model-generated query and domain QA evaluation remain pending. See `docs/thesis_planning/2026-12-15-graph-aggregate-provenance-contract.md`.
+Fixed family statistics now retain complete measurement membership and separate units. Controlled evaluation additionally checks every returned member against the bound graph snapshot; ordinary application results are labelled as self-consistent query results without a complete snapshot claim. Graph-derived statistics use separate aggregate citations and do not automatically credit all contributing publications. Arithmetic/membership and native workflow fixture checks passed. On 2026-12-15, dedicated source and regex Neo4j instances also passed exact whole-graph, restart persistence, all-measurement projection, aggregate membership and fixed-template execution checks; later model-generated query/dev diagnostics and formal QA are retained in outputs/eval/r4/ and outputs/eval/r5/batch2-20261216/; these engineering checks alone do not certify scientific quality. See `docs/thesis_planning/2026-12-15-graph-aggregate-provenance-contract.md`.
 
 
 本地实库（2026-12-15）：来源行图位于 `bolt://127.0.0.1:7687`，正则对照图位于独立的 `bolt://127.0.0.1:17687`；用户名 `neo4j`，密码仅存本地私有配置。两图全部43,493条测量、45个统计组及全部固定模板实库核对通过。全文索引位于 `outputs/indices/20261214-registry-bge-m3-v1/index/`（Chroma、紧凑稀疏数组与来源SQLite，256,944片段），未切换默认应用配置。详见 `docs/thesis_planning/2026-12-15-neo4j-live-validation.md`。
 
 
-AI辅助审核（2026-12-15）：三类受控QA入口接受显式AI审核声明，记录审核方法、逐题覆盖、来源SHA及中央登记，不将AI结果写成人工签字。统一位置表：`docs/thesis_planning/2026-12-15-ai-assisted-review-register.md`；协议：`docs/thesis_planning/2026-12-15-ai-assisted-review-contract.md`。R0第一轮70字段意见与分歧已保存，尚未改gold或冻结题库。
+AI辅助审核（2026-12-15）：三类受控QA入口接受显式AI审核声明，记录审核方法、逐题覆盖、来源SHA及中央登记，不将AI结果写成人工签字。统一位置表：`docs/thesis_planning/2026-12-15-ai-assisted-review-register.md`；协议：`docs/thesis_planning/2026-12-15-ai-assisted-review-contract.md`。R0后续以r0-final冻结；R5 v2已冻结124题并完成批次2，早期意见不是当前未完成状态。
 # R0 冻结与敏感性报告口径（2026-12-15）
 
 当前金标版本固定为 data/gold/versions/r0-final-20261215-v1/，616条测量、112条具体材料/电极配方；审核为AI辅助审核，登记AI-R0-008/009。用户决定107条科学来源歧义（93样品归属、14来源口径）带病冻结，不再逐条收口；保留不等于科学认证，12项材料问题与全篇漏标召回限制也未消失。
--- before/docs/DATA_CARD.md
+++ after/docs/DATA_CARD.md
@@ -1,7 +1,36 @@
-# Data card: sodium-ion cathode performance database (draft)
-
-Filled in as the corpus is frozen; numbers come from `data/processed/corpus_summary.json`
-and `data/kg/<version>/kg_stats.json`, never typed by hand.
+# Data card: sodium-ion cathode performance database
+
+Current snapshot checked on 2026-12-18 (AI-R6-001). Sources are the frozen files below;
+the dated 2026-12-13/14 engineering entries describe their historical state, not current gates.
+
+- Corpus: **2,253 primary papers**, 2,268 registry entries including 15 duplicate copies;
+  source: `data/processed/corpus_summary.json`. The 1,934 research-paper extraction pool
+  and 2,136-paper retrieval snapshot are different denominators.
+- Gold: **30 papers (dev 5 / test 25), 616 measurements (dev 116 / test 500)**,
+  frozen at `data/gold/versions/r0-final-20261215-v1/`. The 107 scientific ambiguity IDs
+  represent 92 retained rows and 15 already excluded records: report **616 / 524**
+  sensitivity scopes together. This AI-assisted freeze is not scientific certification.
+- R5: **124 verified questions (dev 29 / test 95)** in `data/benchmark/v2/`.
+  Formal batch 2 retained all 646 executions across 14 groups; main quality denominators
+  are 92 / 75 after excluding 3 mechanism cases from test 95 / 78 scopes. Mechanism is
+  qualitative only. Source: `outputs/eval/r5/batch2-20261216/summary.json` and tables.
+- Structured graph: **v2.4-material-hygiene, 51,091 nodes / 106,626 edges /
+  34,942 measurements**, from its `nodes.jsonl`, `edges.jsonl` and `manifest.json`.
+  S3/S4 bind v2.4; frozen S2 still binds v2.2, a system/graph-version confound
+  disclosed in OQ-R5-012. Graph provenance is not measurement correctness.
+- R4 component dev diagnostic: fixed C1, **5 rounds**, ok counts **15,13,13,14,14 / 29**;
+  correct counts **6,10,6,7,7 / 26** (3 mechanism questions excluded).
+  Report count mean ± sample SD: **13.8 ± 0.8366600265** and **7.2 ± 1.6431676725**;
+  ranges 13–15 and 6–10. Source: `outputs/eval/r4/repeat-20261218/repeat_summary.json`.
+  These are n=5 descriptive statistics on development questions, without causal or
+  generalization claims; no best-round selection. OQ-R4-002 remains open.
+- Review disclosure: triple precision **148/200**, Wilson 95% **[0.6751, 0.7959]**
+  (`outputs/kg_quality/v2.0/score.json`, AI-R5-005); figure type agreement **88/100**
+  (`outputs/eval/r2b/figure_type_ai_review.json`, AI-R2B-001). Both are AI-assisted
+  reviews, not human annotations; quality certification remains false.
+- Full text index: complete **256,944 chunks**, Chroma + sparse arrays + SQLite at
+  `outputs/indices/20261214-registry-bge-m3-v1/index/manifest.json`; completion alone
+  does not establish retrieval quality or a change to the default application settings.
 
 - **Graph-query row binding (2026-12-14)**: controlled returned rows are compared with
   the bound graph's actual measurement/material/evidence/publication chain, scalar fields,
@@ -149,14 +178,15 @@
 - **Known limits**: values only from text, tables and captions (figure-only values are out of
   scope in v1); abbreviations unresolved by the paper stay paper-scoped; extraction F1 and graph
   precision are reported with confidence intervals in the thesis, not asserted here.
-- **Gold standard**: `data/gold/` (30 papers, 572 measurements; dev 102 / test 470).
-  Existing signed corrections were applied on 2026-12-12. Conditions still differ on 51 of
-  113 reannotated matched records; the gold dataset is not frozen. Reported F1=1.000 is
-  reconciled value/material agreement and does not measure condition agreement or original blind IAA.
+- **Gold standard**: `data/gold/versions/r0-final-20261215-v1/` (30 papers,
+  616 measurements; dev 116 / test 500; paper split dev 5 / test 25). Frozen with
+  disclosed scientific ambiguities, using AI-assisted review (AI-R0-008/009).
+  Historical 572-row results and reconciled F1=1.000 are not scores on this freeze;
+  neither establishes condition agreement or original blind IAA. Use both 616/524 scopes.
 - **Processing version**: `r2_integrity_v1` records batch failures explicitly, checks the
   value in the source block, and preserves small-magnitude values during deduplication.
   Grounding does not establish that a value belongs to the correct material and conditions;
-  graph precision still requires a human triple audit. Historical outputs remain preserved.
+  the existing AI-assisted 200-triple review does not substitute for independent human certification. Historical outputs remain preserved.
 
 - **Numeric-grounding diagnostic (2026-12-13)**: four frozen rows were linked to
   exact source hashes and three PDF pages. Visible numbers include two range endpoints;
--- before/docs/PROMPT_CARD.md
+++ after/docs/PROMPT_CARD.md
@@ -5,7 +5,8 @@
 | extract_v1 | `backend/infrastructure/ingestion/llm_extraction/prompts/extract_v1.md` | historical extraction baseline | gold **dev** split only |
 | extract_v2 | `backend/infrastructure/ingestion/llm_extraction/prompts/extract_v2.md` | frozen teacher measurement extraction | gold **dev** split only; test A–D already executed, no test-driven prompt tuning |
 | screen_v1 | `.../prompts/screen_v1.md` | research / review / off-topic classification | spot-check sample |
-| figure_v1 | `.../prompts/figure_v1.md` | 图表理解：图类型、坐标轴、数据点读数 | 未调优（需先人工标注 100 张图的类型与读数） |
+| figure_v1 | `.../prompts/figure_v1.md` | 图表理解：图类型、坐标轴、数据点读数 | 100张图类型已有AI辅助标签（AI-R2B-001）；不是人工标注，读数未认证 |
+| Text2Cypher C1 | `backend/infrastructure/tools/text2cypher.py` SYSTEM_PROMPT/FEW_SHOT + ontology schema | 单组件只读查询；固定2条例子 | 仅dev29开发；AI-R4-003/004，不用于重跑R5/test |
 
 Every output row records `model` and `prompt_version`; the response cache key includes both, so
 changing a prompt can never silently reuse old results. Known failure modes are appended here
@@ -17,9 +18,29 @@
 metrics remain stored under their original gold/processing assumptions; any corrected
 offline scoring must be written to a new run and disclosed.
 
-Known limits: grounding checks lexical/numeric support, not material/condition attribution;
-figure descriptions are not yet integrated into the production index; visual accuracy and
-human triple precision have not been measured.
+Known limits: grounding checks lexical/numeric support, not material/condition attribution.
+The optional figure-description index exists; it has not replaced the production default.
+Figure-type and triple scores now have AI-assisted review evidence (88/100 and 148/200);
+independent human-reviewed precision and figure numeric-reading accuracy remain uncertified.
+
+## 当前 Text2Cypher C1（2026-12-18，AI-R6-001 核对）
+
+SYSTEM_PROMPT SHA256: `339b69ea300d34fd3d90e2d478b15c43603aecd483e2410283f32c944f312f28`。
+来源：`outputs/eval/r4/repeat-20261218/text2cypher_execution_freeze.json`；
+文件内code SHA绑定生产组件、ontology与评分器。模型为`qwen4-max`，temperature=0.0，
+disable_thinking=true，max_output_tokens=4096，max_repairs=1；配置与AI-R4-003相同。
+C1恢复AI-R4-001原提示词、2条few-shot和原schema文本（未写mentions数组提示），
+保留AI-R4-002的invalid_output契约、显式null和来源限定gold formula评分。
+
+已识别失败模式：模型返回JSON数组/结果行而非含cypher键的单一对象；
+call_json默认最多2次JSON重试耗尽后记invalid_output，不能当正确拒答。
+仅对象`{"cypher": null}`才为显式unanswerable；成功查询无行另按冻结评分规则核对。
+一次call_json计一次逻辑attempt，内部API重试另逐请求记用量，两个计数不能混报。
+Material.mentions为数组但C1提示未说明，直接toLower数组的Neo4j类型错误仍是已知限制；
+本步不据此调整提示。五轮结果用均值±样本SD与逐轮明细，不择优、不据单轮归因；
+见`outputs/eval/r4/repeat-20261218/repeat_summary.json`及OQ-R4-002。
+
+以下2026-12-14段落是当日工程记录；当时的“未评测/待冻结”不覆盖批次2和AI-R4-004的后续证据。
 
 
 ## 2026-12-14 查询与核验说明
@@ -61,4 +82,4 @@
 
 参数化模板的case_sensitive_units只作用于查询数值解析，不是extract_v2或默认grounding的新版本。
 模板拒绝负条件、非有限/下溢数及未知单位，不把不支持的条件静默丢掉。
-所有prompt效果结论仍待独立的人工/模型评测；原test结果和旧缓存保留。
+当前R5正式结果与R4 dev五轮诊断均已有冻结证据；AI辅助评价和开发集诊断仍不构成独立人工认证。原test结果和旧缓存保留。
--- before/docs/HANDOFF_CODEX.md
+++ after/docs/HANDOFF_CODEX.md
@@ -1,7 +1,7 @@
 # 当前交接与夜间执行入口
 日期：2026-12-18
-当前批次：5（诊断）（AI-R4-004 C1固定配置dev29五轮重复采样；完成即停）
-剩余待决项数：21（OQ-R4-002未撤；只报波动范围，不进入批次6）
+当前批次：6（第一步）（AI-R6-001 全新环境安装与文档一致性；远端 CI 待连通）
+剩余待决项数：23（新增OQ-R6-001/002；本步收尾，不进入第二步）
 
 ## 2026-12-15 当前入口：617测量/112材料工作版（AI-R0-007）
 
--- before/docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md
+++ after/docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md
@@ -1,7 +1,7 @@
 # 系统补强计划 v2：可验证抽取 × 可溯源知识图谱 × 工具增强智能体
 日期：2026-12-18
-当前批次：5（诊断）（AI-R4-004 C1固定配置dev29五轮重复采样；完成即停）
-剩余待决项数：21（OQ-R4-002未撤；只报波动范围，不进入批次6）
+当前批次：6（第一步）（AI-R6-001 全新环境安装与文档一致性；远端 CI 待连通）
+剩余待决项数：23（新增OQ-R6-001/002；本步收尾，不进入第二步）
 
 ## 2026-12-15 R0首个整合工作版与19项裁决完成（AI-R0-007）
 
--- before/docs/thesis_planning/2026-12-15-ai-assisted-review-register.md
+++ after/docs/thesis_planning/2026-12-15-ai-assisted-review-register.md
@@ -404,3 +404,18 @@
 产物：outputs/eval/r4/repeat-20261218/下repeat_guard.json、text2cypher_execution_freeze.json、round-01..05/、repeat_summary.{json,md}、budget_live.json、ledger_provenance.json、verification.{json,log}、verify_repeat.py、make_test.log、ruff.log、project_ruff.log。新增runner=scripts/eval_text2cypher_dev_repeat.py；运行命令为/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/eval_text2cypher_dev_repeat.py execute（已执行，一次性封存，勿重跑）；只读复核命令为/opt/anaconda3/envs/sib-rag-py311/bin/python outputs/eval/r4/repeat-20261218/verify_repeat.py。numbers_detail.csv仅追加、numbers.csv不变。
 
 旧验证器披露：本轮新目录出现前以verify_fix2.verify()只读运行通过，记录verify_fix2_before_repeat.json。旧验证器还固定整个R4路径集合、精确账本末尾及旧状态行，因此新目录/授权追加后其原断言不再适用；verify_repeat原样运行并记录该失败，再以旧产物SHA、旧账本前缀及C1代码/提示词原SHA独立复核。未改旧verifier或快照，也未重写旧verification文件。完成即停，待决项21，不进入批次6。
+
+
+## AI-R6-001 — 本机全新环境安装、文档一致性与质量门清点（2026-12-18）
+
+授权范围与结论：采纳本步真实安装/验证失败证据和文档修正；保留依赖约束及生产代码原值并写理由；排除干净环境验收通过、远端CI通过、最终tag或R7已启动主张。review_method=AI辅助审核，review_entry=AI-R6-001；不是人工标注。完成即停，不进入批次6第二步。
+
+独立环境：/opt/anaconda3/bin/conda create --yes --name sib-rag-clean-20261218 python=3.11 pip返回0，新环境Python3.11.18/pip26.2.2；未修改既有sib-rag-py311环境。按README用新解释器执行python -m pip install -e '.[dev,research]'，pypi.org连接超时，构建依赖setuptools>=72下载失败，返回1（296.292秒）。完整原始错误见clean_env_install.log；索引不可达不能推断版本不存在，不降低约束或借用旧环境。
+
+实际验证：make lint PY=/opt/anaconda3/envs/sib-rag-clean-20261218/bin/python返回2，No module named ruff；同解释器-m pytest -q返回1，No module named pytest，测试未加载、无passed/skipped统计，不引用旧3143通过冒充本次成绩。make reproduce使用已冻结1934篇快照（sha256=720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a）与全新NIGHT_OUT，由外部文件保护仅允许写该新目录并禁止联网；原target未改。首次写旧latest.json被拒绝，PermissionError，make返回2、完成阶段0、preview=false；未启动建图/LoRA候选/来源审计/CPU训练。副作用边界与快照绝对路径要求已写README。
+
+文档核对：离线读语料汇总2253篇、30篇gold(5/25论文、116/500测量)、R5 verified124题(29/95)、v2.4图51091节点/106626边/34942测量；DATA_CARD纠正572旧数与未冻结现态，保留日期历史记录并说明适用时间。PROMPT_CARD补当前C1 sha339b69ea300d34fd3d90e2d478b15c43603aecd483e2410283f32c944f312f28、qwen4-max/temperature0/disable_thinking=true、JSON数组invalid_output失败模式及五轮描述性口径；不改prompt或评分。README核对reproduce/lint/test/assets/status五target、安装extras与写入范围，纠正过时索引/题库/正式执行状态。R4五轮每轮及均值±样本SD均引用旧产物，不重跑、不宣称根因。
+
+质量门：quality_gates.json记录conda创建pass、完整安装/lint/pytest/reproduce为fail、文档一致性pass、remote_CI=not_run（10.12.1.182不可达）、tag状态not_created、R7状态not_started；clean_environment_acceptance=fail，quality_certified=false。新增OQ-R6-001网络安装与OQ-R6-002复现写入边界，待决21→23；原OQ不改。HANDOFF/计划仅状态三行变更，历史段落冻结。
+
+费用与产物：本步模型API=0、GPU=0、模型费用0，历史供应商账单仍unknown，未将未知记0。numbers.csv不动；numbers_detail.csv仅追加本步3行，来源quality_gates.json，前缀与指针见ledger_provenance.json。新产物在outputs/eval/r6-20261218/；仅受保护reproduce状态在outputs/overnight/r6-clean-20261218-ai-r6-001/status.json。复核命令：/opt/anaconda3/bin/python outputs/eval/r6-20261218/verify_r6_step1.py；逐项检查.env、数据/生产代码/旧R4/R5/audit、旧环境不变、无新usage、日志返回码、允许文档差异、账本仅追加与无tag。未运行远端CI/benchmark test/R5/第二步，未调用付费模型。
--- before/docs/thesis_planning/OPEN_QUESTIONS.md
+++ after/docs/thesis_planning/OPEN_QUESTIONS.md
@@ -832,3 +832,18 @@
 
 处理结果追加（2026-12-18，AI-R4-004）：保留原值并写理由。C1固定配置五轮重复采样的观察结果为：完整轮5/5，执行题次145/145；round-01 ok=15/29、correct=6/26；round-02 ok=13/29、correct=10/26；round-03 ok=13/29、correct=6/26；round-04 ok=14/29、correct=7/26；round-05 ok=14/29、correct=7/26。ok计数均值=13.8、样本SD=0.8366600265340756、范围=13–15；correct计数均值=7.2、样本SD=1.6431676725154984、范围=6–10。5轮ok范围未同时覆盖AI-R4-001的18/29与AI-R4-002的7/29；如实保留，不作额外因果结论。仅n=5描述性统计，不能证明根因，OQ-R4-002未撤。
 范围对照只依预注册口径如实记录，不把波动归因于任何单一因素；没有改变prompt、契约或评分。依据：outputs/eval/r4/repeat-20261218/repeat_summary.{json,md}及各round-XX/summary.json、questions/、usage/。本条未撤，剩余待决21；完成即停，不进入批次6。
+
+
+## OQ-R6-001 — 干净环境构建依赖下载被网络阻断（AI-R6-001）
+
+结论：保留原值并写理由。保留本轮安装及验证失败，不降低依赖约束、不修改代码、不借用旧环境测试结果；排除本机干净环境已验收主张。
+依据：outputs/eval/r6-20261218/clean_env_install.log、install_status.json及clean_env_versions.txt。独立conda环境sib-rag-clean-20261218创建成功，Python3.11.18、pip26.2.2；按README运行python -m pip install -e '.[dev,research]'，pypi.org:443连接超时，5次默认重试后构建依赖setuptools>=72下载失败，pip返回1。日志中的No matching distribution来自不可达索引，不能据此判断包版本不存在。
+处理：仍以新环境实际执行make lint与python -m pytest -q，分别因No module named ruff/pytest返回2/1；检查器/测试未实际加载，无通过统计。原始sib-rag-py311环境不动，本轮模型API=0、GPU=0、模型费用0。
+后续决策范围：恢复该机包仓库网络，或另行指定可访问且不改变依赖约束的包源/完整离线wheel来源后，方可另批继续安装验收。本步不改变网络配置或依赖基线，继续文档核对并停止于第一步。
+
+## OQ-R6-002 — reproduce入口写入范围与第一步只读/R7边界冲突（AI-R6-001）
+
+结论：保留原值并写理由。保留原入口及受保护运行的实际失败；排除复现完成和preview主张，不擅改脚本、数据或历史状态，不开展R7数据准备。
+依据：Makefile的reproduce与scripts/run_research_night.py的save_state/main；outputs/eval/r6-20261218/clean_env_reproduce.log、clean_env_reproduce_status.json及reproduce_readonly.sb。已冻结快照为outputs/overnight/20261213-182815-249867-r6-ledger-isolated/lora_data/input_snapshot.jsonl，sha256=720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a（1934篇）；新NIGHT_OUT=outputs/overnight/r6-clean-20261218-ai-r6-001。
+处理：以新环境真实执行未修改make reproduce，子进程树禁止联网，项目内仅允许写新NIGHT_OUT。首次save_state写既有outputs/overnight/latest.json即被文件保护拒绝，PermissionError，make返回2、底层Error1，完成阶段0、preview=false；不能把make的通用错误码2冒充部分覆盖preview。未到达建图、LoRA候选/来源审计或CPU模型阶段。即使网络安装恢复，原入口仍会写data/kg/、四份历史状态块及R7候选，NIGHT_OUT不隔离这些副作用。README已明确该真实行为和冻结快照路径。
+后续决策范围：第二步需明确允许的隔离工作副本/入口改造范围，以及R7准备是否获准；本步不改生产入口或解除文件保护。远端CI仍not_run（10.12.1.182不可达），未创建v1.0-thesis。
```
