# 系统补强计划 v2：可验证抽取 × 可溯源知识图谱 × 工具增强智能体
日期：2026-12-18
当前批次：6（第三步）（AI-R6-003 声明lxml依赖与干净环境复测；仅本地提交，不push/CI/tag）
剩余待决项数：21（OQ-R6-003按实测结案；完成即停）

## 2026-12-15 R0首个整合工作版与19项裁决完成（AI-R0-007）

审核工作版已实际写入data/gold/versions/ai-assisted-20261215-working-v1/：617测量（dev116/test501）与112具体材料/电极配方；2未展开系列组及12材料开放/部分问题保留。617=572−19+64，另1候选并入P092-G0511，14候选未定单列；原100既有未定全部保留在617中，没有静默缩小这些难例分母。19排除/替换已按规范作AI辅助裁决：8联合行对应18单样品、1重复归并、3质量基准、4属性支持、3钾体系；原始记录全保留。裁决是当前规范下的AI判断，非真人签字或独立科学认证。

保留3条P084钠测量联动作者近似合成态式，4排除项未恢复；P093的106与108±3相容，去重/质量口径仍未定。103输入SHA、2050次来源锚点、全部旧/候选去向、112材料及数值规范化重复组0通过；两脚本Ruff/编译通过，无产品代码改动。本批API/网络/GPU均0。默认data/gold/仍572测量/0材料、旧test不动；本工作版不是已批准冻结金标，不能用617代替原分母直接报告效果。报告与剩余项见工作版REPORT.md，中央登记AI-R0-007。下一步100/14实质裁决、全篇漏标、保留提案批准及冻结后联动R2/R5，R0整体未完成，GPU训练/LoRA微调仍同属未授权R7。

## 2026-12-15 执行方向核对与优先级纠偏（当前接续顺序）

对照原§1成功标准、§5阶段验收与当前文件，存在执行重心偏移：工程护栏、来源绑定和审计材料投入过多，R0金标定稿、R5正式对照/消融及R3b/R4b科学验收推进偏慢。原计划要求的可验证抽取、Neo4j溯源图谱与工具增强问答仍为主线；不能用工程产物数量、测试数量或候选包完成代替科学验收。当前§10为14/23项勾选（60.9%），仅为按现有条目范围的清单统计，不是工作量或论文可交付完成率；本次不改验收标准或勾选。现场核对materials.csv仍0条、正式benchmark的dev.jsonl/test.jsonl尚不存在，recommend()仍返回not_rankable。

后续优先级固定如下：
1. 收口当前R0材料补证批次，再处理100条既有未定、19条排除/替换建议、14条候选未定以及全篇漏标复查；把已支持提案实际版本化整合，形成保留歧义与排除理由的明确数据版本。无法补证的项继续公开保留，不猜值、不随意删除，也不以缩小原范围换取完成。
2. 据该版本联动R2参考与R5答案，补齐原200题A–E结构及审核/rubric，冻结评测协议；执行S0–S4、计划消融、显著性与失败案例。其他不依赖R0的既定来源审核可继续，不再默认新建同类复核包。
3. 推进R1筛选、R2b图像、R3实体/三元组、R3b同holdout对照与SHAP、R4查询、R4b对照来源/案例/留出等剩余验收，再完成R6干净环境与最终资产。工程侧优先处理阻塞上述验收或影响结果正确性的问题；新增工作须对应原验收缺口，减少重复加固。
4. 全部代做来源判断继续明确记录为AI辅助审核。GPU训练与LoRA微调仍为同一个R7任务，保持未授权；必要千问模型调用已获授权，记录真实用量、未知账单不记0。

当前AI-R0-006已完成限定范围的材料补证裁决与验证（见下）；候选仍未应用，R0整体未完成。接续进入测量未定项的实际裁决与数据版本整合。

## 2026-12-15 材料缺证补证批次收口（AI-R0-006）

19项材料候选30字段已更正：P058五样品补明R-3c；P084补作者近似复合式及仅PB相fcc，明确基底氧化、不冒称精确实测；P0141三对照补掺杂元素但完整式仍空。P0114/P0180来源写法差异、P0217氧量未知继续披露，不能称科学矛盾消除。原17问题当前2补证、2差异保留、1已知未知、1部分/11开放，仍12项开放或部分开放；112具体样品/配方与2未展开系列组保持，formula/路线/结构空值17/10/4。

报告outputs/audit/20261215-r0-material-source-followup/REPORT.md；649保护文件、30字段精确重放、9处PDF重提文本、4页像素、112行CSV及21网络收据验证通过，64产物SHA已存。21次公开HTTP仅2次元数据200，有效SI PDF0；科学修正全据原本地PDF。P084七测量仅登记联动，不改变原排除建议。统一登记AI-R0-006，候选未应用/未冻结、R0未完成。本批模型API0/GPU0；历史模型账单未知。

## 2026-12-15 R0材料来源盘点首轮覆盖30篇（AI-R0-005）

已按原PDF的样品定义、合成及结构段形成30篇材料盘点：112条具体样品/电极配方（层状52、聚阴离子26、PBA34，含5条同主体电极配方与3条未洗混合物），另2个未展开组成系列组不进入材料候选CSV。114项/1140字段、157精确PDF锚点及CSV/身份/空值理由检查通过；原156源、原378审核产物和30输入不变，7类篡改反例被拒。结果 `outputs/audit/20261215-r0-material-source-review/REPORT.md`，统一登记AI-R0-005。

仍有17项材料开放问题；具体记录18个formula、10个路线、5个结构字段留空，不能补造。P0162的77样品/11组成未全枚举，P0131其他Ca/Ti配对及P0141三个对照组成待补证；30篇有盘点不等于全材料召回认证。原materials.csv仍只有表头，本轮独立提案未应用/冻结，R0未完成。下一步补充来源/未定项和全篇测量漏标，之后版本化应用并联动R2/R5。专项Ruff/编译与只读验证通过，无产品代码改动、未重跑全仓。本轮API0/GPU0；GPU训练与LoRA微调仍为同一未授权R7任务。

## 2026-12-15 R0候选79条来源二审覆盖完成（AI-R0-004）

R0的79条漏标/替代候选已全部形成来源二审结论：64条有来源支持待版本化整合、14条未定（来源/重复上下文7，样品归属7）、1条提议并入既有P092-G0511；不再有60条待二审。新审核71条、承接AI-R0-003的8条并重验绑定。补齐17列/原辅助表或已绑定补录引文，修正34处条件；P073补明PPy包覆并清除非精确120圈，P093的106与108±3相容，改为报告口径/去重未定而非断言科学矛盾。1343字段、199处精确PDF锚点和79个数字存在性检查通过，156源不变；机器检查不证明科学判断独立正确。结果在outputs/audit/20261215-r0-full-source-review/candidate_adjudication_v1/，统一登记AI-R0-004。全部未应用/冻结；既有572提案中的100未定和19排除/替换、材料表与全篇召回仍待收口，R0未完成。本轮API0/GPU0；GPU训练/LoRA微调仍同属未授权R7。

## 此前阶段：既有572条审核提案覆盖完成，候选状态以本文顶部为准

30篇/572条既有金标均已形成逐17列AI辅助来源审核提案：453条常规提案、12条来源冲突未定、88条样品/条件归属未定、19条排除或替换建议；既有记录待初审0条，但不是572条已批准。首轮另79条漏标/替代候选：60条可引用新增提案、8条原需辅助表补录、11条原未定；后续二审以有效工作队列为准。156绑定来源文件不变，2259处精确PDF文本锚点和覆盖/字段检查通过。coverage_complete_v1/已导出30篇概览、572条提案、100条未定、19条排除/替换、79条候选五份CSV，均显式AI辅助审核且未应用；报告见outputs/audit/20261215-r0-full-source-review/REPORT.md。材料表仍为空，全篇召回、未定项/候选裁决及版本化应用/冻结继续，R0未完成。本批新增API0/GPU0；GPU训练与LoRA微调仍为同一个未授权R7任务。

候选二审后续（AI-R0-003）：原需辅助表补录的8条已补齐2篇/3个PDF逐字片段，逐项二审为5条有来源支持待版本化整合、3条样品归属未定；P0171最快比较只能认证最大值，不能为其余三项配对背书。79候选当前有效队列：60条原常规提案待二审、5条来源支持待整合、14条未定（来源7/归属7）。首轮JSON/CSV与原辅助表不覆盖，结果和24精确锚点验证见outputs/audit/20261215-r0-full-source-review/sheet_addenda_v1/REPORT.md及effective_candidate_queue.csv。既有572条中的100未定另计；本批API0/GPU0，原gold仍未应用或冻结。

其余24篇/531条千问意见已收齐：24次真实API，input829002/output234589/total1063591 token，实际金额未知；每篇一次、SDK retries=0，无失败重复付费。23篇返回记录列表，本地仅恢复外层，缺失的论文问题/漏标集合仍记缺失；1篇P096有一条冗余条件自相矛盾（null与500），原始失败保留，未自动批准。389条意见的全部引文能按严格NFKC/空白定位，142条至少一处未通过，不能据此当科学错误率；所有意见继续与最终裁决分开，不把模型回复收集称为572条已审。旧70条件裁决应用版本、原复标与旧实验保持。GPU训练/LoRA微调仍为同一未授权后置任务。


## 2026-12-15 R0完整来源审核已启动（AI-R0-002）

在70条件争议收口后，已绑定全部30篇/335页PDF/572条金标及156来源文件，继续完整科学来源与样品/条件审核。现已逐17列审核6篇/41条，531条继续；31条形成常规提案、5条提议排除（钾体系/未支持ICE属性/非正极质量能量密度），5条来源或样品顺序未定。另14条漏标候选中4条未定，其余仍需完成引文补充及应用检查；全部提案尚未回写。156源文件不变、170处原文锚点/格式/候选覆盖检查通过，报告 `outputs/audit/20261215-r0-full-source-review/REPORT.md`。另确认 `materials.csv` 只有表头，材料级标注未完成，列入R0待办。本轮新增API0，未启动GPU；不是全量批准或gold冻结。


## 2026-12-15 R0条件争议AI辅助裁决已应用

51对记录的70个争议字段已逐项完成AI辅助裁决：17项保留、53项修正；10对标签保留当前显示写法及全电池/电解液体系区分。已更新 `data/gold/measurements.csv` 与5篇对应草稿，51行均注明 `AI辅助审核 AI-R0-001`，原annotator及5份原复标CSV保持。新目录 `outputs/audit/20261215-r0-ai-assisted-review/adjudication_v1/` 保存70项结论/137个精确PDF文本锚点、修改前快照、逐行/逐文件前后SHA、5处完整引文替换及9条R5候选参考联动；原82份第一轮产物逐字不变。

全部572行/30篇格式与引文检查、草稿与合并一致性、dev102/test470与非目标行不变检查通过；25项相关测试通过。无需新增模型调用，GPU未启动。完整审核方法和实际改动见统一登记 `2026-12-15-ai-assisted-review-register.md` 的AI-R0-001及 `2026-12-15-r0-condition-adjudication.md`。**本项只收口这70个条件与10对标签争议；572条完整科学来源/样品归属审核、gold正式冻结及R0其余验收仍未完成。** 旧条件差异表/原复标IAA与旧test结果保留为历史，不重写成新结果；R5候选尚未因参考联动而批准。GPU训练/LoRA微调为同一个R7后置任务，保持未授权。


## 2026-12-15 AI辅助审核第一轮与评测审核协议完成

已新建统一登记 `2026-12-15-ai-assisted-review-register.md`，集中记录实际AI审核的源、结果与应用位置。R0的5篇/51对/70条件已完成第一轮双模型来源复核（第一模型完整59字段、第二模型70）；发现17字段取值分歧，Codex按冻结规范与原文单独给出12字段裁决建议，58字段最终裁决和10对样品标签策略继续处理。原句/页码不匹配和P082首模型缺项保留，未自动放行；gold与旧test未改、未冻结。报告`outputs/audit/20261215-r0-ai-assisted-review/REPORT.md`，浏览`round1_overview.csv`；11次调用累计594859 token，实际账单金额未知。

S0/S1、原版S2、S3/S4和消融已支持显式AI辅助审核声明，记录human_review_declaration_supplied=false，逐题完整审核/题库与来源SHA/中央登记/执行前后漂移检查通过；未解决题目不能混入已批准题库。不伪造真人身份或人工IAA。新增20项，相关127项通过，最终全仓2977 passed/6 skipped（84.10秒）；Make lint和范围Ruff通过。合同`2026-12-15-ai-assisted-review-contract.md`。GPU LoRA微调训练作为同一个R7任务暂不执行；其他计划继续。

## 2026-12-15 真实受控资源预检通过与AI辅助审核授权

S3/S4/regex_data均由原生CLI实际预检通过：共同256944片段Chroma/稀疏索引、本地编码器/重排/实体模型真实CPU推理、图像索引查询和对应独立Neo4j整库精确核对完成；S3按配方无需图查询库。状态resources_verified_generation_not_started，0外部网络尝试/0生成API，无QA分数。报告`outputs/audit/20261215-r5-live-resources/REPORT.md`。

最新用户授权：除GPU训练和微调外继续全部计划，由AI完成需人工判断的工作并如实记录为AI辅助审核；必要模型付费调用可直接执行。统一登记文件`docs/thesis_planning/2026-12-15-ai-assisted-review-register.md`，每次记录输入、出处、结论、歧义、实际改动与调用用量；不得伪造真人签字或把AI意见称独立人工盲评。当前先复核51对金标条件争议，未修改gold或旧test。

## 2026-12-15 Neo4j 真实本地数据库验收完成

Neo4j 5.26.35 已运行：来源图 `bolt://127.0.0.1:7687`（51,110节点/106,666关系/34,942测量），正则对照图在独立 `17687` 端口（40,553节点/79,637关系/8,551测量）。两图连续导入两次后全部节点/关系属性与绑定JSONL一致；重启后再次全库核对、全部43,493条测量投影、来源6属性36组/正则2属性9组的完整统计成员及独立SQLite算术均通过。两库各6类模板真实EXPLAIN/执行/筛选排序检查通过、7唯一约束/12索引ONLINE；掺杂模板因输入没有DOPED_WITH返回0，不代表掺杂质量通过。505保护文件不变，0模型API/GPU，默认应用配置未切换。合同 `2026-12-15-neo4j-live-validation.md`，报告 `outputs/audit/20261215-neo4j-live/REPORT.md`。

全文256,944片段编码与Chroma/CSR/来源目录于2026-12-15 08:04自动完成，全分片回放和4条实际检索/引用冒烟通过；manifest SHA `a75cbeeff354842b81bef38e2f012621ed94b328d4f29ed850a1c397c66be4db`。旧编码/等待进程已成功结束，无需重启；功能通过不等于相关性或正式QA通过。

后续授权（2026-12-15）：用户允许按计划直接进行必要付费模型调用，逐次记录用量与费用；AI可对51条金标条件争议给出带出处的逐项建议，记录为AI辅助复核，不能填成人工签字或自动冻结金标。AI辅助来源审核已获授权，结果需披露审核方式并保留歧义，不能伪填真人签字；GPU训练门保持未授权、微调最后。下一项为实际受控资源预检与开发联调，正式评测仍须满足明确审核与冻结合同。

> 项目根目录：`/Users/houdengke/Downloads/develop/sib_ckg`
> 编写日期：2026-11-07；最近同步：2026-12-14注册表检索快照/S1接线、R5结果绑定/配对比较、R3构建侧BGE-M3近邻/受审转换及R2b独立索引/100图来源复核；此前包括全量 R2、v2.0 图谱、R3b全语料正则候选清点、R2b全语料图像清点及99/100千问候选描述、R3b fit-only五折家族候选比较、R4本地真实编码器CPU冒烟、R4b逐批来源sidecar/独立v2.1候选图谱与fail-closed入口保护、R6隔离版本离线复现、R5显式带条件数值评分合同/候选机械完整性审计、R7教师来源候选加固/独立技术审计及R3b来源隔离/区间校准协议准备与CPU候选实验。R2b冻结离线评测入口已补齐；其余逐项证据见`2026-12-13-night-continuation.md`及对应`outputs/audit/`报告。
> 替代文档：`2026-04-25-system-reinforcement-code-plan.md`（v1，保留为历史记录，不再执行）
> 总计划：`research-master-plan.md`（研究问题、实验矩阵、写作与验收的总览）
> 研究总纲：`research-protocol.md`（研究问题、S1–S22 步骤、证据链、答辩收尾）
> 执行与写作日程：`thesis-execution-runbook.md`（三条工作线、六道门、逐章步骤、数字登记）
> 硬截止：**2027-01-05 前后盲审送审稿定稿**（具体日期待导师确认）；开发窗口自确认日起 **25 天**（见 §6，按 D1–D25 相对排期），写作与开发并行
> 关键决策（2026-11-07 确认）：图数据库 **Neo4j**；抽取模型 **Qwen（阿里百炼 DashScope）**；求职方向 **大模型应用 / 算法工程师**；**四项广度拓展全部纳入送审版本**（图表理解、性能预测、改性策略推荐、LoRA 抽取模型）；LoRA 使用**实验室 GPU**。按 25 天重排后：四项拓展的**最小可写实验**都在送审前，R2b 全量图像与 8B 对比排在送审后（见 §6 压缩说明）

---

## 状态总览（语料冻结后更新）

> **2026-12-15 图谱聚合来源与完整性工程完成**：按家族/属性/单位的完整记录统计现由固定参数化模板执行，避免统计请求被改成局部top结果。普通应用标为查询结果自洽，受控S4再对绑定图逐行核验全部成员/组并重算数量、均值、极值；自洽但不完整的结果仍拒绝。统计摘要进入回答/Judge和独立graph引用，所有参与论文不自动计引用；原始数据未审核、重复报告及条件混合明确保留。完整来源34942行/36组、正则8551行/9组经SQLite独立核算；两图原生流程配明确替身共6次模型调用，0真实API/Neo4j。新增54后端/2前端测试，全仓2957 passed/6 skipped（116.87秒），前端58/类型检查、Make lint及505保护文件通过。合同 `2026-12-15-graph-aggregate-provenance-contract.md`；报告 `outputs/audit/20261214-r4-aggregate-provenance/REPORT.md`。真实数据库、领域QA与R5统计题验收仍待完成。

> **2026-12-14 受控评测 SDK 自动重试隔离完成**：S0/S1、S2 父进程模型传输与 S3/S4/消融现固定 SDK 自动重试为 0，并覆盖生成/快速模型/独立 Judge/HyDE；普通应用未设置时沿用默认。三个执行入口拒绝非零/缺失/布尔设置，配置及身份记录包含该值。429/500/超时的真实安装客户端本地模拟均只有一次请求；流式失败及普通回退仍分两次持久化，未知 token/金额不归零。新增33项、相关128项、全仓2903 passed/6 skipped（108.63秒），Make lint和变更空白检查通过，484保护文件不变。冻结S2原生九节点流程配明确替身再次通过（70模块、4次替身调用），真实索引未完成仍拒绝升级。0真实模型API/人审/GPU；供应商账单、正式QA/消融及其他科学门仍待验。合同 `2026-12-14-sdk-retry-control-contract.md`，报告 `outputs/audit/20261214-r5-sdk-retry-control/REPORT.md`。

> **2026-12-14 图查询来源行绑定与候选状态传递完成**：修复Cypher投影/查询转文档遗漏来源行身份和未审核状态，并按原始行恢复样品/公式显示；规范化成分另留。受控图工具逐行对绑定图核对ID、数值、六条件、引文及状态，伪值/错来源/缺列/冲突别名被拒；原有一次修复额度不增加。完整来源图34942行及正则图8551行本地投影重放通过，未执行真实Neo4j；原生流程配明确替身验证两类状态均传到引用。新增29后端/2前端测试，后端2870 passed/6 skipped（102.04秒），前端56 passed、类型检查及Make lint通过，136保护文件不变。界面显示明确候选/未审核标记；此项不证明SQL条件完整性或语义正确率。合同`2026-12-14-graph-query-row-binding-contract.md`，报告`outputs/audit/20261214-r4-query-row-binding/REPORT.md`。

> **2026-12-14 正则结构化数据替换消融工程完成**：新增regex_data受控配方和独立构建/原文重放校验；模型、原始文本索引及其余S4参数保持一致，只替换测量/材料结构化图。共同256944片段中218461研究片段、1934篇生成8551条未核验候选（容量1013/保持率7538），保留原正则块最大值/首公式/条件搭配及去重规则；9963来源见证独立核对。图40553节点/79637边，1934篇书目信息不变，所有grounding_status为空、不可训练。旧图冒充正则图被拒，正确图重放通过后仍因全量索引缺失退出2，无模型/网络/数据库构造。新增11项测试、相关79项、全仓2841 passed/6 skipped（118.25秒）、Make lint通过。不是正式消融结果，也不替代R3b可信同holdout研究；人工/GPU门不变。合同`2026-12-14-regex-data-ablation-contract.md`，报告`outputs/audit/20261214-r5-regex-data-ablation/REPORT.md`。

> **2026-12-14 R5逐次调用与嵌套用量记录工程完成**：S0/S1、原版S2及v2接逐调用开始/返回记录，覆盖规划/生成/独立评判/反思/HyDE/改写/Text2Cypher重试。实际回答节点即使invoke_state也走流式回调，已同时覆盖stream与invoke，失败后回退分别计次。缺失用量保持null，结束比对磁盘与逐题调用列表；写入失败阻止后续模型调用。真实v0.5源码/输入配明确替身的4次调用和v2原生流式配替身的两题6次调用均完整入账；MockTransport校验实际SDK结构化/流式解析，0真实模型API。新增33项、相关184项通过；全仓2831 passed/6 skipped（107.16秒），Make lint、135保护文件不变。隐藏HTTP重试/平台账单/金额仍未知，不称完整费用验收；人审/GPU未授权，索引原进程继续。合同`2026-12-14-model-usage-ledger-contract.md`，报告`outputs/audit/20261214-r5-nested-model-usage/REPORT.md`。

> **2026-12-14 S0/S1受控执行工程完成，正式QA仍未做**：新入口默认只检本地输入，显式执行需绑定已审核题库；原计划qwen-plus的s0_plan与共同primary的s0_common分别命名，s1使用同一共同primary及完整BM25快照。逐题原子留存、失败项保留、源/配置/实现漂移检查及末尾完整SHA复核已接共同评分器；响应文本块正确取正文，未知用量/重试/金额不记0。真实2136篇/256944片段默认检查与3条BM25+明确合成生成联调通过，0网络/真实模型构造/API。新增29测试，相关58项、全仓2798 passed/6 skipped（122.41秒）、Make lint通过；135项金标/题库/原图/共同协议/冻结编码保护文件不变。在线模型可用性、正式模型/输出协议冻结及付费对照仍缺，人工/GPU门保持未授权。合同`2026-12-14-s0-s1-controlled-baseline-contract.md`，报告`outputs/audit/20261214-r5-simple-baselines/REPORT.md`。

> **2026-12-14 完整实体链接消融工程完成**：保留仅关闭向量的no_vector_entity_fallback，新增no_entity_linking，构建端每个接受来源行使用独立材料节点，查询端关闭别名/公式归一化及向量回退。最终独立图graph_unlinked_final为79737节点/112745边，其中34942材料/34942测量；原始测量ID/JSON/六条件/专属引文、source_rows及同源SHA不变，原图未改。误用归并图的实际CLI被拒，正确图通过后仍因全量索引缺失退出2；0模型/网络/数据库构造。16条默认真实查询与修改前完整结果一致；最终全仓2769 passed、6 skipped（105.74秒），Make lint、510保护文件通过。早期8179材料节点候选未满足完整消融，已标历史。正式人审QA/消融统计和真实Neo4j未跑，人工/GPU门不变。合同`2026-12-14-full-entity-linking-ablation-contract.md`，报告`outputs/audit/20261214-r5-entity-ablation/REPORT.md`。

> **2026-12-14 S2原生受控执行适配工程完成，真实资源/QA未验收**：保留冻结v0.5九节点/Planner/BM25/RRF/GraphRAG/Verify，通过显式IPC适配共享dense查询、本地CPU重排及模型传输，接共同评分器/逐题记录。替身联调实际走通原规划/检索/回答/Judge/反思，70个backend模块均来自冻结Git字节；仅4条替身消息，非正式QA，真实结束资源检查仍拒绝缺索引。默认真实CLI退出2、0模型/网络/worker构造，无评分。新增24项/最终全仓2760 passed、6 skipped（108.51秒），Make lint与512保护文件通过。引用观察只认原生可见关系的Publication端点，替身名称与正式S2隔离；未知用量/隐藏重试/金额不伪记0。编码原进程继续；人工/GPU未授权，微调后置。合同`2026-12-14-s2-controlled-runtime-contract.md`，报告`outputs/audit/20261214-r5-s2-runtime/REPORT.md`。

> **2026-12-14 S2输入兼容阶段完成，完整S2问答未完成**：同一2136篇/256944片段逐字节副本、34942来源行/1872篇测量论文已转换为旧格式；所有原字段/条件/专属引文保留。独立进程实际运行冻结v0.5原版BM25/完整旧图/Louvain/GraphRAG，18个backend模块来自原Git字节；旧图63674节点/124242边，613社区/523摘要。独立34942原行/733782字段及3条全库BM25的24名次精确重算通过，505保护文件不变；19新增/最终全仓2736 passed、6 skipped（120.93秒），Make lint通过。旧版不读的750能量/1489扩散属性和结构化条件明确保留为能力限制；24组原键聚合25行，未批准科学去重。dense/Hybrid/原版完整生成核验与正式QA仍待做，0外部模型/API/GPU。合同`2026-12-14-s2-input-compatibility-contract.md`，报告`outputs/audit/20261214-r5-s2-inputs/REPORT.md`。

> **2026-12-14 R5原生S3/S4受控执行工程完成，真实实验未跑**：固定配方已接实际ResearchWorkflow/共享评分器，所需节点及资源内容严格验证，已知组件降级不会静默算成功；显式论文引用逐条绑定正文/图谱证据，未使用来源不计。逐题记录原子保存并绑定SHA，落盘失败停止后续调用。新增35测试，最终全仓2717 passed/6 skipped（113.18秒）、Make lint通过。真实S3/S4默认检查均在全量索引manifest缺失处停止，0模型/网络/数据库构造；完整51110节点/106666关系的原生导入行离线投影及4种变更拒绝通过，480保护文件不变，不等于真实Neo4j验收。统一CPU索引继续运行；正式QA/人审、完整消融与嵌套费用记账仍缺，人工/GPU未授权。见`2026-12-14-r5-controlled-runtime-contract.md`及`outputs/audit/20261214-r5-controlled-runtime/REPORT.md`。

> **2026-12-14 S2公开版源码身份锁定，正式模型实验待做**：仓库v0.5.0公开源码提交49c7089（Git日期2026-09-19）完整335文件与Git tree已冻结；独立进程原版49工作流测试两次通过，110后端模块均为原始Git字节，外层配置污染重放一致。新增16测试，当前全仓2682 passed/6 skipped（110.31秒），独立2282项/480保护文件通过。不能据此称旧私有模型/数据配置或历史未提交状态已恢复；S2受控运行口径与正式适配器仍缺。统一dense/sparse CPU编码持续运行；0模型API，人审/GPU门不变。见`2026-12-14-s2-historical-source-contract.md`及`outputs/audit/20261214-r5-s2-source/REPORT.md`。

> **2026-12-14 统一dense/sparse索引：工程已验证，全量CPU编码进行中**。已有BGE-M3正在编码2136篇/256944原文片段；分片原子提交、严格resume与Chroma/CSR/来源目录接入已实现，默认关闭。全库token最长698/1024，无截断；首256条真实分片核验后复用，独立3072条已提交前缀22040项通过、6410输入及143保护文件不变。新增50测试，最终全仓2666 passed/6 skipped（109.87秒）、lint/py_compile通过。编码与有限依赖收尾均已确认运行；全量成功后才落盘/做4条功能查询并自动更新本计划与进展，不把部分编码或fixture当作完成。0外部模型API，仅CPU，无新增平台费；人工/GPU门仍未授权。详见`2026-12-14-bound-index-progress.md`与`outputs/audit/20261214-r4-bound-hybrid-index/REPORT.md`。

> **2026-12-14 R5隔离配置准备完成，运行验收未完成**：9组S3/S4/消融候选已生成；S3只关闭图工具、保留GraphRAG。修复容器独立读环境和稀疏模型/缓存串扰，实际CLI禁网络/模型/数据库导入重放一致。真实语料/图/aliases与6410源SHA通过；所选稠密/稀疏索引缺失。新增31测试，最终全仓2616 passed/6 skipped（87.61秒），独立6728项0错误、141保护文件不变。严格拓扑检查尚未接付费QA入口，真实检索/模型/Neo4j、S0模型口径、S2历史身份、完整实体链接/正则数据消融和正式人审QA仍待做。0模型API/GPU/新增平台费；见`2026-12-14-r5-workflow-protocol-contract.md`及`outputs/audit/20261214-r5-workflow-protocol/REPORT.md`。

> **2026-12-14 总计划证据审计完成**：47项要求逐条登记，77处计划文件引用清点；7项产物与5项工程要求具备所述范围证据，复合质量门仍有未完成项，不按比例报告总完成度。91项预览资产重新核SHA、9张图谱分析图/16张SHAP已核查；人工、正式QA、真实Neo4j和训练仍待后续。详见`2026-12-14-plan-status-audit.md`。

> **2026-12-14 R4模板数值边界修复完成**。负条件、非有限/下溢值、大整数圈数、单位大小写及未知单位不会再被静默改写。原默认规范化对1934篇源文逐字不变；全仓2420 passed/6 skipped。详见 `2026-12-14-r4-template-numeric-fidelity.md`。

> **2026-12-13 R5数值候选来源包已备齐**。60题/21篇来源/92页图已绑定；9题关联R0待裁决条件，A048/A058原引文含辅助表标记，仅给清理定位建议。人审字段仍空、未冻结或跑正式评测。入口见 `2026-12-13-r5-source-review-pack.md`。

> **2026-12-13 R0复核材料已齐备**。51条/70字段条件差异已绑定两侧原始记录并附83页PDF；10条样品标签也不同，9道R5候选共享待裁决记录。全部人工裁决列仍空，gold/候选/旧test不改。入口见 `2026-12-13-r0-condition-review-pack.md`。

> **2026-12-13 R4核验来源链收口**。完整引文、样品/测量身份及未审核状态已传给Judge/反思，34942条实际来源核查通过；最终2374 passed/6 skipped。P1689一条829字符长引文的旧截断已修复；没有调用真实模型或认证科学正确率。详见 `2026-12-13-r4-verifier-source-fidelity.md`。

> **2026-12-13 R3来源行图与R4查询保真已离线验证**。34942条来源测量的原始样品/公式/行号/SHA/专属引文完整进入查询、引用和最终回答；精确样品不再被全局别名或共享成分扩大。最终全仓2368 passed/6 skipped；生产未切图，科学质量未认证。详见 `2026-12-13-r4-source-query-fidelity.md` 与文末记录。

> **2026-12-13替换字符影响核查**：263篇954个�中，旧路由113篇170块含306个；关联98条测量（现有pass92/fail4/partial2），当前全部测量字符串字段/引文未含�。R7候选51 train/2 val的输入含�、target均无；已建来源复核队列，未清洗或训练。另定位紧连数字`of75%`/`of216`被检测器漏识别，作为下一项离线候选修复；报告`outputs/audit/20261213-r2-replacement-character-impact/REPORT.md`。

> **2026-12-13全R2来源页级核查完成**：1934篇/23746页PDF的SHA、PDFium/pypdf页数与注册表一致；唯一无内容索引页为P1807第30页，渲染确认为只有Just Accepted水印。647份v2清单/8134页也核对通过。P2182不完整源仍阻断，P2255/P2260有严格PDF语法例外，263篇含954个replacement字符。全部1228个候选缺缓存请求已有页级来源附注，但未获执行许可；旧gold test16批保持不重跑。报告`outputs/audit/20261213-r1-corpus-page-coverage/REPORT.md`。

> **2026-12-13源文件完整性更新**：P2182本地PDF仅含ResearchGate封面和论文第一页，属于不完整文章副本；解析器已覆盖这两页，不是重跑解析就能补齐。另6篇优先论文的页数/解析页索引核查未发现同类页级截断。优先25个候选批次现分为24个待费用/质量确认、1个P2182源文件阻断；原件/注册表保留，未下载或补抽。报告`outputs/audit/20261213-r1-priority-pdf-coverage/REPORT.md`。

> **2026-12-13单位候选与版本化离线入口完成**：`section_units_v3`只规范化完整HTML单位指数，修复P2182输入遗漏。全1934篇候选均有批次，但历史数据未补抽；7645候选批中1228批无缓存、均未提交，涉及592篇。原7篇零批次优先范围25批。2235 passed/6 skipped，2169保护文件/cache未变。报告`outputs/audit/20261213-r2-unit-routing-v3/REPORT.md`。

> **2026-12-13章节路由候选已验**：显式`section_aware_v2`恢复6篇前置致谢后的正文输入，并保留声明/参考文献后的分散图注与表格。全语料候选7622批，7450批缓存命中、172批未提交；默认抽取和历史数据未切换/回填。P2182另有HTML上标单位遗漏待修。全仓2205 passed/6 skipped；证据`outputs/audit/20261213-r2-section-routing-v2/REPORT.md`。

> **2026-12-13新发现，优先处理**：冻结R2来源中至少6篇论文因正文前的致谢标题被当前路由过早截断，因而无抽取批次；另1篇零批次待核查。1934/1934表示已结束的任务，不代表所有正文都被正确路由。新增离线输入统计为7555批，标准化正文字符保留47.5257%，但包含误截断，不能当作质量保持的效率收益。全仓2185 passed/6 skipped；下一步做版本化路由修复与离线差异核查。报告`outputs/audit/20261213-r2-routing-footprint-v1/REPORT.md`。

> 2026-12-13续：R2b本地描述检索已补图片内容SHA实时校验、失效候选补位和同身份冲突排除。真实99/99图片绑定通过，原3条冒烟查询排名不变；全仓2168 passed / 6 skipped，281保护输入SHA不变。此不证明描述语义或检索准确率；报告`outputs/audit/20261213-r2b-image-integrity-v1/REPORT.md`。

> 2026-12-13最新工程收口：R4定量查询已修复逐测量引文、温度/结构化条件/来源ID保留及同篇不同证据去重。两版图共69,826条来源路径的本地投影核查无差异；全仓2150 passed / 6 skipped，项目lint通过。该结果不含真实Neo4j执行或模型问答质量验收。报告`outputs/audit/20261213-r4-query-provenance-v1/REPORT.md`。

> 2026-12-13后续：R2b千问视觉候选已实际运行，得到99/100条，F017请求失败；人工标签仍全空，不能报告准确率或检索效果。本轮进一步付费重试已停止，成功usage估算与失败用量不确定性分开保留。R6已在修复默认账本写入后完成新的本机整条复现，独立6781项及25项终态复核零错误；干净环境/远端CI仍未完成。详见本文末尾及对应审计报告；早期追加记录保留其当时范围。

> **一句话**：2253篇语料已解析；1934篇原始研究的全量抽取已结束（37637原始测量、34942 grounded、32188带任一条件）。30篇/572条金标准的51对条件/标签争议已于2026-12-15完成AI辅助裁决并应用；既有572条逐字段来源审核提案覆盖完成（453常规/100未定/19排除替换），候选与材料级审核继续，**尚不可冻结**。离线v2.0图谱和全量R3b模型已产出；图谱唯一Material节点组成覆盖2541/5275=48.17%，逐篇实体解析调用为5445/8179=66.57%，两种口径均未达85%门槛；旧模型预测区间覆盖低于80%。R2b获得99/100张候选描述但无人工准确率；R3b fit-only kNN家族候选已完成并通过独立结构/指标复核，仍非科学质量认证。
> **审计口径**：夜间自动核查的文件、来源链、选源和按论文分组检查通过；`quality_certified=false`，不代表抽取/图谱质量已人工认证。R2历史test A–D保持原样（最佳B .7992）；R2、R3、R3b均须区分产物完成与质量门通过。
> 状态图例：✅ 代码完成并有单元测试 ｜ 🧪 已在真实数据上运行（规模与质量门单独说明） ｜ ⏳ 等数据 / 外部条件 ｜ ⬜ 未做

### A. 四项拓展功能一览（“拓展增强”在这里找）

| 拓展 | 章节 | 代码 | 真实实验 | 实验卡在什么 |
|---|---|---|---|---|
| 图表理解（Qwen-VL，替换 CLIP） | [R2b](#r2b-vlm-图表理解) | 🟡 独立dense/BM25/hybrid索引与检索/引用接线、100图来源复核包已备；默认关闭，真实图谱待接 | 🧪 千问已生成99/100张候选描述，F017失败 | 原始研究63,363个合格引用、45,603个匹配图注；100张人工标签全空。尚无真实准确率、qrels、CLIP对比或正式检索质量结果；本轮付费重试已停止，费用边界见最新R2b报告 |
| 性能预测 + SHAP | [R3b](#r3b-数据驱动的性能预测与-shap-机理解释) | 🧪 全量 GroupKFold、4组预测/16张SHAP图及留出区间验证已完成 | 🧪 全量真实语料结果已出 | 比容量 GB R²=.486 / MAE=22.01；保持率 R²=.265 / MAE=12.80；名义80%区间覆盖未达标。新增来源隔离/fit-only schema和独立CPU组级校准候选实验；test整组覆盖容量77.45%、保持率81.11%，平均宽度116.60 mAh/g/55.22个百分点，仍非质量认证。全语料正则候选已离线清点，但公式/数值绑定未证实、共同金标测试集未冻结，故正则vsLLM同holdout比较不可做 |
| 改性策略推荐 | [R4b](#r4b-改性策略推荐) | 🟡 来源sidecar与独立v2.1候选图谱已实现并离线验收；入口继续fail-closed | ⏳ 无推荐质量结果 | 案例签名有候选/基线交集，但36.9%候选测量的掺杂边无法确认属于来源论文；`recommend()`不再读取v2.0图谱。7555批缓存全命中；25382条观察全部未验证，明确对照0，需主张/对照核验与留出实验后才可重开 |
| LoRA 蒸馏 + vLLM | [R7](#r7-lora-蒸馏抽取模型与-vllm-部署) | 🟡 来源候选加固、真实缓存重建及独立技术审计完成 | ⏳ 未训练 | 新候选2268 train / 102 val、逐例来源绑定、隔离30篇金标；材料/条件主张未审核，微调按用户要求后置、尚未训练；旧6565/344仅历史候选 |

### B. 各核心阶段状态

| 阶段 | 状态 | 说明 |
|---|---|---|
| R0 评测先行 | 🟡 617测量/112材料审核工作版已整合；未定/召回/批准与冻结继续 | 原30篇572条已审覆盖；AI-R0-007裁决19排除/替换并整合64候选/1归并，工作版617（dev116/test501），其中100既有未定保留，14候选未定单列。材料112具体配方+2系列组，12开放/部分问题。默认旧572/空材料表未切换；此前51对70条件裁决/原复标及历史实验保留，工作版未整批批准、全篇召回未认证，不能冻结gold-v1.0。 |
| R1 文献流水线 | 🟡 **解析工程完成，筛选人工验收待补** | **2253 篇主论文全部解析完成（100%）**：正极研究 1934 / 综述 115 / 计算 87 / off-topic 117；家族层状 1839、聚阴离子 224、PBA 63、other 13、unknown 114，三大家族合计 2126 篇，**R1 目标（≥1200）大幅超出**。唯一的损坏条目 P0121（源 PDF 尾部截断、文本层为空、MinerU 两次均 `parsing failed`）已按 `scripts/finalize_corpus.py` 从语料中移除，注册表备份在 `corpus_registry.backup.jsonl`。解析产物 5.3 GB（已删 `full.zip` 与 `*_origin.pdf`） |
| R2 大模型抽取 | 🧪 全量结构任务完成；抽取质量仍需金标/人工审查 | 1934/1934任务结束；37637原始、34942 grounded、32188带任一条件；原7篇零输入均有版本化候选修复，旧数据尚未补抽；v3预览1228批无缓存，全部未提交。manifest费用估算¥139.0994非账单；extract_v2及旧test未改，结构完成不代表人工正确率 |
| R3 图谱 | 🧪 全量离线v2.0与来源行候选图已建；质量门未通过/未验 | 新v2.2候选51110节点、106666关系、34942个逐来源行Measurement，查询保真已验，未切生产。旧v2.0为50745节点、112203关系、34569测量；唯一Material节点覆盖2541/5275=48.17%，逐篇解析调用覆盖5445/8179=66.57%，均低于85%；未解析2734中2472条来源无公式、262条公式被解析器拒绝；200条三元组待人工；2026-12-15来源/正则独立Neo4j实库导入、约束、全图查询与重启验收通过 |
| R4 检索与工具 | 🟡 核心组件已接；可靠性收口通过专项回归，端到端评测待做 | v2离线消费者与结构化证据链已接（GRAPH_V2_DIR默认关闭）；新来源行图34942条样品/原始公式/行号/SHA/逐条引文投影与精确样品范围已离线核对；图工具条件回退已修；一次重写仅在高置信Judge给出明确失败类型、可追溯证据锚点且策略允许时触发；缺评判/弱证据/旧式verifier时安全跳过。新增逐测量引文/六项条件/来源ID保真，使用公共证据位置引用合同；相关124项回归通过、2项真实Neo4j测试跳过。查询侧向量回退及本地真实CPU编码器冒烟已验，固定阈值0.80下3条英文查询均无候选；检索质量仍未验 |
| R5 评测 | 🟡 离线数值/集合/排序合同及候选机械审计完成，正式题库与实验仍待人工门 | 新增显式numeric_record：完整样品/属性/值/单位/条件共同判定，严格JSON与明确分母；CSV→冻结→runner通路完成，legacy评分保留且不检查条件。独立60条A类预览全未审核，已备21篇/92页来源包；9题关联R0条件争议、2题引文含辅助表标记。原131题与verified未改，3条排名缺合同且无C类。正式冻结/S0–S4仍未做 |
| R6 工程收尾 | 🟡 当前本机整条离线复现已完成；干净环境/远端CI待验 | 修复默认账本隐式写入后，在独立版本完成graph→待人工表→分析→R7候选/来源审计→四组CPU模型→资产；1934篇选源、2268/102候选、96432来源检查0错，独立6781项及终态25项0错。两份91项资产为final=false，180保护文件/教师cache/论文账本未变。最新代码全仓2420 passed/6 skipped，项目环境make lint通过；独立环境/远端CI未完成。报告outputs/audit/20261213-r6-ledger-isolation-v3/REPORT.md。 |

### C. 2026-11-07 之后新增、原计划未写的内容

- **装配**：`V2FeatureSettings` + `tools/factory.py`，`containers.py` 已接入；开关 `CORRECTIVE_RETRIEVAL_ENABLED`、`GRAPH_QUERY_ENABLED`、`GRAPH_QUERY_TEXT2CYPHER`、`MAX_QUERY_REWRITES`，**默认全关**；可选功能异常时降级为原流程，不阻塞启动。
- **模型与设备**：`HYDE_MODEL`（未设时 `CHAT_FAST_MODEL` → `CHAT_PRIMARY_MODEL`）、`RERANKER_DEVICE`（未设时跟随 `EMBEDDING_DEVICE`）、`EXTRACTION_PRICE_IN_PER_MTOK` / `EXTRACTION_PRICE_OUT_PER_MTOK`（成本账本）。
- **规划器**：新增 `quantitative_query` 任务类型；大模型路径的提示词补充定义，并在大模型判为 `fact_qa`、规则判为定量时以规则为准。
- **工作流**：`graph_query` 节点（Text2Cypher，失败回退参数化模板）、`rewrite_query` 纠错检索回路（≤2 轮）。
- **检索**：BM25 分词修复（中文二元组 + 化学式规范 token）；bge-m3 稀疏向量（`BGE_SPARSE_ENABLED=1`，索引未建）；HyDE 对数值类问题自动跳过。
- **评测**：`eval/qa_eval.py`（数值/集合/要点/拒答评分、Cohen's κ、显式集合F1与ties-aware Kendall τ-b）、`eval/stats.py`（bootstrap、McNemar）、`eval/qa_runner.py` + `scripts/run_qa_eval.py`；`scripts/make_benchmark_v2.py`可把可选集合/排序及numeric_record契约从CSV传至冻结JSONL，旧候选兼容；新数值合同只做结构化关联判定，不替代原文支持审核。
- **依赖**：已安装 neo4j、xgboost、shap、matplotlib、jieba、pymatgen、FlagEmbedding（torch/transformers/numpy 版本未变）。

### D. 在真实数据上试出的问题（写入论文“误差分析 / 经验教训”素材）

| 发现 | 数据 | 处置 |
|---|---|---|
| 文本规范化是抽取失败的主因之一 | 容量数值可匹配处从 150 增至 1256；含容量文献 25 → 92 篇 | `text_normalization.py` |
| DOI 被换行截断导致误判重复 | 7 组“重复”中 6 组是误判 | DOI 修复、拒绝不完整 DOI、标题冲突保护 |
| 规则筛选误判 | 正文综述词 / “无钠关键词”规则造成误剔 | 规则只保留“标题含综述词” |
| 图注配对失败 | 旧语料试跑：55 张图 54 张无图注（单测全过）；修复后 100 篇 3195 张图，62% 有图注 | 多子图分组、面板标签、图注粘连处理；现语料需重跑复核 |
| xgboost 与 torch 同进程崩溃（macOS OpenMP） | 全量测试段错误 | 梯度提升默认 sklearn，`USE_XGBOOST=1` 才用 xgboost（需无 torch 进程） |
| 正极研究类别严重不均衡 | 层状 300 / 聚阴离子 170 / PBA 53（补样前） | 下载清单对 PBA 加权，MinerU 队列 PBA 优先；补样后 1839 / 227 / 63 |

> **R2b规模与费用口径（2026-12-13更新）**：旧“100篇约3万张”线性估算已由全语料本地清点替代。当前解析器在1934篇原始研究识别出63,363个合格图像引用，覆盖1,932篇；其中45,603个引用带解析器匹配图注（71.97%），SHA去重后63,199张；引用文件合计约1.90 GB。全语料（含综述/计算等）为75,490个引用、53,781个带图注、75,291个唯一SHA。该清点不是VLM调用量或费用；视觉调用前仍须筛选并核算缓存、图注和实际计费规则。报告`outputs/audit/20261213-r2b-corpus-inventory/REPORT.json`。

### E. 当前卡点（2026-12-13全量审计后，以本节为准）

1. **R0尚不能冻结**：已落实人工签字的9条修改、1条抽检纠正及P058全篇22条倒置电压；572条增强校验通过。复标仍有51条记录/70个条件字段差异，清单在 `outputs/audit/20261212-183750_r0_signoff/condition_disagreements.csv`。F1=1仅限修订后值+材料匹配，不能称113行完全一致或原始盲IAA。
2. **R2全量完成但未获质量认证**：当前版本manifest选中1934/1934篇，失败/缺失均为0；37637条原始测量、34942条grounded、32188条至少含一项条件。`r2_integrity_v1`与`extract_v2`冻结；历史test未覆写。manifest累计成本估算¥139.0994，不等同供应商账单。
3. **性能库范围纠正**：2253篇冻结语料不变；全量性能抽取只取1934篇 `cathode_research`，不把115篇综述和87篇计算文献当实验测量来源。
4. **人工门**：旧筛选抽检51条human_label均空；已另建当前语料52条分层审核样本，人工标签仍空。两组不得合并；历史编号迁移使49个同号记录为不同SHA、另有2个旧编号缺失。三元组200条判定、benchmark逐题审核/C类rubric尚未完成，均不得自动填成已审核。
5. **R3质量门未通过**：正式离线v2.0图谱结构核查通过（50745节点/112203边、来源链无断链）。唯一Material节点组成覆盖率2541/5275=48.17%；逐篇解析调用覆盖率5445/8179=66.57%；均低于85%。2734个未解析节点中，2472个对应选源记录无公式、262个已有公式文本但当前解析器拒绝；0个命中当前15项alias，0条存在同一mention下被图构建漏掉的可解析公式，故没有可自动应用的映射。200条三元组精度仍待人工。Neo4j镜像拉取三次未成功（两次registry EOF、一次context deadline exceeded），真实库验收未做；已有`neo4j_data`卷未挂载或改动。
6. **R3b全量模型已出但区间未校准**：grounded比容量模型最佳梯度提升MAE=22.01 mAh/g、R²=.486；保持率MAE=12.80个百分点、R²=.265。留出区间覆盖分别76.14%与77.77%，均低于名义80%；预测只表示数据关联，不作因果结论。对1934篇同一Markdown本地运行旧正则流程得到6733条候选记录，其中2166条公式可被解析；两者仍未证明同块公式与性能值相对应，不能作为正则训练集或模型对照。全语料候选审计见`outputs/audit/20261213-r3b-regex-corpus-candidates/REPORT.json`；现有旧正则与LLM数据的可比性审计见`outputs/audit/20261213-r3b-regex-comparison-feasibility/REPORT.md`。
7. **R4b安全路由受图谱来源语义阻塞，入口已保护**：严格条件匹配扫描在层状高压保持率、聚阴离子倍率比容量、PBA循环保持率中分别找到165/829、85/485、13/71个候选/基线共签名；单论文归属敏感筛选后为136、74、13。共334个Material节点被多篇文献复用，其中241个具有`DOPED_WITH`边；8163/22144条候选测量（36.9%）无法确认掺杂边是否属于测量来源论文。现`recommend()`在读图前返回`modification_provenance_unavailable`；独立条件排序函数也要求候选有同论文、同样品、grounded的改性引文，基线有明确的已验证未掺杂对照引文。相关31项回归通过，原条件/截止日期过滤保留。已实现paper-scoped材料/对照sidecar及独立v2.1候选图：7555批全部缓存命中，17602条逐批候选与7780条旧未验证观察，明确对照0；严格样品/公式/来源结构审计通过。所有claim仍未验证，recommend继续关闭；不得将结构验收或扫描交集解释为推荐质量。完整报告`outputs/audit/20261213-r4b-observation-provenance-v2/REPORT.md`。审计报告：`outputs/audit/20261213-r4b-condition-feasibility/REPORT.md`、`outputs/audit/20261213-r4b-provenance-design/REPORT.md`。
8. **正式R5/R7实验仍缺**：R5候选131条的机械完整性审计通过，但人工答案/出处核验未做；3条排名题缺`answer_format`/`expected_ranking`，候选中也没有C类题。题库未审批/冻结，S0–S4未跑。LoRA新来源候选已完成缓存重建与独立技术审计（2268 train / 102 val，按论文/PDF分组并排除30篇金标）；旧6565/344仅历史候选。材料/条件语义未审核，训练仍需另行授权的实验室GPU。真实VLM、推荐留出/案例亦未完成。R5审计报告：`outputs/audit/20261213-r5-candidate-integrity/REPORT.json`；它不替代科学或人工审核。

以下为审计前的历史记录，部分状态已被以上核查纠正：

1. **金标准已标完、未冻结**：30 篇 572 行（dev 102 / test 470）已合并进 `data/gold/measurements.csv`，校验 0 问题、0 重复组，并已提交（`d05da71`）；572 行引文全部能在 MinerU 解析块中定位（`quote_check.csv`），39 行误标 `caption` 已改为 `text`。篇内矛盾记在 `data/gold/drafts/conflicts.md`（P099 已用图 3C/D 结案）。审计已纠正原人工门判断：13行实际4保留/9修改，10行抽检实际9一致/1修改；修订已合入。5篇复标值+材料F1=1.000为修订后对照、未计条件；51条条件差异待裁决，尚不可冻结或打tag。
2. ✅ **ADR-10 操作前提**：`.env` 已设 `EXTRACTION_PROMPT_VERSION=extract_v2`（`.env.example` 同步），test 消融不会再落到默认的 `extract_v1`；`data/gold/` 已提交（`d05da71`）。
3. 筛选抽查表 `screening_spotcheck.csv` 未填（50 行，`human_label` / `notes` 为空）。
4. 历史记录当时全量未跑；2026-12-12已启动1934篇原始研究的完整性重处理与有限补跑，当前进度使用status-json核查。
5. Neo4j 未在真实库跑过（`NEO4J_PASSWORD` 已设，Docker 未启动）。
6. LoRA 训练需实验室 GPU 排队。

### F. 历史产出快照（2026-12-11，当前状态以A–E及12-12审计记录为准）

> 数字一律以 `outputs/thesis/numbers.csv` 为准；实验记录见 `outputs/thesis/experiment_log.md`。

| 类别 | 产出 | 位置 | 状态 |
|---|---|---|---|
| 金标准 | 30 篇逐篇标注草稿（572 行） | `data/gold/drafts/*_draft.csv`、`conflicts.md` | ✅ 校验通过，待人工复核 |
| 金标准 | 合并后金标准 | `data/gold/measurements.csv`（dev 102 / test 470） | ✅ 572 行、0 重复组 |
| 金标准 | 冻结前复核清单 | `data/gold/review_flagged.md`（128/572 行；AI 第一轮核 115 行） | ✅ 生成，待逐条看 |
| 金标准 | 引文定位与 modality 校验 | `data/gold/quote_check.csv`（0 条未找到，39 行已改正） | ✅ |
| 金标准 | 高风险行 AI 第一轮核对 | `data/gold/review_decisions.csv`、`review_decisions.md`（115 确认 / 13 待人眼） | ✅ 待作者签字 |
| 代码 | 合并 / 复核 / 消融 / 错误汇总脚本 | `scripts/build_gold_measurements.py`、`flag_gold_rows.py`、`check_gold_quotes.py`、`run_r2_ablation.py`、`summarize_errors.py` | ✅ 单测覆盖 |
| 复标 | 盲标模板 + 一致率脚本 | `scripts/make_reannotation_template.py`、`annotation_agreement.py` | ✅ 已测（同稿复标 F1=1.0） |
| 复标 | 5 篇 AI 预填（仅对照） | `data/gold/reannotation/prefill/`（独立上下文、未读 drafts） | ✅ 待与人工复标对照 |
| 评测 | 正则基线（dev） | `outputs/eval/regex_baseline/dev/` | ✅ strict F1 0.000 / relaxed 0.177 |
| 评测 | LLM dev 复现（extract_v2） | `outputs/runs/20261211-143259_dev_repro/` | ✅ F1 0.816（CI 0.695–0.959），缓存 100% |
| 数字 | 论文数字登记表 | `outputs/thesis/numbers.csv`（22 行） | ✅ 已含 dev 全部口径 |
| 实验 | 实验日志 | `outputs/thesis/experiment_log.md`（E2-A / E2-C 完成，E2-BCD 计划） | ✅ |
| 图表 | —— | `outputs/eval/r2/ablation.csv` | ⏳ 等 test 消融 |

**最新离线完成项（2026-12-13）**：R7来源候选加固、R3b来源分组/fit-only协议及两项固定CPU校准候选实验完成。只用fit拟合、calibration定偏移量，test仅评一次；旧模型/来源协议保持不变。容量整组test覆盖77.45%仍低于80%，保持率81.11%，平均宽度116.60/55.22，结果仅回顾性候选。全仓1782 passed/5 skipped；CPU报告`outputs/audit/20261213-r3b-cpu-calibration-v1/REPORT.md`。人工审核、外部模型调用与GPU训练仍未授权，推荐入口继续关闭。

**下一步（按顺序）**：替换字符影响已定位，继续修复有来源证据的紧连数字/科学计数格式漏识别，以独立候选和合成反例验证，不按已用test调参或重写旧结果。P2182须补完整源PDF；v3请求1批源阻断、16批旧test保持不重跑、dev4及其余1207批待协议/费用/质量核验。乱码来源与R7候选复核队列不自动代签；不切默认版本、不自动调用模型。Neo4j/干净环境/正式QA及人工审核门仍开，推荐关闭、微调后置。

---

## 0. 为什么要重写

### 0.1 v1 执行情况核对（2026-11-07 对照代码）

| v1 阶段 | 状态 | 说明 |
|---|---|---|
| P0 数据入口（PDF 体检、MinerU、显示名） | ✅ 完成 | 截至 11/07 只处理了 100 / 1066 篇，当时约 2000 篇待入库（现已入库并冻结为 2253 篇） |
| 安全 / 认证 / 脱敏 / 上传校验 | ✅ 完成 | 已达企业级，**v2 冻结，不再投入** |
| 证据门控 / MCP 兜底 / 拒答 | ✅ 完成 | v2 保留为卖点 |
| P1 抽取 schema 补强 | ❌ 未实施 | `record_ids.py` 不存在；抽取仍是正则 |
| P2 实体规范化与图谱 | ❌ 未实施 | `entity_normalization.py`、`graph/statistics.py` 不存在 |
| P3 多模态证据链 | ❌ 未实施 | `evidence_linking.py` 不存在 |
| P4 评测与消融 | ⚠️ 部分 | 有 RAGAS 重跑；`eval/metrics.py`、`ablation.py` 不存在 |
| P5 论文资产导出 / P6 前端 | ⚠️ 部分 | 有手工报告，无统一导出脚本 |

### 0.2 现状的核心问题（数据来自 `data/processed/` 与 `outputs/paper/`）

1. **抽取不可用**：15,863 条记录中 `max_capacity_mAh_g` 仅 52 条非空（0.3%），`cathode_family=unknown` 占 73%，化学式正则只识别 17 种元素。
2. **图谱是原型级**：networkx 内存图、每次从 JSONL 重建；性能属性直接挂在材料上，**测试条件全部丢失**；实体未对齐；规模 2,960 节点 / 8,137 边。
3. **GraphRAG 名不副实**：社区摘要为字符串模板，问句实体链接为正则；实验中 GraphRAG 在启用核验时无增益，Hybrid 的 context_precision 与 H+G 完全相同。
4. **评测不可信**：80 题 benchmark 模板化（含 "P053"、"Day6 graph statistics" 等系统内部指代）；RAGAS 词面代理指标为主；评判模型与生成模型相同（gpt-4.1-mini 自评）。
5. **抽取准确率、三元组正确率从未测量**。

### 0.3 v2 的核心转变

| | v1 | v2 |
|---|---|---|
| 推进顺序 | 加功能 → 出图表 | **先建评测 → 提质量 → 上规模 → 上应用** |
| 抽取 | 扩正则 | Qwen 结构化输出 + 数值溯源校验（正则保留为 baseline） |
| 图谱建模 | 属性挂边 | **Measurement 实体化（n 元关系）**，测试条件挂在测量上 |
| 存储 | networkx | Neo4j 5 + 唯一性约束 + 版本快照 |
| 查询 | 正则实体匹配 | 别名表 / 规范化化学式 / 向量三级实体链接 + Text2Cypher 工具 |
| 验收 | 文件存在、测试通过 | **量化指标门槛**（F1、三元组精度、数值准确率） |
| 每阶段产出 | 代码 | 代码 + 论文章节素材 + 简历条目 |

### 0.4 全模块技术审计（2026-11-07，逐模块对照代码与 `.env`）

| 模块 | 现有实现 | 判定 | v2 处置 |
|---|---|---|---|
| 结构化抽取 | 正则（`ingestion/extraction.py`） | ❌ 淘汰 | R2：Qwen 结构化输出 + 溯源校验；正则作 baseline |
| 知识图谱 | networkx 内存图，属性挂边 | ❌ 原型级 | R3：Neo4j + Measurement 本体 + pymatgen 对齐 |
| GraphRAG | Louvain + **字符串模板**社区摘要；正则问句实体 | ❌ 名不副实 | R4：实体链接 + 子图检索 + Text2Cypher |
| BM25 | 自写 tokenizer `[A-Za-z0-9\-\+\.]+` | ⚠️ 缺陷：**中文问句分不出词**；`Na2/3…` 与 `Na0.67…` 不能互相命中 | R4：化学式规范化 token + 中文分词；或启用 **bge-m3 原生稀疏向量** |
| 稠密检索 | bge-m3 仅用 dense | ⚠️ 未用满 | R4：bge-m3 dense + sparse（+ 可选 ColBERT 多向量）三路融合，无需新模型 |
| 融合 | RRF（k=60，带权重） | ✅ 主流 | 保留 |
| 重排 | bge-reranker-v2-m3，`.env` 已开启 | ✅ | 保留，进消融 |
| 切分 | 900 字符递归切分 + 上下文前缀（contextual chunking） | ✅ 上下文前缀是先进做法；⚠️ 按字符非按结构 | R4 可选：小块检索、大块（所在小节）送入上下文 |
| HyDE | 默认开启 | ⚠️ 对数值类科学问题会把**虚构数值**注入查询向量 | R5 消融；数值类问题改为查询改写 / 分解 |
| 规划器 | LLM 结构化输出 + 关键词兜底 | ✅ | 新增 `quantitative_query` 意图 |
| 工作流 | LangGraph **线性 9 节点，无条件边、无循环** | ⚠️ 实为固定流水线，不是智能体 | R4：条件路由 + 证据不足时查询改写重检索（≤ 2 轮） |
| "CRAG" | 置信度阈值 + **用同一查询重检索** | ⚠️ 与 CRAG 原文不符（原文含知识精炼与查询改写 / 网络检索） | R4：改写查询后重检索；论文表述为"受 CRAG 启发的纠错检索" |
| "Self-RAG" | 提示词式的断言自检与改写 | ⚠️ 原版 Self-RAG 需训练反思 token | 论文表述为"Self-RAG 风格的自我反思"，避免盲审质疑 |
| LLM 评判 | 生成 / 评判 / 快速 / 视觉**全部为 `qwen3.8-flash`** | ❌ 自评偏差 | 已修复（ADR-7）：primary=`qwen4-max`、judge=`deepseek-v3.2`、fast/视觉=`qwen3.8-flash`、抽取=`qwen3.7-plus`；R5 仍用 50 条人工标注校准评判一致率 |
| 图像检索 | Chinese-CLIP + EasyOCR | ❌ 不适配：CLIP 训练于自然图像，难以区分 XRD / GCD / CV 曲线 | R2b（必做）：Qwen-VL 生成**结构化图表描述**（图类型、坐标轴、关键读数）→ 文本索引 |
| 评测 | RAGAS 词面代理 + 80 道模板题 | ❌ 不足以支撑结论 | R0 / R5 |
| 长期记忆（MySQL） | 可用 | ➖ 与论文主线无关 | 冻结，论文不写或一句带过 |
| MCP 外部兜底 | 智谱搜索、证据隔离 | ✅ 有特色 | 保留 |
| 工程（FastAPI 分层、认证、测试、Docker） | 完整 | ✅ 企业级 | 冻结；R6 补 CI 与一键复现 |

---

## 1. 目标与成功标准

### 1.1 三重目标

1. **毕业论文**：三个工作量、约 100 页，每章有方法、定量结果、消融、误差分析；与何涛论文形成清晰差异（可验证、带条件、定量评测）。
2. **求职（大模型应用 / 算法工程师）**：可演示的系统 + 可讲清楚的技术决策 + 可量化的指标提升。
3. **企业级**：可复现、可评测、可观测、可增量、成本可控。

### 1.2 北极星指标（目标值，最终以实测为准，不达标如实报告）

| 指标 | 现状 | 目标 | 测量方式 |
|---|---:|---:|---|
| 入库文献数 | 2253 | ≥ 1,500（筛选后） | R1 manifest（已达成） |
| 性能测量记录（带条件） | ≈ 52 | ≥ 10,000 | R2 输出 |
| 关键字段抽取 micro-F1 | 未测 | ≥ 0.80（正则基线预计 < 0.3） | R0 金标准 |
| 幻觉数值拦截（溯源校验） | 无 | 报告拦截率与误杀率 | R2 消融 |
| 三元组抽检精度 | 未测 | ≥ 0.90（200 条随机抽样） | R3 人工核验 |
| 化学式规范化覆盖率 | 无 | ≥ 85% 材料实体可解析 | R3 统计 |
| 数值条件问答准确率 | 未测 | 较 v0.5 系统显著提升（配对检验） | R5 test 集 |
| 不可答题拒答召回率 | 15 题小样本 | ≥ 0.90 | R5 test 集 |
| 全流程复现 | 多步手工 | `make reproduce` 一条命令 | R6 |

### 1.3 冻结范围（v2 期间不做）

- 前端改造（例外：R6 可选加一个"材料数据库浏览"只读页）
- 安全加固、Milvus 迁移、记忆模块（Milvus 已评估：当前量级约 33.8 万 chunk / 4 GB，Chroma 足够，不迁移）
- 对话 / 问答大模型的全量微调、机器学习势函数、DFT（**唯一允许的训练是 R7 的抽取模型 LoRA 蒸馏**）
- 投稿稿渲染与排版（送审后再做）

---

## 2. 关键技术决策（ADR 摘要）

> 每条决策都写进论文"方法"或"系统设计"小节，也是面试高频追问点。

| 编号 | 决策 | 理由 | 放弃的替代方案 |
|---|---|---|---|
| ADR-1 | **评测先行**：先建金标准与指标，再开发抽取 | 没有指标就无法证明任何改进；避免 prompt 过拟合 | 先开发后补评测 |
| ADR-2 | **Qwen 结构化输出 + Pydantic 校验 + 重试** | 百炼兼容 OpenAI 接口，现有 `chat_models.py` 可复用；`response_format=json_object` 后用 Pydantic 严格校验 | 正则扩展（天花板低）；本地模型（3 个月 GPU 风险） |
| ADR-3 | **数值溯源校验**：每个抽取值必须附 `evidence_quote`，程序校验引文存在于源 chunk 且包含该数值 | 程序化、可审计的防幻觉，比"再问一次 LLM"更硬 | 纯 LLM 自检 |
| ADR-4 | **Measurement 实体化** | 容量/保持率的意义依赖电流、电压窗口、圈数、温度，属于 n 元关系，必须实体化 | 属性挂边（条件丢失） |
| ADR-5 | **Neo4j 5 Community** + 唯一性约束 + `MERGE` 幂等批量导入 | 业界标准；支持 Cypher / Text2Cypher；可与何涛工作直接对比 | networkx（无持久化、无查询语言） |
| ADR-6 | **pymatgen 化学式规范化** 为实体对齐第一层 | 化学上严格；`Na2/3Ni1/3Mn2/3O2` 与 `Na0.67Ni0.33Mn0.67O2` 可判等 | 仅语义向量聚类（会把相似但不同的组成合并） |
| ADR-7 | **按角色分离模型与 base_url**：抽取 / 生成 / 评判独立配置，评判用不同模型家族 | 消除自评偏差；百炼平台同时提供 Qwen 与 DeepSeek 系列，可一个账号完成 | 所有角色共用 gpt-4.1-mini |
| ADR-8 | **内容寻址缓存 + 运行清单（run manifest）** | key = sha256(model \| prompt_version \| system \| user)；重跑零成本、结果可追溯到具体 prompt 版本 | 无缓存全量重跑 |
| ADR-9 | **Text2Cypher 带护栏**：只读用户、关键字黑名单、`EXPLAIN` 预检、强制 `LIMIT`、超时；失败回退参数化模板 | 生产环境 LLM 生成查询的标准做法 | 直接执行 LLM 生成的 Cypher |
| ADR-10 | **benchmark 拆 dev / test**，prompt 只在 dev 上调 | 防止对测试集过拟合，结论可信 | 单一集合边调边测 |
| ADR-11 | **LoRA 蒸馏小模型做抽取**：只用通过溯源校验的 qwen3.7-plus 输出作训练数据，在金标准上与教师模型对比 | 降低单篇成本与延迟、可离线部署；训练数据零额外标注 | 直接用人工标注训练（数据量不够）；全量微调（算力不够） |
| ADR-12 | **改性推荐 = 证据检索 + 预测模型 + 不确定性**，每条推荐必须附原文证据与预测区间 | 推荐可审计，不越界成"材料发现" | 让 LLM 自由生成推荐 |
| ADR-13 | **性能预测按文献分组划分**（GroupKFold），并按测试条件分层 | 同一文献的数据同时出现在训练集和测试集会导致指标虚高 | 随机划分 |
| ADR-14 | **可选扩展默认关闭**：纠错检索、图谱查询、稀疏向量均由环境开关控制，异常时降级为原流程 | 保证论文消融（开 / 关对比）可复现，且不破坏已有功能 | 直接改默认流程 |
| ADR-15 | **梯度提升默认用 sklearn，xgboost 仅在无 torch 的独立进程中启用** | xgboost 与 torch 同进程在 macOS 上因 OpenMP 冲突崩溃（已复现） | 强制 xgboost |

---

## 3. 目标架构

```text
              ┌─────────────────────── 离线数据流水线（R1–R3） ───────────────────────┐
 ~2000 PDF ─→ 体检 + 去重(sha256/DOI/标题) ─→ LLM 相关性筛选 ─→ MinerU 增量解析 ─→ full.md
                                                                          │
     chunk 路由（表格 / 图注 / 含数值+单位的结果段） ←────────────────────┘
          │
          ▼
   Qwen 结构化抽取 ─→ Pydantic 校验 ─→ 数值溯源校验 ─→ 单位归一化 ─→ 置信度
          │                                                        │
          ▼                                                        ▼
   内容寻址缓存 / 成本账本                         化学式规范化 → 别名表 → 向量兜底（实体对齐）
                                                                   │
                                                                   ▼
                                      Neo4j（Material / Measurement / Evidence / Publication …）
              └──────────────────────────────────────────────────────────────────────────┘
                                                                   │
              ┌─────────────────────── 在线问答（R4） ───────────────┼──────────────────────┐
 用户问题 → planner → 实体链接 → [Hybrid 检索 + 重排] + [图谱子图] + [Text2Cypher 工具]
          → evidence_gate → (MCP 兜底) → answer → verify(独立评判模型) → finalize
              └──────────────────────────────────────────────────────────────────────────┘
                                                                   │
                         评测层（R0 / R5）：金标准 F1 · 三元组抽检 · QA test 集 · 成本 / 延迟
```

---

## 4. 数据契约

### 4.1 抽取 schema（`backend/infrastructure/ingestion/llm_extraction/schemas.py`）

```python
class Conditions(BaseModel):
    current_density_mA_g: float | None = None   # 归一化后
    c_rate: float | None = None                 # 原文给 C 倍率时保留
    voltage_low_V: float | None = None
    voltage_high_V: float | None = None
    cycle_number: int | None = None             # 该数值对应的圈数（如"第 500 圈保持率"）
    temperature_C: float | None = None
    raw: str | None = None                      # 原文条件片段

class MeasurementItem(BaseModel):
    material_mention: str                       # 原文材料写法
    property: Literal[
        "specific_capacity", "capacity_retention", "average_voltage",
        "initial_coulombic_efficiency", "rate_capacity", "energy_density",
        "diffusion_coefficient",
    ]
    value: float
    unit: str                                   # 归一化单位
    value_raw: str                              # 原文数值+单位
    conditions: Conditions
    evidence_quote: str                         # 必填：原文逐字引文（溯源校验用）
    modality: Literal["text", "table", "caption"]

class MaterialItem(BaseModel):
    mention: str
    formula: str | None
    family_hint: Literal["layered_oxide", "polyanion", "pba", "other", "unknown"]
    structure_type: str | None                  # P2 / O3 / NASICON / …
    dopants: list[str] = []
    synthesis_method: str | None
    evidence_quote: str

class ChunkExtraction(BaseModel):
    materials: list[MaterialItem] = []
    measurements: list[MeasurementItem] = []
```

每条落盘记录额外携带溯源与运行信息：
`record_id, chunk_id, source_sha256, doi, page, table_id, figure_id, extraction_run_id, model, prompt_version, grounding_status(pass|fail|partial), confidence`。

### 4.2 Neo4j 本体（`backend/infrastructure/graph/ontology.py`）

节点：

| Label | 主键 | 关键属性 |
|---|---|---|
| `Publication` | `pub_id`（DOI 优先，否则 sha256） | title, year, journal, family_tag |
| `Material` | `material_id`（规范化化学式哈希或别名簇 ID） | formula_norm, formulas_raw[], family, structure_type, resolvable |
| `Measurement` | `measurement_id` | property, value, unit, value_raw, current_density_mA_g, c_rate, voltage_low_V, voltage_high_V, cycle_number, temperature_C, confidence |
| `Evidence` | `evidence_id` | modality, quote, page, table_id, figure_id, chunk_id |
| `Element` | `symbol` | — |
| `Method` | `method_id` | kind(synthesis / characterization), name_norm |
| `Family` | `name` | — |

关系：

```text
(Material)-[:HAS_MEASUREMENT]->(Measurement)-[:SUPPORTED_BY]->(Evidence)-[:FROM]->(Publication)
(Material)-[:REPORTED_IN]->(Publication)
(Material)-[:CONTAINS {fraction}]->(Element)
(Material)-[:DOPED_WITH]->(Element)
(Material)-[:BELONGS_TO]->(Family)
(Material)-[:SYNTHESIZED_BY]->(Method)
(Publication)-[:CHARACTERIZED_BY]->(Method)
```

所有节点和关系都带 `extraction_run_id`、`graph_version`、`created_at`。

约束（启动时幂等执行）：

```cypher
CREATE CONSTRAINT material_id IF NOT EXISTS FOR (m:Material) REQUIRE m.material_id IS UNIQUE;
CREATE CONSTRAINT measurement_id IF NOT EXISTS FOR (x:Measurement) REQUIRE x.measurement_id IS UNIQUE;
CREATE CONSTRAINT evidence_id IF NOT EXISTS FOR (e:Evidence) REQUIRE e.evidence_id IS UNIQUE;
CREATE CONSTRAINT pub_id IF NOT EXISTS FOR (p:Publication) REQUIRE p.pub_id IS UNIQUE;
CREATE CONSTRAINT element_symbol IF NOT EXISTS FOR (e:Element) REQUIRE e.symbol IS UNIQUE;
CREATE INDEX measurement_property IF NOT EXISTS FOR (x:Measurement) ON (x.property);
CREATE INDEX material_formula IF NOT EXISTS FOR (m:Material) ON (m.formula_norm);
```

### 4.3 运行清单（`outputs/runs/<run_id>/manifest.json`）

`run_id, stage, started_at, git_commit, model, prompt_version, input_hash, n_inputs, n_outputs, n_failed, tokens_in, tokens_out, cost_cny, cache_hit_rate, duration_s`

---

## 5. 分阶段实施

> 每个阶段固定七栏：目标 / 文件 / 步骤 / 量化验收 / 论文去向 / 简历条目 / 风险与保底。

### R0 评测先行（D1–D8，关键路径）

> **状态**：🟡 默认572条标注与先前签字/AI-R0-001修订保留；历史材料F1=1.000不计条件，62/113完全条件一致不当真人盲IAA。AI-R0-007已完成19排除/替换AI裁决并生成617测量/112材料审核工作版，原100既有未定仍在数据内、14候选未定另列；64来源支持候选已整合，1并入原记录。默认文件/旧test未切换，工作版保留提案未整批批准，召回/材料系列/未定裁决及正式冻结仍待完成，R0未验收。

**目标**：在写任何抽取代码之前，建立金标准和指标代码。

**文件**

| 新增 | 用途 |
|---|---|
| `data/gold/annotation_guideline.md` | 标注规范：字段定义、边界案例（区间值、"约"、图中读数不标）、条件归属规则 |
| `data/gold/papers.csv` | 30 篇分层抽样（层状 12 / 聚阴离子 10 / PBA 8），记录选择依据 |
| `data/gold/drafts/*_draft.csv` | 30 篇逐篇标注草稿（572 行）；`scripts/validate_gold_drafts.py` 校验；篇内矛盾与判断记录在 `drafts/conflicts.md` |
| `data/gold/measurements.csv` | 金标准测量记录（572 行 = dev 102 + test 470，17 列，schema 同 4.1） |
| `scripts/build_gold_measurements.py` | 草稿合并 → `measurements.csv`；复用 `check_row()` 校验；重复键含样品与全部条件（§6.2 / §6.3） |
| `scripts/flag_gold_rows.py` → `data/gold/review_flagged.md` | 冻结前人工复核清单，只标判断型行（仅冲突值所在行 / 条件继承 / respectively 配对 / 约与上下界 / 推算），128/572 |
| `backend/infrastructure/eval/matching.py` | 预测与金标准对齐：规范化材料 + property 相同 + 数值相对误差 ≤ 1% 视为匹配；条件单独计分 |
| `backend/infrastructure/eval/metrics.py` | strict/relaxed P、R、F1；每属性 / 每体系分解；条件准确率；bootstrap 95% CI；去重投影；合并写法桶 |
| `scripts/eval_extraction.py` | `--pred <jsonl> --split {dev,test}` → `metrics.json` / `per_property.csv` / `per_family.csv` / `errors.csv`；`--dedup-projection`、`--combined` |
| `scripts/export_regex_baseline.py` | 正则抽取导出，消融 A 组的预测来源 |
| `scripts/summarize_errors.py` | 读 `errors.csv` → 分类计数表 + 按类 / 按篇分层抽样（错误分析用） |
| `scripts/check_gold_quotes.py` | 校验每行 `evidence_quote` 能在 MinerU 解析块中定位；`--fix-modality` 修正误标的 caption/table |
| `scripts/make_reannotation_template.py` | 生成 5 篇盲标模板（2/2/1 分层）与说明 |
| `scripts/annotation_agreement.py` | 原标注 vs 复标：strict/relaxed 一致率（F1） |
| `tests/infrastructure/eval/test_matching.py`、`test_metrics.py`、`test_extraction_metrics.py` | 指标代码单测（含去重、合并桶、体系分解） |

**步骤与完成情况**
1. ✅ 标注规范修订到 v1.1（§1 区间不标、§2.1 条件继承、§6.1–§6.11 去重 / 同值异条件 / 合并写法 / 约与上下界 / respectively 配对 / 冲突取结果段 / 首圈 CE / 圈数推断）。
2. ✅ 标注 30 篇共 **572 行**（dev 102 / test 470；初稿 569 行，P0217 合并后 568，人工 IAA 后并入 4 条复标新增行 → 572），`validate_gold_drafts.py` 0 问题，`build_gold_measurements.py` 合并入 `measurements.csv`，0 重复组。篇内矛盾与判断未定的行记在 `drafts/conflicts.md`（如 P099 的 126.9、P0209 的 100.3/100.4）。
3. 🟡 复标已交回，但当前agreement为修订后对照：113条材料/属性/数值匹配F1=1.000，条件不计入该F1；全部条件一致仅62/113。4条复标新增已并入原稿，原始盲IAA未留存，不称“113行完全一致”。条件差异已由AI辅助裁决应用，历史62/113分母不变、不将后验修订冒充盲IAA；AI-prefill 0.991仅作为模型对照。
4. ✅ 正则 baseline dev 指标：strict **P/R/F1 = 0.000**（`tp=0 fp=11 fn=102`），relaxed F1 **0.177**（`tp=10 fp=1 fn=92`）。strict 归零的原因是正则输出不带 `material_mention`，严格匹配无法归样品——论文中必须如实说明“0 来自材料归属缺失，而非数值错误”。

**已有数字（dev 5 篇，2026-12-11）**

| 组 | 口径 | P | R | F1 | 说明 |
|---|---|---|---|---|---|
| A 正则 | strict | 0.000 | 0.000 | 0.000 | 无材料归属 |
| A 正则 | relaxed | 0.909 | 0.098 | 0.177 | 忽略材料 |
| C LLM（extract_v2） | strict | 0.728 | 0.929 | **0.816** | CI 0.695–0.959；合并写法 4 行移出分母，单独 0/4 |

每体系 dev F1：层状 0.950（47/2/3）、聚阴离子 0.733（22/12/4）、PBA 0.688（22/20/0，FP 集中在 P089 摘要/结论复述）。预测去重与原始同分（runner 已去重，无重复存活）。

**验收**：原572条及79候选已审覆盖，19排除/替换AI裁决和首个版本整合已完成：工作版617测量/112材料、1候选归并，100既有及14候选仍未定，2材料系列未展开/12问题开放或部分。默认572/空材料表未切换；全篇召回、保留提案最终批准及正式冻结仍待完成，R0未验收。51对70字段限定AI裁决已应用留档；原盲IAA未留存，如实披露AI后验修订，不重写旧test。
**论文**：第三章 3.x"评测协议与金标准构建"。
**简历**："设计抽取任务的标注规范与评测协议，建立 600+ 字段金标准，量化基线"。
**风险 / 保底**：标注已按期完成，不再触发降级到 20 篇的保底。

---

### R1 2000 篇文献流水线（D1 启动，后台运行至 D25）

> **状态**：✅ **R1解析任务完成（2253 / 2253 篇，100%）；但P2182源PDF不含完整文章，待补完整源文件。筛选人工抽检51条尚未填写，未报告筛选准确率**。登记 / 去重 / 筛选 / 下载清单 / MinerU 队列 / 并发提交 / 免上传恢复全部验证通过。语料 2253 篇主论文 → 全部解析成功（层状 1839 / 聚阴离子 224 / PBA 63 / other 13 / unknown 114），三大家族合计 2126 篇，目标“正极研究 ≥ 1200 篇”已大幅超出。原挂起的 P0121（`uncertain` 标签）源 PDF 尾部截断、无文本层，MinerU 两次均返回 `parsing failed`，判定为源文件损坏，已用 `scripts/finalize_corpus.py --skip-titles` 从注册表移除（备份 `corpus_registry.backup.jsonl`），因此语料现在 2253 篇、**全部解析完成，无失败项**。
>
> 收尾过程：夜间 500 篇/轮驱动跑完后停在 2194 篇，剩余 60 篇全部是下载侧 `ReadTimeout` / `403`。**未重新上传**——用 `scripts/recover_mineru_batch.py --batch-id <id>` 重查 5 个已提交批次，重新签发预签名 URL 后逐批下载：`407f388e` 49、`75c02fe1` 49、`6eda87cc` 49、`dc1f2b7d` 10、`ca56ee2a` 18，共恢复 59 篇。期间修好恢复脚本一处真实缺陷：`data_id` 由 `title` 生成（非 PDF 文件名），且 60 字符标题 slug 经 `_safe_stem` 会去掉尾随 `_`，原映射只在队列目录里搜、旧批次一律匹配不到；改为从 `corpus_registry.jsonl` 全量反查并复现同一变换。

**目标**：把约 2000 篇 PDF 筛选、去重、增量解析为 Markdown，产出文献筛选流程图所需计数。

**文件**

| 新增 / 修改 | 用途 |
|---|---|
| 修改 `scripts/audit_pdfs.py` | 支持多源目录；输出 DOI、标题 |
| 新增 `backend/infrastructure/ingestion/dedup.py` | 三级去重：sha256 → DOI → 标题归一化相似度（≥ 0.95） |
| 新增 `scripts/screen_corpus.py` | Qwen 基于标题 + 摘要分类：`cathode_research / review / off_topic`，输出理由与置信度；人工抽检 50 篇 |
| 修改 `backend/infrastructure/ingestion/mineru_api.py` | 断点续跑、指数退避重试、每日额度感知、批次进度落盘（现有 manifest 基础上补强） |
| 新增 `data/processed/corpus_registry.jsonl` | 单一事实来源：每篇文献的 sha256、DOI、筛选结论、解析状态、`parse_run_id` |

**步骤**
1. 合并约 2000 篇到 `data/raw/`（或多目录登记），运行体检与去重。
2. 运行筛选；综述类只进入 RAG 语料，**不进入性能数据库**；人工抽检 50 篇，报告筛选准确率。
3. **当天启动 MinerU 后台批量解析**（关键路径）；按 sha256 增量，已解析的论文直接跳过（现语料已解析 2253 篇）。

**验收**：`corpus_registry.jsonl` 覆盖全部 PDF；筛选流程计数齐全；解析成功率 ≥ 95%（失败项逐条记录原因）。
**论文**：第三章"语料构建"＋筛选流程图（PRISMA 风格）。
**简历**："构建 2000 篇 / 2 万多页科技文献的增量解析流水线（去重、LLM 筛选、断点续跑）"。
**风险 / 保底**：MinerU 额度不足时，以 **D14 前完成的篇数**为准冻结语料；必要时申请提额或分账号。

---

### R2 Qwen 可验证结构化抽取（D4–D16）

> **状态**：test25篇A–D旧结果保持原样，B .7992/C .7904/D .7569；dev .816。1934篇全量采用 `r2_integrity_v1` 处理完成：37637原始记录、34942 grounded、32188至少带一项条件。清单、输出、grounding与来源结构检查通过；R2 driver现逐行验证JSON对象及manifest论文归属，90项driver/night/finalizer回归通过。`quality_certified=false`，test最佳B仍低于F1=.80目标0.0008。费用账本累计估算¥139.0994，非供应商账单。

**目标**：用 Qwen 替换正则成为主抽取器，正则保留为 baseline，在金标准上证明提升。

**文件**（新增目录 `backend/infrastructure/ingestion/llm_extraction/`）

| 文件 | 职责 |
|---|---|
| `schemas.py` | 4.1 中的 Pydantic 模型 |
| `router.py` | chunk 路由：优先 MinerU 表格（复用 `loaders._html_table_to_text`）、图注、含"数值+单位"模式的结果段；跳过参考文献、致谢；**报告 token 节省比例** |
| `prompts/extract_v1.md` | 抽取 prompt（字段定义、条件归属规则、3–5 个 few-shot），带版本号 |
| `client.py` | 百炼兼容接口客户端：`response_format=json_object`、Pydantic 校验失败时带错误信息重试（≤ 2 次）、`asyncio.Semaphore` 并发、指数退避、token / 成本记账 |
| `grounding.py` | 数值溯源校验：引文规范化（LaTeX、Unicode 负号、空白）后模糊匹配源 chunk（阈值 ≥ 0.9），且引文中必须出现该数值 → `pass / fail / partial` |
| `normalize.py` | 单位归一化：A/g → mA/g；保留 `value_raw`；电压窗口拆分为上下限；C 倍率不强行换算 |
| `cache.py` | SQLite 内容寻址缓存（key = sha256(chunk) + prompt_version + model） |
| `runner.py` | 编排：路由 → 抽取 → 校验 → 归一化 → 落盘 JSONL + 写 run manifest |
| `scripts/extract_llm.py` | CLI：`--sources --limit --model --prompt-version --concurrency --dry-run`；`--gold-split` 按金标准划分取文献 |
| `scripts/run_r2_ablation.py` | 一次串起 A–D（B `--modalities text`、C 默认路由、D 评 `predictions_grounded.jsonl`），汇总 `outputs/eval/r2/ablation.csv`；ADR-10：同 split 二次运行需 `--force` |

**配置**（`backend/config/settings.py` 新增，按角色分离）：

```env
EXTRACTION_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
EXTRACTION_API_KEY=<DASHSCOPE_API_KEY>
EXTRACTION_MODEL=qwen3.7-plus
EXTRACTION_PROMPT_VERSION=extract_v2   # 冻结，不依据test调整
EXTRACTION_PRICE_IN_PER_MTOK=2      # 元 / 百万 token，成本账本用
EXTRACTION_PRICE_OUT_PER_MTOK=8
EXTRACTION_CONCURRENCY=8
EXTRACTION_MAX_RETRIES=2
CHAT_JUDGE_BASE_URL=          # 评判模型独立 base_url（R4 使用）
```

**步骤**
1. **Pilot（D4–D7）**：5 篇金标准文献跑通，与正则对比。**Go / No-go 门槛**：关键字段 F1 明显高于正则（目标 ≥ 0.6）才进入全量；否则先迭代 prompt 和路由（只在 dev 文献上调）。
2. 在 30 篇金标准上完成**消融实验**（同一模型）：
   - A：正则 baseline
   - B：LLM + 仅正文
   - C：LLM + 正文 + 表格 + 图注（路由）
   - D：C + 数值溯源校验
   - （可选）E：D + qwen4-max 复核低置信记录
   每组报告 P / R / F1、条件准确率、token、成本、耗时。
3. 错误分析：抽 100 条错误样例归类（材料张冠李戴 / 条件错配 / 单位 / 图中读数 / 表格跨行）。
4. 全量运行：按"解析一批、抽取一批"随 R1 推进。

**已完成（dev，2026-12-11）**：prompt `extract_v2` 在 dev 5 篇上 P 0.728 / R 0.929 / F1 0.816（tp 91 / fp 34 / fn 7；合并写法 4 行移出分母，单独命中 0/4）；去重投影与原始同分；21/21 缓存命中、0 次 API 调用。每体系 F1：层状 0.950 / 聚阴离子 0.733 / PBA 0.688。pilot（`d7_pilot`）曾为 0.611，差异来自 prompt 修订与溯源修复，非数据变化。新增脚本：`scripts/run_r2_ablation.py`（串 A–D 并汇总 `outputs/eval/r2/ablation.csv`，同 split 二次运行需 `--force`）、`scripts/summarize_errors.py`（错误分类 + 分层抽样）。

**验收**：目标micro-F1≥0.80；dev .816达到，test最佳B .7992未达到。全量grounded且至少含一项条件的记录32188，达到数量门槛；此数量不等于抽取正确率。验收证据见 `outputs/overnight/20261212-185906/audit_final/audit.json`。签字修订后的条件分数需另建并披露。
**论文**：**第三章核心**：方法（路由、schema、溯源校验、归一化）＋消融表＋错误分析＋数据库统计。
**简历**："基于 Qwen 结构化输出构建科学文献信息抽取系统，关键字段 F1 从 X 提升至 Y；程序化数值溯源校验拦截 Z% 幻觉数值；chunk 路由节省 N% token"。
**风险 / 保底**：百炼限流 → 降并发 + 夜间跑；预算超标 → 只对路由命中的 chunk 抽取（预计已节省大部分 token）。

---

### R2b VLM 图表理解（D18–D22 最小集；全量送审后）

> **2026-12-14来源复核材料完成**：原100图/51篇/顺序未变，228张原文及邻页预览、448张同组原图、图注段落和内容清单位置已绑定。99份完整模型描述/355条观察在页尾折叠，F017缺失保留；100行图级及355行观察级人工字段全空。独立15246项、1534本地链接、228页像素与448图SHA核查通过；JSDOM搜索/折叠/选中标记通过，实际查看4组代表原图/论文页，未称浏览器或科学验收。275保护文件及610输入SHA不变，0外部调用/GPU。入口`outputs/audit/20261214-r2b-source-review-pack/pack/index.html`，报告同级上层`REPORT.md`。此只完成复核准备，F017、人审、qrels、CLIP/VLM对照和正式图谱导入仍待完成。

> **2026-12-14索引接线更新**：已建立默认关闭的独立dense/BM25/hybrid图像索引，并接到实际图像检索/引用通道。已有99条描述按本机English小编码器分为105个384维窗口（6条超512 token，64 token重叠），窗口原文区间/SHA完整保留；99个Evidence与51篇Publication为独立侧表，0 Measurement，未导入Neo4j或切生产默认。原100图候选/99预测/F017缺失/100行空白人审表及run SHA绑定，模型预测类型与人工类型分开。普通文本引用兼容，图像引用保留样本/模型/提示和未审核状态；图中读数不可进入自动实验记录。全仓2456 passed/6 skipped、前端9项/类型检查通过，独立3721项来源核验及105窗口重编码一致。没有qrels，不报告Recall@5或CLIP替代；全库正式索引与质量门仍未完成。权威`outputs/audit/20261214-r2b-figure-index/index_dense_v6_final/`，报告同级`REPORT.md`。

> **2026-12-13 离线评测工程完成，候选视觉描述已试跑**：冻结候选/图像SHA/标签/qrels/排名输入合同及CLI已实现；分类缺预测计错并以全部gold计分，Recall@5按全部相关图并宏平均全部冻结问题，缺排名计零。评测拒绝未完整人工审核声明、ID/SHA错配、格式错误；默认计划尺度100图/10题，小合同须显式标记。eval包惰性加载，`python -S`可离线运行。修正旧图类型helper分母。全仓2111 passed、5 skipped；`make lint`通过，定向107通过，独立36/36通过。合成3图/2题分数仅验证软件。千问 `qwen3.8-flash` 为100图样本生成99条候选描述，F017五次请求失败；独立结构核查27项无错，人工标签和annotator仍各0填写，未算准确率/检索指标。用量估算与未记录失败用量详见`outputs/audit/20261213-r2b-qwen-pilot-v1/REPORT.md`，进一步付费重试停止。真实人工qrels/CLIP对比/正式检索仍待做。报告`outputs/audit/20261213-r2b-eval-entry-v1/REPORT.md`，合同`2026-12-13-r2b-offline-eval-contract.md`。

> **状态**：🟡 图片解析/视觉客户端/JSON导出和可选CPU词项消费者代码已实现；已对100图候选样本实际调用千问并产出99条描述，F017未成功。只读全语料清点确认2253篇已解析文献中有75,490个合格图像引用（75,291个唯一SHA），其中1934篇原始研究有63,363个引用（63,199个唯一SHA），45,603个原始研究图像引用带解析器匹配图注（71.97%）。100张分层人工类型样本已准备（`data/gold/figure_types.csv`，标签全空）；100/100文件SHA有效且唯一。千问输出通过来源结构独立检查；后续独立dense/BM25索引及Evidence侧表已建立（见上方2026-12-14更新），但未导生产/Neo4j，没有准确率/检索质量指标，不能称已替换CLIP。保守估算费用见`outputs/audit/20261213-r2b-qwen-pilot-v1/REPORT.md`；进一步付费重试已停止。全量清点见`outputs/audit/20261213-r2b-corpus-inventory/REPORT.json`，样本审计见`outputs/audit/20261213-r2b-figure-sample-audit/REPORT.json`。

> **真实消费链核查**：99/99条描述加载为独立图表文档，3条预声明词项查询各返回5条带来源候选；151个数值观察均保持未验证、不可作Measurement或训练数据，有效读数置信度统一low。审计额外逐一核对99张图像SHA，未改生产配置。4项消费者回归通过，0网络/模型调用；这是消费链冒烟，未评价相关性/读图正确率。报告`outputs/audit/20261213-r2b-real-description-consumer-smoke/REPORT.md`。

**目标**：替换 Chinese-CLIP，使图表证据可检索、可引用。
- 新增 `backend/infrastructure/ingestion/llm_extraction/figures.py`：Qwen-VL 对 MinerU 切出的图片输出 JSON，包括图类型（XRD / GCD / CV / EIS / SEM / TEM / 结构示意 / 其他）、坐标轴与单位、图注对齐、2～5 条关键观察（如"第 100 圈放电容量约 120 mAh/g"，并标注为图中读数，置信度低）。
- 描述文本进入向量索引，读数进入图谱的 Evidence 节点（`modality=figure`，与正文和表格的读数区分）。
- 评测：人工标注 100 张图的图类型，报告分类准确率；10 个图表检索问题，对比 CLIP 与 VLM 描述的 Recall@5。
- 论文去向：第三章"多模态证据"一节；与师兄论文中的"视觉-文本双重校验"形成对照。

---

### R3 实体对齐与 Neo4j 可溯源图谱（D14–D19）

> **2026-12-14构建侧向量工程完成**：新增BGE-M3近邻候选与受审应用入口，真实CPU编码5275材料/1024维，2734个未解析来源各最多3个同家族目标，8202候选对中543对达固定0.90阈值（215个不同来源），前100项空白人审材料已备。全仓2506 passed/6 skipped，独立187556项及16向量抽样重编码通过；174保护文件/1952输入SHA不变。实际合并0、覆盖率不变，未将相似度当身份判断。报告`outputs/audit/20261214-r3-vector-merge/REPORT.md`；来源图的逐行测量身份与条件/引文保留，未来应用另需显式人审授权。原200条三元组人审和真实Neo4j仍未完成。

> **状态**：🧪 全量离线v2.0已建（1934 publications、34569 measurements、50745 nodes、112203 edges）；自动来源链与边端点检查通过，9张分析图已导出。唯一Material节点组成覆盖率2541/5275=48.17%；逐篇解析调用覆盖率5445/8179=66.57%，均未达85%门槛。未解析节点审计发现2472条在选源记录中无公式、262条公式被现有解析器拒绝；无同mention的漏解析公式、无alias直匹配，未发现安全自动映射。200条三元组待人工。BGE-M3构建侧候选与受审转换工程已补，实际人审合并未做；公式仍为自写解析器；Neo4j真实库验收未完成。

**目标**：把抽取结果变成规范化、可溯源、可查询的知识图谱，并做构效统计分析。

**文件**

| 新增 / 修改 | 职责 |
|---|---|
| `backend/infrastructure/graph/formula.py` | 化学式清洗（LaTeX `\mathrm`、下标、分数 `2/3`）→ `pymatgen.Composition` → `formula_norm`（按元素排序、分数保留 3 位） |
| `backend/infrastructure/graph/entity_resolution.py`、`material_merges.py`；`scripts/material_merge_review.py` | 别名表精确匹配 → 规范化化学式判等；来源行图的bge-m3近邻候选与前100项人审后独立合并入口（当前只生成候选，未实际合并） |
| `data/kg/aliases.csv` | 缩写别名表（NVP、NFM、NNMO、PW、PBA 等），人工维护 |
| `backend/infrastructure/graph/entity_resolution.py: family_from_composition` | 由组成判定正极类别（含 P / S + O → 聚阴离子；含 C + N 配位 → PBA；Na + 过渡金属 + O → 层状氧化物），与 LLM 的 `family_hint` 交叉核对，冲突记入复核表 |
| `backend/infrastructure/graph/ontology.py` | 4.2 本体与约束定义 |
| `backend/infrastructure/graph/kg_store.py` | 驱动封装：约束初始化、`UNWIND + MERGE` 分批（每批 1000）幂等写入、`graph_version` 标记、只读会话；`graph_statistics` 输出节点 / 关系计数、对齐合并率 |
| `scripts/build_kg.py` | `--extraction-run <id> --graph-version v2.0` |
| `scripts/kg_quality_sample.py` ✅ | 分层随机抽 200 条三元组 → CSV（含原文引文）供人工判定 → 回填计算精度与 Wilson 95% 置信区间；测试 `tests/infrastructure/graph/test_kg_quality_sample.py` |
| `scripts/analyze_kg.py` ✅ | 第四章材料学分析的全部图表（7 类分析、≥8 张图）+ `analysis_summary.json`；测试 `tests/infrastructure/graph/test_analyze_kg.py` |
| `scripts/backfill_years.py` ✅ | OpenAlex 批量补发表年份（50 DOI/请求，2171/2208 = 98.3%），供年度趋势图 |
| 修改 `docker-compose.yml` | 新增 `neo4j:5-community` 服务（带健康检查、数据卷、APOC 插件） |
| 保留 `graph/builder.py` | 作为 networkx 离线后端，供 CI 与离线测试 |

**第四章材料学分析（`analyze_kg.py` 输出）**
1. 三类正极的比容量—平均电压分布图（Ashby 风格），按年份着色。
2. 掺杂元素 vs 容量保持率（控制圈数区间与电流密度区间后比较）。
3. P2 vs O3 层状氧化物性能分布对比。
4. 截止电压上限 vs 容量 / 保持率的权衡关系。
5. 合成方法与性能的关联；研究热点的年度变化。
6. 典型材料子图（如 Na3V2(PO4)3、NaNi1/3Fe1/3Mn1/3O2）：多篇文献报道值的离散度分析——**体现"带条件"数据的价值**。

**验收**：结构检查与9张分析图已完成；三元组抽检精度 ≥ 0.90尚待人工；唯一Material节点组成覆盖率48.17%、逐篇解析调用覆盖率66.57%，均未达≥85%；全量未解析实体审计未找到确定性自动映射，2734行人工核对队列见`outputs/audit/20261213-kg-composition-audit/unresolved_materials.csv`；向量候选工程已完成但真实人审/合并未做；Neo4j一条命令重建/真实库仍未验收。
**论文**：**第四章**（本体设计、对齐方法、质量评估、构效分析）。
**简历**："设计 n 元关系本体（Measurement 实体化）与三级实体对齐，构建 10 万级节点可溯源 Neo4j 知识图谱，三元组抽检精度 X%"。
**风险 / 保底**：Neo4j 部署受阻 → networkx + Measurement 节点 + GraphML 导出（本体不变，论文不受影响）。

---

### R3b 数据驱动的性能预测与 SHAP 机理解释（D19–D22）

> **最新CPU候选实验（2026-12-13）**：固定来源协议分别完成fit→calibration→test，未搜索超参。容量/保持率test逐行覆盖95.77%/93.82%，整组覆盖77.45%/81.11%，平均宽度116.60 mAh/g/55.22个百分点；容量整组仍低于名义80%，覆盖增加伴随宽区间，不等于模型科学质量通过。p50 MAE20.9384/12.4661，R²0.50350/0.22114（另一协议，不与旧OOF直接配对）。42018项独立重算0问题，44项新增/全仓1782项测试通过、5跳过。149个保护文件及cache SHA未变。0GPU/API，不接推荐；证据`outputs/audit/20261213-r3b-cpu-calibration-v1/REPORT.md`、合同`2026-12-13-r3b-cpu-calibration-run.md`。

> **2026-12-13补充**：独立来源分组与校准准备工程完成，新增纯数学group-max校准API和默认protocol-only CLI；30篇gold及PDF别名隔离，fit-only特征冻结。真实容量/保持率协议分别14992行/1687组、7444行/1615组，未重新训练或校准，旧区间覆盖不变。候选协议不等同盲test或科学质量通过。独立来源重建22825项0问题；全仓1738 passed/5 skipped。证据`outputs/audit/20261213-r3b-calibration-protocol-v1/REPORT.md`，合同`2026-12-13-r3b-calibration-protocol.md`。

> **状态**：🧪 全量1934篇选源已完成4组模型/16张SHAP图；隔离版本完整复现后指标与样本数一致，新的模型卡单位均反映实际入模单位。grounded比容量（15226行/1712篇）梯度提升MAE=22.01 mAh/g、R²=.486；保持率（7543行/1637篇）MAE=12.80个百分点、R²=.265。留出名义80%区间覆盖76.14%与77.77%，均未达标。五折按论文分组。旧模型及历史快照未覆盖。2026-12-13在1934篇同一Markdown上运行旧正则候选流程，得到6733条候选记录（容量845、保持率5888），其中2166条含解析器可读公式（容量257、保持率1909）；与LLM建模论文的重叠分别188篇/952篇（排除30篇金标后185篇/946篇）。这些仅为块级潜在覆盖：公式和最大测量未建立材料级绑定，候选行均标记`training_eligible=false`，不得拿来训练或比较指标。共同金标测试集尚未冻结，可信正则vsLLM同holdout实验仍未完成。候选扫描：`outputs/audit/20261213-r3b-regex-corpus-candidates/REPORT.json`；旧结果可比性：`outputs/audit/20261213-r3b-regex-comparison-feasibility/REPORT.md`。

**目标**：让第四章有材料信息学方法与材料学结论，并为 R4b 改性推荐提供预测工具。

**文件**

| 新增 | 职责 |
|---|---|
| `backend/infrastructure/ml/dataset.py` | 从 Neo4j / JSONL 导出建模数据：按 property 分任务（比容量、保持率）；按测试条件分层（电流密度区间、圈数区间、电压上限区间）；剔除溯源校验失败的记录 |
| `backend/infrastructure/ml/features.py` | matminer / Magpie 组成特征 + 结构类型 + 掺杂元素 one-hot + 测试条件 + 合成方法 |
| `backend/infrastructure/ml/train.py` | XGBoost 与随机森林、线性回归、kNN 对比；**GroupKFold 按文献分组**；超参数用 Optuna（≤ 50 次试验） |
| `backend/infrastructure/ml/explain.py` | SHAP 全局重要性、依赖图、典型样本局部解释 |
| `backend/infrastructure/ml/predictor.py` | 推理接口：给定组成 + 条件 → 预测值 + 不确定性（分位数回归或集成方差），供 R4b 调用 |
| `scripts/train_property_models.py` | 一键训练、评估、导出模型卡 |

**实验**
1. 主实验：比容量回归、保持率回归（若回归效果差则改为高 / 低二分类）。
2. **数据质量对照**：同一模型分别用正则数据与 LLM 数据训练，比较 MAE / R²。这个实验把工作一与工作二直接串起来。
3. SHAP 结论与已知机理对照（如 Ti / Mg / Cu 掺杂、截止电压上限、P2 / O3 结构差异），一致与不一致的地方都要讨论。

**验收**：全量GroupKFold结果、4张以上SHAP图与预测区间检查已完成；区间覆盖未达到名义80%，需披露；正则数据vsLLM同holdout对照仍待做。当前正则数据仅有85篇旧结果/404条（41条含公式），与全量LLM数据规模及特征来源不兼容；须先定义共同目标、拆分与特征契约，不能把它们当成该对照实验。预测只表示数据关联，不作因果推断。

> **2026-12-13 kNN fit-only 比较候选**：容量 fit 分区9075行/1013来源组，五折Grouped OOF：kNN MAE29.5631、RMSE39.3606、R².1073；均值MAE/RMSE/R²=32.4634/41.6656/−.0004；随机森林23.6409/32.0999/.4062；HistGB23.6900/31.7192/.4202；Ridge33.2021/96.6423/−4.3819。保持率fit分区4574行/969组：kNN MAE14.7232、RMSE19.4950、R².0371；均值基线15.6234/19.8833/−.0017；随机森林13.4433/18.0663/.1730；HistGB13.0948/17.3725/.2353；Ridge15.8900/41.6080/−3.3864。全部参数预先固定，无调参。每折插补/标准化仅用折内训练行；协议保留了既定校准/test/gold隔离，本实验只构造fit分区并计分。该对照是既有数据上的回顾性fit OOF，不是新盲测；历史报告用全数据或既有test的不同协议，不可直接排序或声明独立泛化。kNN不使用样本权重，其他基线用置信权重，目标不完全相同。容量候选独立61项审计通过；保持率初版审计的18项字符串子串命中属于4字符gold编号嵌入更长fit编号，保留v1误报记录并由精确字段v2审计262项通过。两个候选均不是科学质量认证。结果与SHA见`outputs/audit/20261213-r3b-knn-fit-cv-v1/`；项目Python3.11/sklearn1.8，18项合成测试、Ruff通过。
**论文**：第四章后半部分（约 8～10 页）。
**简历**："基于自建文献数据库训练性能预测模型（按文献分组交叉验证），SHAP 解释与已知机理对照验证"。
**风险 / 保底**：R² < 0.3 → 改为分类，重点写 SHAP 规律与数据质量分析；数据量不足 → 只建层状氧化物子集。

---

### R4 检索与工具增强智能体（核心组件实现；集成与评测待收口）

> **2026-12-13查询侧接线补充**：R4查询侧向量实体回退接线及离线验收完成：新增默认关闭开关和显式本地绝对模型目录，惰性CPU工厂限定local_files_only/trust_remote_code=false；描述式查询才回退，别名/化学式/材料/家族/文献约束优先，未知/畸形公式及混合未知出处不能替换。向量只选唯一已有Material ID，原测量、条件、引文及paper/evidence ID不变；无效向量/并列/同名歧义安全拒绝。图/别名和模型文件元数据变化均使有界缓存失效。194项相关回归通过、2跳过，全仓2007 passed、5 skipped，Make lint及专项Ruff通过；独立47项反例与模型文件更新缓存试验通过，最终复核137项通过。180保护文件含两版图谱/教师cache/数字账本SHA未变。全程假向量/假加载器，0真实编码/模型下载/API/GPU；功能未开启，真实检索质量、正式QA和R3实体合并仍未验。证据outputs/audit/20261213-r4-vector-fallback/REPORT.md，合同2026-12-13-r4-vector-fallback-contract.md。

> **2026-12-13本地真实编码器冒烟**：使用已有本地`BAAI/bge-small-en-v1.5`，生产工厂CPU/local_files_only加载耗时4.06秒；3个材料标签+3条英文描述式查询输出有限归一化384维向量，重复编码差异0，网络拦截0尝试。真实图检索分支在每个材料各一条来源路径的12节点/12边审计副本上运行；固定余弦阈值0.80下3条查询均无文档返回。它只证明本地模型/分支可运行，不证明检索质量或中文效果；开关仍关闭。失败的首轮查询也保留为审计记录。R4相关回归72项通过。报告`outputs/audit/20261213-r4-real-encoder-smoke/REPORT.md`。

> **状态**：🟡 实体别名/公式链接、图工具/护栏、查询改写、分词和稀疏组件已有；v2离线消费者及结构化引用/回答/验证链已接（GRAPH_V2_DIR默认关闭），图工具条件回退已修。一次答案重写默认关闭，只有高置信独立Judge明确标为可纠正错误或同源冲突、且证据锚点可追溯/策略允许时才尝试；评判缺失、低置信、证据不足、主题/条件不匹配和旧式verifier均跳过。R4相关规则回归72项通过；本地真实bge-small CPU加载/编码及三条查询冒烟完成，但固定阈值下0命中，未得检索质量证据。全局开关仍关闭，端到端QA与R3实体合并未验收。

**目标**：让问答系统能回答"带条件的定量问题"，并修复 GraphRAG。

**文件**

| 新增 / 修改 | 职责 |
|---|---|
| `backend/infrastructure/graph/entity_linking.py` | 问句实体链接：别名表 → 化学式规范化 → 向量近邻；`retrieve_from_graph` 已用它扩展查询词并按组成匹配节点（`Na2/3…` 可命中 `Na0.67…`） |
| `backend/infrastructure/tools/cypher_guard.py` | 护栏：拒绝 `CREATE / MERGE / DELETE / SET / REMOVE / DROP / LOAD CSV / CALL dbms|apoc.*write`；`EXPLAIN` 预检；强制 `LIMIT ≤ 200`；超时 10 s；只读数据库用户 |
| `backend/infrastructure/tools/text2cypher.py` | schema 提示 + few-shot → Cypher → 护栏 → 执行 → 结果附带 `evidence_id` 以便引用 |
| `backend/infrastructure/tools/query_templates.py` | 10 个参数化高频意图模板（按材料查性能、按条件筛选、掺杂对比、按类别排序等），作为 Text2Cypher 失败时的回退 |
| 修改 `backend/infrastructure/graph/retrieval.py` | GraphRAG 改为：链接实体 → 1–2 跳子图（Measurement + Evidence 引文）→ 结构化上下文；社区摘要改为离线 LLM 生成（可选） |
| 修改 `backend/workflows/research/graph.py` | planner 新增 `quantitative_query` 任务类型 → 路由到图谱查询工具节点；结果进入 evidence_gate |
| 修改 `backend/config/settings.py` | `CHAT_JUDGE_BASE_URL / CHAT_JUDGE_MODEL` 独立；`RERANKER_ENABLED=true` 默认开启 |
| 修改 `backend/infrastructure/retrieval/text_index.py` | 分词器升级：化学式先规范化成统一 token；中文按字或 jieba 分词（修复中文问句的 BM25 失效） |
| 新增 `backend/infrastructure/retrieval/sparse.py` | 启用 bge-m3 稀疏向量（lexical weights），与 dense、BM25 一起进入 RRF |
| 修改 `backend/workflows/research/graph.py`（条件边） | `evidence_gate` 证据不足 → `rewrite_query` 节点 → 重检索（最多 2 轮）→ 仍不足再走 MCP / 拒答；`verify` 不通过 → 回到 `answer` 重写一次 |

**模型分工（已落地，ADR-7）**：生成 `qwen4-max`；评判 `deepseek-v3.2`（不同家族）；快速/规划/HyDE/筛选 `qwen3.8-flash`；抽取 `qwen3.7-plus`。
**验收目标（尚未完成）**：报告 Text2Cypher 在 dev 集上的可执行率与结果正确率；护栏单测覆盖全部黑名单与注入样例；端到端可回答"1C 下容量 > 150 mAh/g 的 O3 材料"类问题并给出逐条引文。
**论文**：第五章方法部分（工具增强、护栏、实体链接、独立评判）。
**简历**："实现带安全护栏的 Text2Cypher 工具与 LangGraph 工具路由，支持带条件定量查询；三级实体链接替代规则匹配"。
**风险 / 保底**：Text2Cypher 准确率低 → 以模板查询为主、Text2Cypher 为辅，论文报告两者对比。

---

### R4b 改性策略推荐（D21–D24）

> **状态**：🟡 独立排序函数保留family、property、unit、显式标量条件及逐项同条件规则；predictor拒绝属性/单位不符输入。2026-12-13离线扫描发现三个计划案例有部分严格同条件候选/基线签名，但图谱中334个Material跨论文复用、其中241个含掺杂边；8163/22144条候选测量的掺杂边无法归属到来源论文。选源材料记录虽有论文ID和引文，但缺chunk/grounding，建图将`DOPED_WITH`合并到跨论文共享Material，无法恢复改性关系的文献级出处。因此`recommend()`现已在读取数据库前fail-closed；纯排序函数只接受同论文/同样品的verified改性证据及明确verified-undoped控制证据。条件/截止时间相关31项回归通过。当前不路由到planner/workflow、不接预测打分；来源观察sidecar与独立v2.1离线图现已实现并通过严格结构验收；全部主张仍未验证，明确对照0，重开前仍需受信审核和真实留出/案例实验。扫描数只说明同条件证据交集存在，不是推荐质量。报告：`outputs/audit/20261213-r4b-condition-feasibility/REPORT.md`及`outputs/audit/20261213-r4b-provenance-design/REPORT.md`。
> **论文定位**：第五章 5.x 节（案例研究 + 留出验证），不作为独立工作量的贡献点；第五章的主贡献是带条件定量问答，推荐只是它的一个输出形态。

**目标**：给定基体材料与目标（如"提高 4.3 V 以上循环保持率"），输出**带证据和预测区间**的候选改性策略排序。

**流程**
```text
目标解析（planner）→ Text2Cypher 检索同类基体的掺杂 / 包覆记录与证据
  → 候选策略集合（只来自文献中出现过的策略）
  → predictor.py 预测各候选在指定条件下的性能与不确定性
  → 综合排序（证据数量 × 预测值 × 置信度）→ 每条附原文引文、预测区间、风险提示
```

**文件**：`backend/infrastructure/tools/recommend.py`、`backend/infrastructure/ml/predictor.py`、`tests/infrastructure/tools/test_recommend.py`。R4b及预测器相关测试与R6资产导出回归合计27项通过；项目环境Ruff、`py_compile`和`git diff --check`通过。

**来源与安全门（2026-12-13）**：v2.0的`DOPED_WITH`边挂在共享Material节点，没有来源属性；“无掺杂边”也不等于文献明确报告未掺杂对照。`recommend()`因此暂不查询该图谱，返回`not_rankable/modification_provenance_unavailable`。纯排序函数的候选合同要求同论文、同样品且grounding通过的改性证据；baseline合同要求同论文、同样品的明确undoped control及grounding通过的引文。新增独立`kg-r4b-v2.1`已通过paper-scoped观察连接Measurement、Publication、Evidence、canonical Material与Element；关联须严格同论文/样品及同规范材料，公式冲突拒绝。新图没有共享DOPED_WITH，保留25382条未验证观察；baseline明确control仍为0。来源定位不能升级claim，推荐仍关闭。当前快照`data/kg/v2.1-r4b-provenance-20261213-v2/`；合同与报告分别为`2026-12-13-r4b-material-observation-contract.md`、`outputs/audit/20261213-r4b-observation-provenance-v2/REPORT.md`。

**预测限制**：全量名义80%预测区间覆盖为76.14%（比容量）/77.77%（保持率），均未达标；图谱候选查询也没有保证为每项材料提供可解析公式。因此当前模型输出不能作为指定条件下推荐的证据或排序分数；完成校准与输入契约后再评估联动。

**评测**：
1. **留出验证**：隐藏某一时间点之后发表的文献，看推荐能否排出这些文献后来报道的有效策略（Hit@3 / Hit@5）。
2. 3 个案例研究（层状氧化物高压稳定性、NVP 倍率性能、PBA 循环稳定性）。

**边界声明（写入论文）**：推荐仅基于已有文献证据与统计模型，是"候选策略排序"，不是"新材料发现"，需实验验证。
**论文**：第五章一节（约 4～5 页）。
**风险 / 保底**：留出验证命中率低 → 只保留案例研究，并如实讨论原因（数据稀疏、条件不可比）。

---

### R5 Benchmark v2 与系统实验（D16–D25）

> **2026-12-14检索输入/S1补齐**：发现默认chunk_preview不存在，现新增注册表绑定的独立检索快照，2253主论文中2136篇纳入（1934研究/115综述/87计算），117无关及15重复记录排除。256944原文片段绑定183040字段，P2182仍标不完整。S1纯BM25+单次生成接入runner，完整BM25三查询及现有RetrievalService读取8文档/8引用通过；生成仅合成，无正式QA分数。实际全量触发的V0/0分词除零已在词元边界修复，原数据不改。独立4673172项及最终全仓2585 passed/6 skipped；报告`outputs/audit/20261214-retrieval-corpus/REPORT.md`。默认生产配置未切，dense/sparse/CLIP统一索引、历史S2和S3/S4受控配置仍待完成。

> **2026-12-14结果绑定/配对工程完成**：逐题保存完整题集/参考合同/实际输入SHA、题量/位置、原回答/引用和可得token；汇总与比较拒绝缺题、同ID变题、合同漂移、伪造分数或引用，未知用量保持null。新增只读`compare_qa_runs.py`和运行manifest/独占输出目录保护。新增51测试、全仓2557 passed/6 skipped；12道合成题两组24结果及462项独立检查、6类CLI反例通过。原题库/金标未改，0真实模型/API/GPU。本次不是正式S0–S4结果，C类语义/人审校准与完整调用费用仍待完成。报告`outputs/audit/20261214-r5-run-comparison/REPORT.md`。

> **状态**：🟡 离线基础评分、统计、集合F1/ties-aware Kendall τ-b及显式`numeric_record`合同已实现。新合同要求完整材料标签/属性/数值/单位/显式条件全部匹配，严格JSON、SI尺度大小写、机器误差条件比较及reference先验；runner只传通用格式，汇总拆开覆盖率/分母并保存题库和合同SHA。CSV字段可传到冻结JSONL，冻结前先验证全部行；legacy numeric仍不核对条件，旧结果未重算。全仓1527 passed、5 skipped，make lint及专项Ruff通过；31个独立合成反例预期全匹配。独立60条A类预览（dev8/test52）verified全空，不是正式题库。原131条/14列候选SHA未变、verified全空；3条全语料排名题缺显式合同，且无C类题。人工答案/出处/条件充分性、自由文本条件语义、C类rubric、50条Judge校准及正式S0–S4仍未做。验收：`outputs/audit/20261213-r5-numeric-record-v1/REPORT.md`；合同：`2026-12-13-r5-numeric-record-contract.md`；原候选机械审计：`outputs/audit/20261213-r5-candidate-integrity/REPORT.json`。

**目标**：用可信 benchmark 给出第五章全部定量结论。

**Benchmark v2**（`data/benchmark/v2/{dev,test}.jsonl`，dev 50 / test 150）

| 类别 | 数量 | 答案形式 | 主指标 |
|---|---:|---|---|
| A 带条件数值查询 | 60 | 数值 + 单位 + 条件 | 数值准确率（相对误差 ≤ 2%）、条件匹配 |
| B 对比 / 聚合 / 排序 | 40 | 集合或排序 | 集合 F1 / Kendall τ |
| C 机理与解释 | 50 | 要点 rubric + 必需引用 | rubric 得分、引用精度 / 召回 |
| D 不可答 / 诱导（虚构化学式、语料外体系） | 30 | 应拒答 | 拒答精度 / 召回 |
| E 多跳（材料 → 测量 → 证据 → 文献） | 20 | 实体 + 引用 | 精确匹配 |

规则：题目**不得出现论文编号或系统内部指代**；A、B、E 类答案从金标准或 Neo4j 生成后**人工逐条核对**；C 类 rubric 由人工撰写。

**对比系统**

| 编号 | 系统 |
|---|---|
| S0 | Qwen-plus 直接回答（无检索）；s0_plan保留原口径，受控入口已备，真实模型/正式协议待验 |
| S0-common（补充控制组） | 与S1–S4共同primary直接回答，无检索；单独命名，不将当前primary冒充Qwen-plus，正式比较范围待冻结 |
| S1 | BM25 RAG；同一共同primary、注册表快照与受控逐题记录已接，正式QA未执行 |
| S2 | v0.5公开源码49c7089（Hybrid + GraphRAG + Verify）；源码/共同输入/原生受控问答及共享评分器适配工程已备，真实全量dense/Hybrid资源与模型/正式实验待验 |
| S3 | v2 去掉图谱工具 |
| S4 | **v2 完整系统** |
| 消融 | S4 分别去掉：独立评判 / 重排 / 实体链接 / 溯源后的数据（改用正则数据）/ HyDE（开或关）/ 稀疏向量 / 查询改写循环 |

**评判模型校准**：随机抽 50 条回答做人工判定，报告 LLM 评判与人工的一致率（Cohen's κ）。只有校准合格后，LLM 评判的分数才在论文中作为主指标使用。

**文件**：`backend/infrastructure/eval/qa_eval.py`、`backend/infrastructure/eval/stats.py`（bootstrap、McNemar 配对检验）、`scripts/run_qa_eval.py`；`workflow_protocol.py`/`scripts/prepare_qa_workflows.py`用于隔离候选配置，原生S3/S4受控入口与历史S2独立进程接线已备，真实全量资源/模型及正式实验待验。完整实体链接消融已有独立无归并图/查询与资源检查；正则数据替换也已有独立图、regex_data配方及原文重放检查，两者正式QA仍未执行。不得把向量回退开关当完整实体链接消融。✅ `scripts/export_thesis_assets.py`已实现并导出预览资产，含来源SHA及final=false；历史抽取流水线已结束，统一索引CPU任务仍进行，后续产物另存隔离目录。
**附加指标**：每题延迟 p50 / p95、每题成本、工具调用成功率。RAGAS 降为辅助指标。
**验收**：S0–S4 + 消融在 test 集全部跑完；主结论附显著性检验；失败样例分析 ≥ 30 条。
**论文**：**第五章结果部分**；原 80 题与 RAGAS 结果放入附录作为"v0.5 预实验"。
**简历**："构建 200 题领域 benchmark（dev / test 隔离），系统性对比 5 个系统与 4 组消融，数值问答准确率提升 X 个百分点（p < 0.05）"。
**风险 / 保底**：时间不足时 test 集降至 100 题，C 类降至 25 题。

---

### R7 LoRA 蒸馏抽取模型与 vLLM 部署（D26 之后，训练在实验室 GPU 后台运行）

> **状态**：🟡 本轮来源候选工程完成，R7整体未训练。`r7_source_candidate_v2`真实缓存重建2370例（2268 train/102 val、1387篇）；7433批全命中、30篇金标及PDF别名隔离。逐例来源/严格原始target/配置与文件链独立审计96432项0错误；全仓1658 passed、5 skipped，专项139项及lint通过；66个保护文件和教师cache SHA不变。旧6565/344仅历史候选，早期审计已标历史；权威目录`candidate_data_v2/`与`source_audit_final_v2/`。所有产物仍candidate_only、材料/条件support not_assessed、quality_certified=false、training_authorized=false，未产生模型卡/正式对比。合同`2026-12-13-r7-source-candidate-contract.md`；报告`outputs/audit/20261213-r7-teacher-data-readiness/REPORT.md`。

**目标**：用 R2 的高质量抽取结果蒸馏出一个可本地部署的小模型，比较它与 qwen3.7-plus 的准确率、成本和速度。

**数据**
- 训练集：qwen3.7-plus 抽取结果中**溯源校验 = pass** 的 chunk → 输出对（预计数万条，按文献去重）。
- **金标准 30 篇及其所有 chunk 严禁进入训练集**（按 sha256 过滤，写单测）。
- 验证集：从训练文献中按文献留出 5%。

**训练**
- 框架：LLaMA-Factory 或 ms-swift；基座 Qwen3-4B（24 GB 显存 LoRA）；有 ≥ 48 GB 显存时补充 Qwen3-8B（或用 QLoRA）。
- 超参数小范围搜索：rank ∈ {16, 32}、学习率 ∈ {1e-4, 2e-4}，1～2 个 epoch。
- 文件：`scripts/prepare_lora_data.py`、`training/lora/{config_qwen3_4b.yaml, merge_and_serve.sh}`；⬜ `docs/MODEL_CARD.md` 待训练完成后编写。

**部署与评测**
- vLLM 部署（兼容 OpenAI 接口）→ `EXTRACTION_BASE_URL` 直接指向本地服务，**R2 流水线无需改代码**。
- 在金标准上对比：qwen3.7-plus（教师）、Qwen3-4B 零样本、Qwen3-4B LoRA（如有 8B 一并对比）。
- 指标：字段 F1、JSON 合法率、溯源校验通过率、吞吐（篇 / 小时）、p50 / p95 延迟、单篇成本（API 费用 vs GPU 电费和折旧估算）。
- 训练数据量曲线：10% / 30% / 100% 训练数据 → F1。

**验收**：LoRA 模型在金标准上的 F1 已报告（目标：达到教师的 90% 以上）；vLLM 服务可被 R2 流水线调用；模型卡完成。
**论文**：第三章一节"轻量化抽取模型"（约 5～6 页）。
**简历**："以溯源校验后的数据做 LoRA 蒸馏，4B 模型达到教师模型 X% 的 F1，vLLM 部署吞吐提升 Y 倍、单篇成本下降 Z%"。
**风险 / 保底**：GPU 排队 → **D15 前预约**，训练放夜间；8B 跑不动 → 只做 4B；效果差 → 报告数据量曲线和错误类型，作为"蒸馏的边界"讨论。

---

### R6 工程收尾与可复现发布（D23–D25）

> **2026-12-13前端发布检查**：现有Node25环境的类型检查、12文件54项测试、Next生产构建，以及编译服务器首页/静态资源/API代理11项本机检查通过。新增独立frontend CI job（Node22与Compose一致，锁文件安装→构建→类型检查→测试），原backend job保留，尚未运行远端CI。独立空目录离线安装因npm缺`zwitch-2.0.4.tgz`缓存失败，未联网补包，不能称干净环境验收。报告`outputs/audit/20261213-r6-frontend-validation/REPORT.md`。

> **2026-12-13最新补强**：R6→R7精确来源回放入口及总审计补强完成：显式快照恢复逐篇预算/教师配置，选源集合与原manifest逐项相同，候选来源审计先于CPU模型，每个模型前后检查选源和来源SHA；缺失/篡改/授权夸大均不能报完成。总审计现场重放来源，旧报告必须匹配当前范围；资产白名单已修复路径穿越和符号链接。真实重建2268 train/102 val，5份候选/来源文件逐字节一致，P0543预算2000保留；96432来源检查和16个最终门全部通过。225项专项/全仓1908 passed、5 skipped，Make lint通过，174保护文件/cache/数字账本未变。独立复核165项及7项变更攻击通过。未重跑整条graph/四组模型/资产流水线，干净环境/远端CI仍待验；候选未认证、训练未授权，0 API/GPU。证据outputs/audit/20261213-r6-r7-replay-gate/REPORT.md，合同2026-12-13-r6-r7-replay-gate.md。

> **状态**：🧪 Makefile已补status/night/assets/eval-qa/reproduce；同机`make reproduce`从已有缓存完成全链，使用`v2.0-reproduce-20261213-130205`隔离图谱版本并生成87项`final=false`资产快照。独立审计22项结构检查全通过。计划范围`make lint`及全量`make test`分别通过（1243 passed、5 skipped）；干净环境未验收，离线Conda缓存缺少mpi/libgfortran包，远端CI也未运行。

| 项 | 内容 |
|---|---|
| CI | `.github/workflows/ci.yml`：backend的ruff+pytest；frontend的Node22锁文件安装、生产构建、类型检查和Vitest。当前无Neo4j service container，远端CI未跑；不要把本机通过写成远端通过 |
| 容器 | `docker compose up` 启动 backend + frontend + neo4j |
| 一键复现 | `Makefile`：`make corpus / extract / eval-extraction / kg / eval-qa / assets / reproduce` |
| 可观测 | 开启 LangSmith tracing；成本账本汇总（各阶段 tokens / 元） |
| 文档 | `docs/DATA_CARD.md`（数据来源、筛选、字段、已知偏差、版权边界：只发布抽取事实与 DOI，不发布 PDF）；`docs/PROMPT_CARD.md`（prompt 版本、模型、已知失败模式） |
| 发布 | Git tag `v1.0-thesis`；README 新增"结果复现"一节 |
| 可选 | 前端只读页"材料数据库浏览"（按类别 / 性能 / 条件筛选 → 跳转证据原文） |

**验收**：在全新环境（新 conda 环境或 Docker）按 README 跑通 `make reproduce`（使用缓存，不重复花 API 费用）。

---

## 6. 时间表（从启动日起 25 天）

> 原表以 11/09 为锚点，已随语料冻结和代码完成作废。下表以**启动日 = D1** 重排：把 D1 换成实际开始日期即可得到日历日期，D25 为送审前最后一天；导师确认的送审日不同时按比例伸缩。已经写完的代码不占排期，只保留验证与实验。

| 周 | 天数 | 开发 | 写作 | 里程碑 / 门槛 |
|---|---|---|---|---|
| W1 | D1–D7 | **R0**：`queue_mineru.py --family layered_oxide --max 60 --run` 解析层状文献 → `select_gold_papers.py` 选 30 篇 → 试标 3 篇、修订规范、开始标注；**R1**：300 篇队列后台解析；**R2**：5 篇 pilot | 绪论框架；**一页纸方案找导师确认** | D5 金标准选文定稿；**D7 pilot Go / No-go**（F1 ≥ 0.6） |
| W2 | D8–D14 | **R0**：标注收尾、复标 5 篇、正则 baseline；**R2**：消融 A–D；**R3**：建图与 Neo4j 导入准备 | 第二章 | D10 金标准 ≥ 500 条；D12 消融表初版；**D14 语料冻结** |
| W3 | D15–D21 | **R2**：全量抽取（按解析进度）；**R3**：Neo4j 导入 + 200 条三元组抽检；**R3b**：性能预测 + SHAP；**R7**：数据构造并启动夜间训练 | **第三章**（随做随写） | D18 图谱可查；D20 三元组精度；D21 预测模型与数据质量对照 |
| W4 | D22–D25 | **R5**：benchmark v2 出题 + S0–S4 跑分 + 显著性；**R4b**：3 个案例；**R2b**：100 张图最小集；**R7**：评测与 vLLM；**R6**：CI、`make reproduce`、图表导出 | 第四、五章、摘要、结论 | D23 benchmark test 集冻结；**D25 全部实验数字冻结** |
| 送审后 | D26+ | **R2b 受控图像集**（先筛选和核算，再评估视觉模型）；**R4b** 留出验证；R7 补 8B 对比 | 修订、答辩 PPT、演示脚本 | 答辩前完成 |

**压缩说明**：25 天装不下原先 7 周的量。上表保住六个不可砍项（金标准、溯源校验、三元组抽检、评判独立、BM25 修复、R3b）和四项拓展的**最小可写实验**；R2b全语料清点发现原始研究有63,363个合格图像引用（45,603个带解析器匹配图注），旧约3万张估算已作废。全量视觉调用需先筛选和核算；R7的8B对比仍需排队。若送审日能延到D35，优先把R2b受控图像集实验拉回送审前。

送审后到答辩：答辩 PPT、5 分钟演示脚本、R7 补做 8B 与更多部署对比、简历打磨、数据集论文投稿。

---

## 7. 论文结构映射（目标约 110 页）

| 章 | 标题（暂定） | 对应阶段 | 页数 |
|---|---|---|---:|
| 摘要 / 目录 | — | — | 8 |
| 1 | 绪论（钠电正极、材料文献挖掘、LLM 信息抽取、材料知识图谱、材料信息学、RAG 与智能体） | — | 12 |
| 2 | 理论与技术基础（正极材料与电化学指标、结构化抽取与参数高效微调、知识图谱本体、机器学习与可解释性、检索增强与工具调用、评测方法） | — | 12 |
| 3 | **工作一**：面向大规模文献的可验证多模态结构化抽取与轻量化抽取模型 | R0 R1 R2 R2b R7 | 26～28 |
| 4 | **工作二**：带测试条件的可溯源知识图谱与数据驱动的构效建模（层状氧化物为主，P2/O3 结构差异、掺杂效应、截止电压—容量权衡） | R3 R3b | 26～28 |
| 5 | **工作三**：知识图谱工具增强的带条件定量问答（改性策略推荐作为 5.x 一节，不单列为贡献） | R4 R5（R4b 为节） | 18～20 |
| 6 | 结论与展望 | — | 3 |
| 参考文献 / 致谢 / 附录 | 附录含 v0.5 预实验、标注规范、prompt 卡片、模型卡 | — | 9 |

**主线（答辩一句话）**：同一份可验证数据，向下蒸馏出可部署的抽取模型（R7），向上支撑图谱与性能预测（R3 / R3b），最终汇入可审计的带条件定量问答（R4 / R5）。

**贯穿三章的第二条主线：误差传播**。抽取层的每一类错误（材料张冠李戴、条件错配、单位换算、表格跨行、图中读数）都能沿"记录 → 图谱 → 答案"往下追踪：第五章用同一批已标注的错误样本，报告每一类错误在图谱中的形态（错挂到哪个材料、条件落到哪个格子）和在问答中的失败率（哪类问题会因此答错）。这条线把三个工作量从"同一系统的三个阶段"变成"同一命题的三个层面"，也是回答"为什么不是三篇论文"的直接依据。数据基础已经具备：`grounding_status`、`confidence`、`extraction_run_id` 全链路落盘。

**两章定位的调整说明**：
- 第四章加重材料学分量。全文的立身之本是材料学结论，不是机器学习应用；第四章须写透 P2/O3 结构—性能差异、掺杂元素与容量保持率（控制电流密度与圈数区间后比较）、截止电压上限与容量的权衡，SHAP 结论逐条与已知机理对照，一致与不一致都讨论。
- 第五章收窄为单一主张："带条件的定量问答必须依赖结构化图谱"。承重墙是 S3（去掉图谱工具）与 S4（完整系统）在带条件数值题上的差距，benchmark 的 A 类题须设计成普通检索原理上答不出的多文献条件聚合题。改性策略推荐降级为案例研究一节，避免"三个东西拼一章"。

**与何涛论文的差异化**（写入绪论 1.3 和各章引言）：
- 他：多模态知识图谱 + 微调专家模型 + 多智能体辩论 + DP 势函数，**以案例展示为主**。
- 本文：**带测试条件的数值级抽取 + 程序化溯源校验 + 化学严格的实体对齐 + 工具增强查询**，**每个环节都有金标准 / 抽检 / benchmark 的定量证据**。
- 可选：若能获得 DeepSIBC 接口，在 R5 中作为对比系统 S5。

---

## 8. 求职资产（大模型应用 / 算法工程师）

**简历项目条目草案**（数字待实测后填写）：

- 主导科研文献智能平台 SIB-CKG（FastAPI + LangGraph + Neo4j + Next.js，约 2 万行代码、1.5 万行测试）。
- 基于 Qwen 结构化输出 + Pydantic 校验构建信息抽取流水线，处理 2000 篇 / 2 万多页文献；chunk 路由节省 N% token；关键字段 F1 从 X 提升到 Y。
- 提出程序化数值溯源校验，拦截 Z% 幻觉数值，误杀率 W%。
- 设计 n 元关系本体与三级实体对齐，构建 10 万级节点可溯源知识图谱，三元组抽检精度 P%。
- 实现带护栏的 Text2Cypher 工具与 LangGraph 工具路由；构建 200 题 benchmark（dev / test 隔离），数值问答准确率较基线提升 K 个百分点（p < 0.05）。
- 工程化：内容寻址缓存、成本账本、CI、Docker 一键部署、`make reproduce` 全流程复现。
- 以溯源校验后的数据做 LoRA 蒸馏（LLaMA-Factory / ms-swift），Qwen3-4B 达到教师模型 X% 的 F1；vLLM 部署后吞吐提升 Y 倍、单篇成本下降 Z%。
- 基于自建数据库的性能预测（XGBoost，按文献分组交叉验证）与 SHAP 解释；在此基础上实现"证据 + 模型 + 不确定性"的改性策略推荐，留出验证 Hit@5 = H。

**面试准备清单**：每条 ADR 的"为什么、替代方案、代价"；3 个失败案例及修复过程；成本与延迟数字；5 分钟系统演示脚本。

---

## 9. 风险管理

### 9.1 风险登记（预防 / 触发信号 / 预案）

| # | 风险 | 预防 | 触发信号 | 预案 |
|---|---|---|---|---|
| 1 | 进度滑坡 | 每项任务设时间上限；W3 起随做随写；代码交给 AI 辅助，人的时间集中在标注、实验、写作 | 任一里程碑延误 > 2 天 | 执行 9.2 砍需求顺序 |
| 2 | 抽取 F1 不达标 | D7 前 5 篇试跑；只在 dev 文献上调 prompt；表格优先；难例交给 qwen4-max | D7 F1 < 0.6 | 收窄到 4 个核心字段 + 层状氧化物优先；R7 / R4b 顺延至送审后；如实报告 + 错误分析 |
| 3 | 金标准标注耗时 | 先试标 3 篇修订规范；LLM 预填 + 人工修正（披露） | 3 天完成 < 10 篇 | 降到 20 篇（约 350 条） |
| 4 | MinerU 额度或失败 | D1 立即启动；先筛选再解析，研究论文优先、综述最后 | 日均 < 150 篇 | 申请提额；用实验室 GPU 本地部署 MinerU；D14 冻结 |
| 5 | API 预算 / 限流 | 缓存 + 段落路由 + 成本账本；预算上限 800 元 | 单日超支或报错率 > 5% | 降并发 + 夜间跑；百炼上切换 DeepSeek 模型 |
| 6 | Neo4j 上手慢 | Docker 一条命令；存储接口与本体分离 | 2 天内导不进数据 | networkx + 同一本体 |
| 7 | 性能预测 R² 低 | 按测试条件分层；GroupKFold | R² < 0.3 | 改分类；重点写 SHAP 规律与数据质量对照 |
| 8 | v2 系统未显著优于基线 | dev / test 隔离；实验前写下假设 | test 集差异不显著 | 如实报告，按题型分析何时有效 |
| 9 | **GPU 排队 / 显存不足** | D15 前预约；先用 4B | 训练 2 天内排不上 | 夜间训练；QLoRA；只做 4B |
| 10 | **LoRA 效果差** | 训练数据只取溯源 pass；做数据量曲线 | F1 < 教师的 70% | 作为"蒸馏边界"如实讨论，论文一节仍成立 |
| 11 | **推荐功能被质疑"越界"** | ADR-12 边界声明；每条推荐附证据和区间 | — | 只保留案例研究 + 留出验证 |
| 12 | **导师不认可方向** | 本周一页纸方案当面确认 | 导师提出方向性异议 | 先对齐再执行，按导师意见调整三个工作量的侧重 |
| 13 | **AIGC 检测 / 查重** | 问清学校要求；**正文自己写**，AI 只用于代码、资料、修改意见；不复用师兄文字与图 | 预检测超阈值 | 预留 W8 修改时间 |
| 14 | **数据与结果丢失** | 代码当天提交；`outputs/`、`data/gold/` 每周备份到**私有**仓库或硬盘（公开仓库不推未发表数据） | — | — |
| 15 | 秋招面试占用时间 | 面试集中在固定时段；每周 ≥ 4 个整天开发和写作 | 连续一周 < 3 个整天 | 推后非关键项 |
| 16 | 版权 | 仅发布抽取事实、DOI 与代码，不发布 PDF 与全文 | — | — |

### 9.2 砍需求顺序（触发预警时直接执行）

1. bge-m3 稀疏向量
2. R7 的 8B 对比（只保留 4B）
3. benchmark test 集 150 → 120 题
4. R4b 留出验证（只保留案例）
5. 文献规模接受 1000 篇
6. R2b 图表理解推到送审后

**不可砍**：金标准评测、溯源校验、三元组抽检、评判模型独立、BM25 中文分词修复、R3b 性能预测。

### 9.3 每周红黄绿检查（每周日 15 分钟）

| 检查项 | 🟢 | 🟡 | 🔴 |
|---|---|---|---|
| 本周里程碑 | 按时 | 延误 1～2 天 | 延误 > 2 天，或连续两周黄 |
| 抽取 F1 | ≥ 0.75 | 0.6～0.75 | < 0.6 |
| MinerU 累计 | 按计划 | 落后 ≤ 20% | 落后 > 20% |
| API 费用 | 预算内 | > 80% | 超预算 |
| 论文页数（W3 起） | 按计划 | 落后 5 页 | 落后 > 10 页 |

---

## 10. 总验收清单（2026-12-15按当前证据更新）

> 勾选仅代表这一条按所写范围有证据，不代表整阶段科学质量通过。完整47项要求及77处文件引用的状态见`2026-12-14-plan-status-audit.md`。旧夜间实时区块仅记录当时运行，不代替当前质量门。

- [ ] R2b：100张图的人工类型准确率及10题CLIP/VLM检索对比；当前99描述、独立索引接线和100图来源复核包已备，100人工标签全空。
- [ ] R3b：正则vsLLM在共同holdout的质量对照，及SHAP机理审查；四组预测/16张解释图已存在，但不是这一复合目标全部通过。
- [ ] R4b：真实留出Hit@3/5与3案例；当前改性/对照来源未认证，推荐仍关闭。
- [ ] R7：LoRA/教师/零样本对比、数据量曲线、vLLM测量、模型卡；训练后置。
- [ ] R0：原572/79已审覆盖；AI-R0-007完成19排除/替换裁决与617测量/112材料工作版整合（64新候选/1归并）。继续100既有与14候选未定、2材料系列/12开放或部分问题、全篇召回、保留提案批准及冻结；默认旧数据/历史复标/test保留，工作版不当正式金标。
- [x] R2：旧口径A–D消融与错误分类产物已保留；**不是当前金标最终分数**，未重跑旧test。
- [x] R1：注册/去重/筛选流程计数与2253篇主论文解析状态已核查；历史51条及当前语料52条来源复核材料已分别准备，人工筛选结论与P2182完整源仍待处理。
- [x] R2：≥10000条带条件记录及估算账本产物已核查；当前32188条，费用为manifest估算，非发票或准确率。
- [x] R3：独立本地Neo4j真实约束、从冻结JSONL导入、重复导入及重启持久性验收；来源/正则两库整图一致、全部测量投影和统计通过，见2026-12-15实库合同。组成覆盖和三元组人工精度仍待验。
- [ ] R3：200条三元组精度与置信区间；原抽样来源包已备齐（191篇、593页），correct及分项人工判断全空。
- [x] R3：构建侧BGE-M3近邻候选、前100项审核门和受审新图转换工程已验证；实际人审/合并0，组成覆盖率不变。
- [x] R3：9张图谱分析图已产生并核对文件；其材料学解释和潜在混杂仍需审阅。
- [x] R4：现有Cypher护栏与模板离线回归通过，数值/单位边界已修；真实可执行率和结果正确率未测。
- [ ] R5：benchmark冻结、S0–S4/消融/显著性及≥30错误案例；原131候选和独立60数值候选均未审核。
- [x] R5：新结果逐题绑定、完整性/同合同配对、离线比较与运行记录工程已验证；未运行正式实验或校准人审。
- [x] R5：S0原计划/共同模型控制组与S1受控执行工程通过；默认零生成、来源绑定审核门、逐题记录及最终漂移检查已验证，不代表模型/输出协议已冻结或QA效果达标。
- [x] R5：S0–S4逐次模型调用、流式/回退/重试用量与持久化工程通过；未知用量不记0，实际费用/隐藏HTTP重试仍需真实运行后对账。
- [x] R5：正则结构化数据替换消融的独立图/共同配方/完整原文重放工程通过；8551候选全部未核验，不代表正式消融、人审准确率或R3b训练对照完成。
- [x] R4/R5：当前注册表的独立检索文本快照与S1纯BM25接线通过；原文字段覆盖已核对，不代表完整多模态索引或QA效果已验。
- [x] R6：91项统一预览快照含源SHA已核查；final=false，最终论文资产仍待质量门。
- [ ] R6：全新环境/远端CI；当前本机复现和测试通过，干净安装及远端执行未通过验收。
- [x] R6：DATA_CARD、PROMPT_CARD与README当前复现范围已同步；不冒称生产/科学验收。
- [ ] R6：发布tag `v1.0-thesis`；质量验收后再创建。

<!-- research-night-status:start -->
## 夜间任务实时状态

更新时间：2026-12-13T18:34:19+08:00（北京时间）。
任务状态：`completed_offline_jobs`。
运行记录：`outputs/overnight/20261213-182815-249867-r6-ledger-isolated/status.json`。

| 阶段 | 状态 | 结果日志 |
|---|---|---|
| graph | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/01_graph.log` |
| triple_sample | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/02_triple_sample.log` |
| graph_analysis | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/03_graph_analysis.log` |
| lora_data | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/04_lora_data.log` |
| lora_source_audit | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/05_lora_source_audit.log` |
| ml_specific_capacity_grounded | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/06_ml_specific_capacity_grounded.log` |
| ml_specific_capacity_include_ungrounded | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/07_ml_specific_capacity_include_ungrounded.log` |
| ml_capacity_retention_grounded | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/08_ml_capacity_retention_grounded.log` |
| ml_capacity_retention_include_ungrounded | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/09_ml_capacity_retention_include_ungrounded.log` |
| thesis_assets | completed | `outputs/overnight/20261213-182815-249867-r6-ledger-isolated/10_thesis_assets.log` |

当前后处理版本`r2_integrity_v1`：1934/1934篇完整成功，剩余0篇；隔离失败0篇。

人工待办保持开放：金标准51条条件差异、筛选抽检、200条三元组、benchmark题目审核与C类rubric。
三元组抽检仅生成待人工标注表，不自动判定或评分。
未调用QA test或视觉模型，未使用GPU训练LoRA；仅准备CPU蒸馏数据。旧test抽取结果未覆写，prompt未调整。

论文资产收尾：
- 状态：`completed`；原任务状态：`completed_offline_jobs`。
- 产物目录：`outputs/overnight/20261213-182815-249867-r6-ledger-isolated/assets`；manifest：`outputs/overnight/20261213-182815-249867-r6-ledger-isolated/assets/manifest.json`。
- 导出实际退出码：`returncode=0`；资产为现有研究结果快照，不代表人工验收或论文结果最终冻结。
<!-- research-night-status:end -->


2026-12-12 19:27补记：完整性修复后dev仅缓存复算，0次API、21批命中；strict F1约0.823、去重投影约0.812（新输出独立存于outputs/runs/20261212-192332_integrity_dev_check/），未重跑或覆写test。预览79项结果快照在outputs/thesis/assets/20261212-preview-reviewed/；正式夜间任务与资产finalizer均已运行。


2026-12-13续跑：用户授权继续按计划，原夜间任务保持运行；P0543相同模型/提示词做2000字分批有界修复。条件覆盖模块取消1C=170mA/g假设，C与mA/g分别分箱，7项回归/Ruff通过；新预览报告outputs/audit/20261213-condition-coverage。详细续跑审计见docs/thesis_planning/2026-12-13-night-continuation.md。


2026-12-13 03:00续跑核查：R2 1672/1934篇，剩262篇，无隔离失败；费用累计估算120.4109元。P0543已用小批成功补齐。R4一次答案重写及R5集合/排序评分已补；条件覆盖按C与mA/g分开。803项相关回归（15.21秒）、make lint/代码空白检查通过。自动验收程序等待原流水线终态并追加报告，完整细节见docs/thesis_planning/2026-12-13-night-continuation.md；验证记录outputs/audit/20261213-night-continuation/verification.json。


2026-12-13T04:12:45+08:00夜间自动验收：

当前版本已选1934/1934篇；grounded记录34942条，带任一条件32188条。
图谱50745节点/112203关系；组成覆盖率48.17%。

本报告核查文件、来源链、训练分组与已记录指标，不替代金标裁决、三元组人工正确率、benchmark人工审核或正式系统实验。完整指标、未通过项与SHA见audit.json。

详细报告：outputs/overnight/20261212-185906/audit_final/audit.json。


## 2026-12-13 R6→R7来源回放大任务收口

R6→R7精确来源回放入口及总审计补强完成：显式快照恢复逐篇预算/教师配置，选源集合与原manifest逐项相同，候选来源审计先于CPU模型，每个模型前后检查选源和来源SHA；缺失/篡改/授权夸大均不能报完成。总审计现场重放来源，旧报告必须匹配当前范围；资产白名单已修复路径穿越和符号链接。真实重建2268 train/102 val，5份候选/来源文件逐字节一致，P0543预算2000保留；96432来源检查和16个最终门全部通过。225项专项/全仓1908 passed、5 skipped，Make lint通过，174保护文件/cache/数字账本未变。独立复核165项及7项变更攻击通过。未重跑整条graph/四组模型/资产流水线，干净环境/远端CI仍待验；候选未认证、训练未授权，0 API/GPU。证据outputs/audit/20261213-r6-r7-replay-gate/REPORT.md，合同2026-12-13-r6-r7-replay-gate.md。


## 2026-12-13 R4可选向量实体回退大任务收口

R4查询侧向量实体回退接线及离线验收完成：新增默认关闭开关和显式本地绝对模型目录，惰性CPU工厂限定local_files_only/trust_remote_code=false；描述式查询才回退，别名/化学式/材料/家族/文献约束优先，未知/畸形公式及混合未知出处不能替换。向量只选唯一已有Material ID，原测量、条件、引文及paper/evidence ID不变；无效向量/并列/同名歧义安全拒绝。图/别名和模型文件元数据变化均使有界缓存失效。194项相关回归通过、2跳过，全仓2007 passed、5 skipped，Make lint及专项Ruff通过；独立47项反例与模型文件更新缓存试验通过，最终复核137项通过。180保护文件含两版图谱/教师cache/数字账本SHA未变。全程假向量/假加载器，0真实编码/模型下载/API/GPU；功能未开启，真实检索质量、正式QA和R3实体合并仍未验。证据outputs/audit/20261213-r4-vector-fallback/REPORT.md，合同2026-12-13-r4-vector-fallback-contract.md。


## 2026-12-13 R6本轮完整复现审计与授权更新

18:09启动的隔离复现`outputs/overnight/20261213-180952-727682-r6-reviewed-offline/`已真实运行完成，Make、finalizer、现场来源总审计退出均为0；1934篇选源、2268/102候选、96432来源检查及四组CPU模型、两份91项资产导出均有证据。但独立6781项审计发现1项合同失败：`analyze_kg.py`隐式向论文数字账本追加659行。因此本轮不能宣称保护约束全部通过或正式收口。原2076行字节未被更改；本次额外内容已完整隔离保存，并以启动前SHA确认的原始字节前缀恢复账本。旧失败报告及原资产完整保留，不改写为成功。恢复证据`outputs/audit/20261213-r6-ledger-isolation-v3/ledger_recovery.json`；原独立结果`outputs/audit/20261213-r6-current-reproduce-v2/independent_result.json`。下一步修复默认写账本行为，再在新目录验收。

用户随后原则授权其他实验，并明确本轮“只用已有本地资源，新增费用前确认”。外部模型实验/GPU训练可继续准备与核查，任何新增付费、云GPU租用仍需先确认；不把模型预审或候选标成真人已签字。历史运行的0 API/0 GPU与未训练标志仍按当时实际范围保留。本次授权记录见`outputs/audit/20261213-r6-ledger-isolation-v3/authorization_update.json`。


## 2026-12-13 千问调用与微调顺序补充

用户进一步明确允许调用千问平台模型，并要求微调等其他任务完成后再做。后续可按项目现有预算限制安排必要的千问实验，超出既有预算/新增未确认费用前须先确认；不因原则授权启动GPU微调或租用云GPU。微调数据/环境预检可以准备，实际训练排在其余任务之后；人工签字不可由模型预审冒充。此次指令覆盖前一条仅本地资源中对千问实验的限制，历史各运行的0 API/未训练事实保留。授权证据：`outputs/audit/20261213-r6-ledger-isolation-v3/authorization_qwen_training_deferred.json`。


## 2026-12-13 R6整条本机离线复现大任务收口（v3）

已完成当前补强代码的真实整条本机复现。新运行 outputs/overnight/20261213-182815-249867-r6-ledger-isolated/ 使用独立图版本；graph→待人工表→分析→R7候选/来源审计→四组CPU模型→资产均完成，Make、finalizer、总审计和独立脚本退出均0。1934篇选源、2268/102候选；现场来源96432项0错，独立脚本6781项0错，最终独立终态复核25项0错。两份各91项资产均final=false，复制SHA及排除清单通过。180保护文件、论文数字账本和教师cache启动前/结束后SHA全部一致。

本轮v2因分析脚本误向数字账本追加659行而未通过合同。已完整保全误写文件与追加内容，并按原SHA恢复2076条原记录；旧失败、旧资产不改写或追认通过。修复后的分析默认不写账本，只有显式--update-ledger才追加。四种真实CLI临时项目组合及runner开关门通过；补丁后全仓2011 passed/5 skipped（R2b新增代码之前）、Make lint通过。

本大任务仅关闭当前本机、冻结选源/缓存的完整复现。干净环境/远端CI、Neo4j、人工正确率、组成85%及正式QA等科学验收仍未完成，不等同整体R6/全计划完成。0 API/0 GPU，候选未认证、未训练。旧13:02与v2四组validation.scores仅7处随机森林浮点差异，最大5.56e-16，无非数值差异；行数/论文数/区间摘要一致，不据此宣称模型提升。

报告与验证：outputs/audit/20261213-r6-ledger-isolation-v3/REPORT.md、validation.json、review.json、sha256.json；合同docs/thesis_planning/2026-12-13-r6-current-reproduce-contract.md。后续推进R2b评测与真实实验准备，用户已允许千问平台调用，微调明确放在其他任务完成之后。

## 2026-12-13 R2b千问候选描述与失败费用收口

冻结100图样本已得到99条千问候选描述，F017连续5次请求失败。独立审计27项结构检查0错：100张SHA、99条论文/图号/图注/预测/缓存和导出相互吻合；人工标签仍全空，未计算分类准确率、Recall@5或CLIP对比。正确目录为`outputs/figures/20261213-r2b-qwen-figure-v1-sample100-completion/`。不完整`sample100-final`的两份99行文件保全于`outputs/audit/20261213-r2b-qwen-pilot-v1/failed-partial-sample100-final/`，未发布为final。

缓存内成功响应usage估算¥0.1431591，不是供应商账单。首批、续跑和两次补图共有20次已记录或保守推定、但usage未知的失败尝试。按每次20k输入+512输出假设，准备金¥0.347648，总估算¥0.4908071，接近¥0.50软上限。该假设未被服务端强制，原补图尝试数也未持久化，不能声称硬上限。独立审计发现v2预检漏算首轮和续跑的10次失败；F017补试仍失败5次后已停止付费重试。详见`outputs/audit/20261213-r2b-qwen-pilot-v1/REPORT.md`、`COST_RECONCILIATION.json`及`independent_audit/REPORT.md`。人工标签、完整qrels、CLIP对比和实际账单核对仍待做。


## 2026-12-13 R4定量查询证据与条件保真收口

已修复查询模板误把整段聚合引文当成单条测量证据、温度和结构化来源丢失、同篇不同证据被合并的问题。五个测量模板及两个Text2Cypher示例共享逐测量投影；显式关系引文优先，缺失时只允许唯一节点引文回退；文档保留六项条件与来源ID、DOI、grounding信息，公共引用合同保留不同chunk/evidence且不制造无来源引用。旧模型/源图/金标/数字账本未改。

v2.0/v2.1分别34884/34942条来源路径的原始JSON→Python文档/引用核查零差异，其中31091/32377条测量支持关系的段落含多条引文，不能用聚合列表归因。专项124 passed/2 skipped；全仓2150 passed/6 skipped（71.61秒），项目Make lint及新测试Ruff通过，180保护文件/教师cache SHA一致。此为离线工程完成；真实Neo4j测试未执行、没有Cypher运行/真实模型QA/科学准确率认证。0 API/0 GPU；千问重试暂停、微调后置。报告`outputs/audit/20261213-r4-query-provenance-v1/REPORT.md`，合同`2026-12-13-r4-query-provenance-contract.md`。


## 2026-12-13 R2b图片内容绑定大任务完成

本地FigureRecord检索现在每次对拟返回图片读取实际字节并核对SHA，图片缺失/不匹配/读取时替换等不返回，继续用有效候选补足top-k；同图号/模型/提示版本的冲突记录排除，完整重复去重，sidecar缓存加入inode/ctime。纯字段转换标为not_checked，通过搜索实际核验才标sha256_verified；图中观察仍未人工验证、禁止数值使用/训练。

真实99条描述全部通过消费者自身校验，三条历史冒烟查询的排名/ID未变，1处分数尾差约4.44e-16；独立副本同大小同mtime单字节变化拒绝、恢复可用、冲突图注排除。相关48 passed；全仓2168 passed/6 skipped（88.08秒），Make lint和专项Ruff通过，281项保护输入/教师cache不变。0 API/0 GPU；F017仍缺、未做图类型准确率/qrels/CLIP对比，生产开关未开启。报告`outputs/audit/20261213-r2b-image-integrity-v1/REPORT.md`，合同`2026-12-13-r2b-image-integrity-contract.md`。


## 2026-12-13 R2路由输入与缓存用量统计完成，发现正文误截断

新增只读CLI `scripts/audit_routing_footprint.py`，对冻结1934篇原文/manifest/prompt SHA、每篇批次和全部7555个有序cache key重建。标准化正文74204423字符，路由35266170字符；保留47.5257%。重复系统提示55672795字符，背景/包装9990305、标签480141，实际system+user合计101409411字符。缓存输入28870911/输出11854317 token只表示唯一保留响应，不含未缓存失败或所有历史重试，不能倒推总费用。未运行全正文API对照，真实token/费用节省均留null。

核查发现7篇零批次，其中P0234/P1537/P1549/P1815/P1824/P1920的正文前有致谢标题，旧strip_back_matter从此提前截断；后面仍有摘要/引言/结果。字符减少因此含已知误截断，不能称效率收益。P2182无同类标题待单独核查。下一轮优先做版本化候选修复与离线覆盖差异，不覆写冻结抽取或自动消费API。

17专项/全仓2185 passed、6 skipped（91.18秒），Make lint通过；独立按CSV/JSONL/SQLite重算22项0错，2167保护文件/cache未变，0网络/API/GPU。权威目录`outputs/audit/20261213-r2-routing-footprint-v1/result_v2/`；报告同目录上级`REPORT.md`，合同`2026-12-13-r2-routing-footprint.md`。


## 2026-12-13 R2章节路由候选修复与全语料核查完成

新增section_routing.py的显式section_aware_v2候选：按标题段落排除声明/致谢，保留后续正文；识别编号参考文献，同时保留排在声明/参考文献后的明确图注和HTML表格，包括与面板标签/图像引用粘连的图注。旧router只提取共享函数，默认行为及7555个冻结cache key全部一致。

最终候选7622批/35439块，旧7555批/34812块；新增628块，只移除P0732一条参考文献条目，旧图注/表格未丢失。恢复P0234/P1537/P1549/P1815/P1824/P1920六篇输入；7450批已有缓存，172批涉及115篇未提交。P2182仍零批次，已定位为HTML上标单位未规范化，需下一项处理。没有补抽或新的Measurement，不代表R2数据已补齐。

初版因误删33个图注/表格、次版因面板标签遗漏4个图注均否决，失败输出和源码保留，SUPERSESSION指向最终候选。20新增/92相关回归、全仓2205 passed/6 skipped（102.80秒）、Make lint通过；9403项独立计数/缓存身份检查通过。2167保护项只有router.py共享函数提取为预期变更，其余2166和原180项/cache不变。0网络/API/GPU。报告outputs/audit/20261213-r2-section-routing-v2/REPORT.md；合同2026-12-13-r2-section-routing-candidate.md。


## 2026-12-13 R2完整HTML单位候选与显式版本离线入口完成

新增unit_markup.py只对完整已知单位/指数改写，保留数值系数与变换区间；不猜缺失指数，不改离子电荷/引用/化学式下标/未知前缀。routing_policy.py显式选择legacy_v1、section_aware_v2、section_units_v3，preview_routing_policy.py仅写离线预览，必须选版本，无模型执行开关。公共规范化和默认抽取未改。

v3在1934篇产生7645候选批，6417已有缓存、1228无缓存，592篇请求key变化；515篇1488处完整单位改写。P2182原摘要107/65 mAh/g可进入候选，7篇旧零输入都有批次。原7篇优先25批，其余1203批均未提交；与v2的172批属于不同版本，不可相加。未产生新Measurement或补齐旧数据库。

30新增/67相关测试通过，全仓2235 passed/6 skipped（110.86秒），Make lint通过；9579次根据保存的区间重建来源/请求通过，2169保护文件/教师cache未变，0网络/模型模块/API/GPU。报告outputs/audit/20261213-r2-unit-routing-v3/REPORT.md；合同2026-12-13-r2-unit-routing-v3.md。下一步先核查优先源PDF完整性，再安排有界补抽；新费用前确认、微调后置。


## 2026-12-13 R1优先源PDF与解析完整性核查完成

对7篇原零路由来源检查188页，PDF均严格可读、注册表SHA/页数匹配，MinerU页索引覆盖对应本地PDF全部页。P2182只有ResearchGate封面和论文第一页，页眉标1–11且正文末尾半句；已渲染逐页确认，属于不完整文章副本，而不是解析丢页。项目文件名及注册表同DOI/题名搜索未找到另一份完整版本，未联网下载。

其余6篇37/35/31/30/28/25页未见同类页级缺口；这不等于全文逐字或科学审核通过。原25优先候选请求据源版本分为24个待费用/质量确认、1个P2182源阻断；另1203候选请求未获本轮源完整性核查。source_gate.json绑定具体PDF SHA，完整源更换后须重解析/重新生成key，不能直接继续旧摘要批次。

2183保护文件/cache SHA不变，0网络/下载/API/GPU；无生产代码变更，未为纯文档审计重复跑全仓测试。DATA_CARD已补充源完整性限制。报告outputs/audit/20261213-r1-priority-pdf-coverage/REPORT.md；合同2026-12-13-r1-priority-source-coverage.md。


## 2026-12-13 R1全R2来源PDF页级覆盖核查完成

对冻结1934篇共23746页逐篇计算PDF SHA，PDFium页数/尺寸与注册表核对，再用pypdf独立计数及重读全部PDF、Markdown和内容清单SHA。1933篇主content_list覆盖全部页；唯一P1807的page_idx=29无条目，另份v2清单也为空，渲染确认只含Just Accepted水印，无正文或图表。647份v2清单共8134页，页数组长度均匹配。P2182虽本地2页索引完整，仍是不完整文章副本。

pypdf严格模式P2255/P2260遇重复MediaBox键失败，宽容模式页数与PDFium一致；保留190条解析警告/160篇，不宣称全部严格符合PDF语法。263篇Markdown含954个replacement字符，未改动、未推断其科学影响。独立8384项检查通过，2183原保护文件不变；0网络/下载/API/GPU。没有生产代码改动或全仓重跑。

所有1228个v3无缓存请求已有源PDF SHA/页级附注，均未提交：P2182源阻断1、旧gold test保持不重跑16、dev待协议/预算4、其余待费用/质量1207。页级匹配不能认证全文/数值正确。报告outputs/audit/20261213-r1-corpus-page-coverage/REPORT.md；说明2026-12-13-r1-corpus-page-coverage.md；DATA_CARD已同步。


## 2026-12-13 R2替换字符影响与R7输入暴露核查完成

1934份Markdown严格UTF-8可读，263篇954个U+FFFD已存在源文本。旧路由113篇170块306个，新v3候选117篇174块318个。现37637条测量中98条关联含乱码块（pass92/fail4/partial2），但全部预测字符串字段/引文本身无U+FFFD；不能据此判正确或错误。977条fail无chunk_id未纳入块关联，12个v3块未精确定位content-list锚点，均披露。

三处最近的pass源PDF局部检查确认δ/π/破折号附近测量数值可见，明确助手观察非人工审核。6条非pass单独列来源队列；4条fail引文与块相似度1.0，数字检测器漏掉of75%、of216及紧连科学计数范围，提示下一项候选修复，不改旧grounding。R7候选51train/2val输入带112个替换字符，target均0；逐行SHA核对后列53例复核，未删例/清洗/训练。

2190保护文件/cache不变，0网络/API/GPU，无生产代码改变或重复全仓测试；独立source/row/消息计数一致。报告outputs/audit/20261213-r2-replacement-character-impact/REPORT.md；说明2026-12-13-r2-replacement-character-impact.md。


## 2026-12-13 R2数字漏检来源审计完成，泛化修复未接受

完成P0795/P0896/P1090四条已知数值漏检的来源绑定核查：锁定预测行/引文/PDF/content-list SHA，重建legacy chunk、唯一页锚点并重渲染3个源页。75%与216 mAh/g在源页可见，P0896的5.77e-12/4.43e-10是范围两端。P0795源页“over 100 cycles”与抽取引文“after 100 cycles”不同，说明数值存在不等于引文/条件正确。助手观察未代签人工审核。

首轮宽泛解析原型的全37637行差异为176条，其中165条会达到旧程序pass门；但发现相邻数字并入指数、样品标签误拆及单位大小写放宽等反例，已否决并封存，候选代码从执行路径撤回。先前进度消息167条到pass为误计（含2条partial）；实际原型165条，全部不能当作已修复或正确率。历史extract_numbers/ground_value、预测状态、训练候选均未改。

2190保护文件SHA前后一致，0网络/API/GPU。本大任务关闭的是已知漏检的来源审计，通用规则/历史重判仍未完成；后续候选须按标量/范围、精确字符区间、明确单位及独立语义验收制定。报告outputs/audit/20261213-r2-numeric-grounding-candidate-v2/REPORT.md，合同2026-12-13-r2-numeric-grounding-review.md；v1/SUPERSESSION.json标记原型否决。

本项最终验证：74项原有数字规范化/grounding回归、Make lint及审计脚本Ruff/py_compile通过；最终执行路径无生产代码变更，未重复全仓测试。验证记录`outputs/audit/20261213-r2-numeric-grounding-candidate-v2/validation.json`。


## 2026-12-13 R2显式单位数值证据离线候选完成

新增numeric_evidence.py及audit_numeric_evidence.py：数值/单位/原文字符区间用Decimal保存，SI大小写与标量/双值端点角色分离；重复单位范围不会拆成scalar，明确Ah/g→mAh/g才允许×1000。补齐标签/化学式误拆、相邻数字拼指数、单位指数缺失/混用、上下界与不确定度等边界。默认extract_numbers/ground_value、旧预测/金标/训练候选未改，候选只由离线入口调用。

1934篇/37637行核查完成，36660行可定位chunk、977行无chunk（2行同时单位/目标无效，不能只按975个分类行计分母）。23164行有同值同单位的引文/源块字面scalar；此数不是正确率。待复核897行：155行新增精确单位数字匹配（133两侧scalar、20端点、1无source、1仅引文），以及742个旧pass中的双值端点匹配，740个在引文未另有同值scalar。所有旧状态不动；range也可能是条件变化叙述，未判科学错误。

全仓2315 passed/6 skipped（113.32秒），80项新增合同测试；Make lint/专项Ruff/py_compile通过。386项独立合成断言通过；另一脚本不调候选解析器，复核49197个字面匹配/868340项断言，队列和行SHA一致。2190原保护文件与cache SHA不变，0网络/API/GPU，无人工代签。权威结果outputs/audit/20261213-r2-unit-bearing-evidence-v3/result_v4_final/；报告同目录上级REPORT.md；合同docs/thesis_planning/2026-12-13-r2-numeric-evidence-contract.md。中间输出保留并SUPERSESSION指向最终，不使用上一轮被否决原型数字。

下一步把复核队列与R7/图谱来源只读关联，查端点下游暴露；不自动删除、重判、训练。独立语义/人工验收、默认切换与历史重算仍未完成；新增费用前确认、微调后置。


## 2026-12-13 R2→R7/图谱/建模表数值表达暴露审计完成

按来源身份核查897条复核记录与R7全部2370例/10851测量目标。253条目标引用含匹配双值端点：train239条/100例/96篇，val14条/7例/7篇；245条完整规范化引文唯一定位，8条未精确定位，均非科学错误标签。181条目标严格连到当前选定预测，其余72条train目标无完全相同当前行，未按同值猜测身份。候选数据/sidecar/快照5份与最近R6回放逐字节一致，未改数据或训练。

旧v2.0与当前本机复现图各736条复核记录对应731个Measurement；R4b候选图737条对应737节点。5条已有implausible未入图；P0594额外说明旧v2将NMO与NMO/1CeO2同值测量合并，仅保留其中一条关系引文，R4b样品图保留两条。没有改旧图、没有Neo4j运行验收。

四份既有建模表46960行源行核对通过：grounded容量表297行、保持率表95行关联端点复核；include_ungrounded两表同样297/95行，另59/33行关联新增精确匹配。不同表重用来源，不可累加成科学错误数。双值表达也可能是不同条件下的有效观测，不能据此自动删样本。

独立复核336232项通过，四表独立来源重算一致；2255保护文件/上一项审计/cache SHA不变，四张表另核SHA，0网络/API/GPU。审计脚本Ruff/py_compile通过；无生产代码变更，不重复全仓，上一项仍2315 passed/6 skipped。报告outputs/audit/20261213-r2-downstream-numeric-exposure/REPORT.md，说明docs/thesis_planning/2026-12-13-r2-downstream-numeric-exposure.md。107例样本复核清单已另存，下一步准备其原文上下文，8条无精确锚点/72条无当前行继续保留；人工语义审核、费用门及微调后置不变。


## 2026-12-13 R7 107例来源上下文复核包准备完成

已为107个候选样本/253条双值表达目标准备完整输入/目标、条件/引文、来源块、content-list邻接内容、PDF链接和页图。最终入口outputs/audit/20261213-r7-source-context-review-pack/pack_v2/index.html，另有Markdown索引及253行review.csv；human_*字段全部空。245条规范化精确引文定位、8条非精确建议及72条无当前完整身份对应均原样保留，没有改训练数据/重判状态。

抽查纠正页定位呈现：content-list可能只记跨页段落起点，P1097实际数字在下一页8，P1689在下一页3。最终加入邻页与显式数字检索候选，共366个去重PDF页；数字候选不认证科学语义或指数。P1097目标cycle=1/100分别存储，双值未必错误；所有局部观察仅助手记录。初版pack保留，SUPERSESSION指向pack_v2。

独立11209项检查通过，重渲染366页、检查2124本地链接，2486保护文件SHA未变；审计脚本Ruff/py_compile通过。浏览器UI工具本聊天不可用，未声称视觉验收；已静态检查链接和源PDF页，临时localhost服务停止。0外部API/模型/GPU；无生产代码改动，不重复全仓，最近仍2315 passed/6 skipped。说明docs/thesis_planning/2026-12-13-r7-source-context-review-pack.md；报告同审计目录REPORT.md。

下一步可用复核包进行人工来源/条件语义审核，或继续计划中其他离线任务；107例未审核、未批准训练。新增费用前确认，微调后置。


## 2026-12-13 R3来源记录级测量图谱候选完成

新增SourceMeasurementGraphBuilder与独立离线CLI，以预测文件SHA＋1基源行号＋原JSON SHA作为测量身份；每条来源独立保留样品、六条件、完整原记录JSON和关系quote。同一位置同内容幂等，矛盾源内容拒绝。启用样品范围时缓存包含样品大小写/公式，legacy默认不变；新图不写共享DOPED_WITH，未启用推荐或生产图切换。

冻结1934篇/37637预测/7780材料真实构建，原pass且非implausible的34942行全部各有节点，2695排除行未入图。候选graph/共51110节点/106666关系，Material5275/Evidence7919/Publication1934。P0594的NMO与NMO/1CeO2、相同1e-11值和条件现在保留两个节点和各自引文。新增图规模不等于新测量或科学正确率。

249图谱相关回归通过，最终全仓2343 passed/6 skipped（111.79秒），28项新增测试；Make lint/专项Ruff/py_compile通过。独立不导入新builder复算源行/ID及完整路径，1093982项检查通过。3633保护文件、旧图谱/cache/复核材料未变，0网络/API/GPU。报告outputs/audit/20261213-r3-source-measurement-graph/REPORT.md，合同docs/thesis_planning/2026-12-13-r3-source-measurement-contract.md。原科学状态、训练候选和论文数字未改。

新图未导入Neo4j、未切默认；材料与条件语义仍未认证。下一项核查查询端对新样品标签、schema/来源元数据的保真，继续离线测试；新增费用前确认，微调后置。


## 2026-12-13 R4来源记录图谱查询保真完成

本地v2查询按原始样品标签返回，完整来源公式与共享节点归一化成分分开保留，schema/version不再固定为旧版；sample key、来源文件/行号/记录SHA、claim_support传入文档、引用及最终回答。精确样品约束优先于全局缩写，保留大小写/标点并阻止短名匹配修饰样品；公式、家族、论文与属性约束继续生效。精确样品不追加无样品身份的图像，也不使用向量扩大范围；legacy默认和生产开关未变。

真实34942条已入图来源全部逐条投影通过，7919证据位置、5486原始样品标签；独立按冻结原JSON复算身份并检查字段/引文/引用，共1257930项通过。P0594 NMO返回8672/8673/8682，NMO/1CeO2返回8670/8671/8681；两条同为1e-11的数据保留各自样品和专属引文。引用依旧按证据位置去重，不能把参考文献项数量当测量数。

新增25项测试通过；最终全仓2368 passed, 6 skipped in 95.94s (0:01:35)，Make lint/变更Ruff/前端类型检查通过。3660保护文件、旧图谱/cache/复核材料SHA一致，0外部模型/API/GPU，无新增外部费用。图仍为显式候选，未Neo4j导入，未自动确认材料/条件语义或改动范围端点状态。报告outputs/audit/20261213-r4-source-query-fidelity/REPORT.md，合同docs/thesis_planning/2026-12-13-r4-source-query-fidelity.md。

下一步继续核查回答/核验对未认证主张与来源元数据的处理；新增费用前确认，微调后置。


## 2026-12-13 R4核验完整引文与未审核状态传递完成

Judge/反思输入原先只呈现正文前600字符，结构化字段缺完整引文、样品/测量身份与claim_support。现保留短片段并完整传递原文引文、原始公式/归一化成分、sample/measurement/publication ID、来源行/SHA和未审核状态；仅来源行图追加提示，要求依原文区分样品、条件及范围角色，grounding pass不作为独立科学认证。旧文本提示、六条上限及评分阈值未改。

34942条真实来源文档逐条核查，873550项通过。P1689源行27585的829字符引文是唯一未完整进入旧600字符正文截取的记录，新输入保留全文；不据此判抽取错误。新增6项、相关63项测试通过，全仓2374 passed, 6 skipped in 93.65s (0:01:33)，Make lint/变更Ruff通过。3689保护文件、历史查询审计/旧图/数据与cache SHA一致，0模型/API/GPU。

结果仅证明输入传递与工程合同，未认证真实Judge准确率、未人工签字、未训练或改历史标签。报告outputs/audit/20261213-r4-verifier-source-fidelity/REPORT.md，合同docs/thesis_planning/2026-12-13-r4-verifier-source-fidelity.md。下一步盘点R0条件差异与R5候选答案的离线来源复核准备；费用前确认、微调后置。


## 2026-12-13 R0条件差异来源复核包完成

旧70个条件字段已绑定当前gold/现存复标51对原始记录，保留两侧完整行、CSV记录/物理行号及文件/记录SHA。发现其中10对原始样品标签不同（全电池标记或文本写法），在复核页显式呈现，不用宽松材料匹配抹掉。41对精确材料身份绑定，10对按同论文/属性/数值/单位/精确引文和争议字段唯一绑定；不裁决科学身份。

入口outputs/audit/20261213-r0-condition-review-pack/pack/index.html；70行review.csv全部人工栏为空。附5篇83张原PDF物理页，逐条候选位置与前后页、整篇页图和原始notes。102侧引文定位中23为NFKC/空白出现、66为科学排版规范化候选、13无完整匹配只给片段建议；位置与页图不等于正确性认证。

R5已有60条numeric_record候选全部唯一对应当前gold行，9条共享待裁决记录：A010/A012/A013/A016/A029/A043/A049/A052/A057，已标关联但不改参考或verified。独立7777项通过，609本地引用有效，83页重新渲染逐像素相同，7项JSDOM搜索检查通过；实际查看5篇代表页，未声称浏览器视觉验收。3788保护文件/旧结果与cache SHA一致，脚本Ruff/py_compile通过。

无生产代码变更，不重复全仓，最近仍2374 passed/6 skipped。0网络/API/模型/GPU，无人工代签、旧test重跑或gold冻结。报告outputs/audit/20261213-r0-condition-review-pack/REPORT.md，说明docs/thesis_planning/2026-12-13-r0-condition-review-pack.md。后续继续R5其余候选的来源准备及总计划离线缺口审计；费用前确认、微调后置。


## 2026-12-13 R5数值候选来源复核包完成

60道numeric_record独立候选（dev8/test52）绑定21篇来源的原始金标行、原题/参考/条件/引文/notes和CSV/文件/记录SHA，准备92张来源及邻页；9题链接R0未裁决项。入口outputs/audit/20261213-r5-source-review-pack/pack_v3/index.html，全部人审字段和源verified保持空白。

原始引文24条NFKC/空白出现、34条科学排版规范化候选、2条未直接完整定位。P0162的A048/A058夹入辅助表**¶36.**，仅提供去标记建议；建议在内容清单相邻54/55项完整匹配，原始两块和PDF第4页均展示。未改原引文或参考，未作科学裁决。pack/pack_v2保留，SUPERSESSION指定pack_v3。

独立8375项通过，750本地引用有效、92页重渲染像素一致；9组JSDOM搜索检查通过，查看4张代表页，未声称浏览器视觉验收。4547保护文件/旧包/旧数据与cache SHA一致，脚本Ruff/py_compile通过。无生产代码变更，不重复全仓，最近仍2374 passed/6 skipped；0网络/模型/API/GPU，旧test未重跑、题库未冻结、未训练。

报告outputs/audit/20261213-r5-source-review-pack/REPORT.md，说明docs/thesis_planning/2026-12-13-r5-source-review-pack.md。下一步逐项审计总计划剩余离线缺口；人工质量门、费用前确认与微调后置保持。


## 2026-12-14 R4模板回退数值与单位边界修复完成

计划逐项审计发现旧回退会将负倍率/圈数读成正数、传入inf或下溢0、将大圈数转float失真，并可能忽略显式未知单位或抹平单位大小写。现保留符号、检查非负条件/有限值/非零下溢、圈数用64位范围精确int；规范单位大小写及未知/复合单位严格检查，无法完整表达则unsupported且不读库。文本规范化新增显式case_sensitive_units参数，仅模板开启，原默认保持。

新增46项/相关86项通过；最终全仓2420 passed, 6 skipped in 107.07s (0:01:47)，Make lint/变更Ruff通过。独立102条参数矩阵通过，1934篇冻结Markdown共110328348字符的默认规范化结果与旧实现逐字一致；4829保护文件/旧结果/cache SHA不变。无模型/API/GPU/真实数据库调用，不代表Text2Cypher准确率或Neo4j验收。

报告outputs/audit/20261213-r4-template-numeric-fidelity/REPORT.md；合同docs/thesis_planning/2026-12-14-r4-template-numeric-fidelity.md。继续总计划逐项完成度审计，人工/费用门与微调后置保持。


## 2026-12-14 总计划逐项证据审计与下一步收口

对照原计划登记47项要求、77处文件引用，明确工程/产物与人工/科学质量门的差别。独立390项证据复核通过，91份资产源与导出SHA一致、9张图谱分析图及16张SHAP存在。当前有2420 passed/6 skipped全仓证据，另119项护栏/模板/启动检查通过、2项跳过。没有据文件数量或测试数量宣称总计划完成。

R0的51对70字段仍待人工；R1筛选抽检51条、R3三元组200条、R2b图类型100条的人工栏全空；R5原131题和独立60题仍未批准，正式dev/test文件缺。R2历史test最佳.7992未达.80；R3组成48.17%/调用66.57%未达85%，R3b区间门部分未达。1934篇任务中1875篇有预测行，任务/行/样本分母分开记。新R3来源图仍为候选，不能混写旧图数据。

当前Docker服务可达（29.5.3），但镜像/容器为空、Neo4j端口不可达；不沿用早期“Docker服务不可用”的表述，也不说真实库验收通过。README更新本地真实编码器只完成CPU冒烟、固定阈值0命中；PROMPT_CARD同步来源核验追加提示尚无模型效果评测。

报告outputs/audit/20261213-plan-completion-audit/REPORT.md；要求/文件/证据分别存requirements.json、named_file_inventory.json、evidence_bindings.json。说明docs/thesis_planning/2026-12-14-plan-status-audit.md。§10清单按具体范围重写，保留未完成质量门。下一步补齐R1筛选样本与R3三元组的原文复核材料，再评估来源隔离的图像接入；新增费用前确认、微调后置，整体目标继续active。


## 2026-12-14 R3人工抽检表的逐测量引文修复完成

旧抽检脚本把同Evidence的多条引文拼到每个Measurement，且漏低电压/温度和证据身份。现优先关系quote、仅唯一节点引文回退；补充六条件、measurement/evidence/material ID及可用来源字段。新增独立--out-dir，已有抽检表或统计拒绝覆盖。按原图、seed42、n200生成的新样本顺序和测量集合不变，173条引文修正为各自关系quote；新表位于outputs/audit/20261214-r3-audit-row-fidelity/sample/，人工栏全空。

独立5004项/新增10项/相关16项通过，最新全仓2430 passed/6 skipped（81.65秒），Make lint通过。4881保护文件、旧图/样本/cache未变，0模型/API/GPU。此为抽检材料工程修复，未测三元组精度，也不能恢复旧图已丢失的科学身份。报告同目录REPORT.md。R1筛选包构建另发现P038/P041旧编号不在当前注册表，正在核对来源，尚未宣称完整完成。


## 2026-12-14 R1筛选历史/当前来源复核材料准备完成

保留旧CSV的51篇样本为历史组；为当前2253篇主论文注册表按seed=20261107重抽52篇分层组（请求50、四类至少3篇，研究43/计算3/综述3/其他3）。历史组49个编号在当前注册表对应不同PDF SHA，另2个编号缺失；对旧目录1045份PDF做题名核对后，51条均唯一找到本地原PDF，48条匹配PDF元数据题名、3条匹配首页题名，18条另有旧MinerU清单的编号+SHA佐证。历史预测保留折叠，未重建历史原始请求。

两组分别生成浏览器复核页、完整PDF/文本、两页预览与空白人工CSV。历史组不能用于当前注册表筛选准确率；当前组分层过采样，整体准确率需要预先定义加权与区间。两组human_label/reviewer/reviewed_at/reason全空，未自动审核或重筛。

独立2645项、206张页面像素一致、904个本地链接及JSDOM 6项通过；4张代表页已查看，未声称完整浏览器视觉验收。Ruff与py_compile通过；0网络/API/GPU，原注册表与51条旧抽样未改。复核包约324 MB。完整报告`outputs/audit/20261214-r1-screening-review-pack/REPORT.md`，入口`outputs/audit/20261214-r1-screening-review-pack/pack/index.html`。R1人工筛选结论、P2182完整文章及质量指标仍未完成。


## 2026-12-14 R3三元组来源复核材料完成

旧v2图200条抽样保持集合与顺序，191篇论文对应593张原文/邻页。每项展示抽检原行、旧图测量/材料/证据与关系quote、六条件、所有原预测匹配候选及行SHA、来源行图独立节点、内容项和相邻文字。199条匹配一个候选；P058的triple-176匹配源行4972/4973两个样品（γ=0.25/0.5），两者保留，不恢复或猜定旧图丢失的样品身份。

39条引文NFKC/空白匹配、137条科学排版规范化候选、24条仅片段建议；定位不等于科学正确。独立9205项、593页像素、2789本地链接、JSDOM搜索/双候选显示通过，1190份交付文件SHA核对一致。R1开始前登记的4883个保护文件SHA全部未变。脚本Ruff/py_compile通过，0网络/模型/API/GPU；无生产修改，无需重跑全仓，最新仍2430 passed/6 skipped。

入口`outputs/audit/20261214-r3-triple-review-pack/pack/index.html`，报告同级`REPORT.md`。correct、分项判断、审核人/时间/说明全空，未测精度或CI，未认证来源行新图质量。下一步继续图像来源隔离接入等可离线任务，费用前确认、微调后置。


## 2026-12-14 R2b独立图像索引及检索/引用工程完成

默认关闭的`FIGURE_INDEX_DIR`接线完成；已有99条FigureRecord以原记录SHA/行号、图片SHA、论文注册表与样本/预测/run SHA绑定。原100图人工审核表仍空，F017缺失；预测类型作为model_predicted_type保存，不冒充人工类型。F061/F062的图注仅换行不同，原始两份字符串和whitespace_only依据分别保留。

独立索引99文档、105个384维dense窗口、51篇Publication/99个Evidence与FROM侧表，0 Measurement。6条长描述超本地bge-small-en-v1.5的512 token上限，以64 token重叠分窗；独立核验原token区间无缺口和每窗实际上限。检索支持dense/BM25/hybrid并接实际figure通道，引用保留样本ID、图号、模型/提示版本/预测类型与未审核标记，自动数值抽取跳过不可数值使用文档。生产配置、原文本索引/图谱均未切换，Neo4j未导入。

新增26项测试；最终全仓2456 passed/6 skipped（88.01s），Make lint、变更Ruff/py_compile及前端9项/类型检查通过。独立3721项来源/窗口/保护核查通过，105窗直接用同一本地CPU模型独立重编码最大差5.13e-08；159保护文件不变。3查询×3模式技术冒烟共30候选，严格化学式一条查询各模式0命中如实保留；研究服务figure路由另返回4条，其他通道在该冒烟隔离为空。0网络/API/GPU，没有相关性/qrels指标或科学认证。

权威目录`outputs/audit/20261214-r2b-figure-index/index_dense_v6_final/`，报告上级`REPORT.md`，合同`2026-12-14-r2b-figure-index-contract.md`。早期5版候选由SUPERSESSION标历史。F017、100图人审/10题qrels与CLIP正式对照、全库生产索引/真实图数据库导入仍未完成。下一步准备100图原文复核材料与其他计划缺口；人工门与GPU训练门未授权，费用新增前确认。


<!-- bound-index-complete:a75cbeeff354842b81bef38e2f012621ed94b328d4f29ed850a1c397c66be4db -->
## 2026-12-15T08:04:30+08:00 统一双路索引任务自动终态

独立索引已写入256944个绑定来源片段；Chroma稠密向量与紧凑稀疏数组、原文目录已按全部编码分片回放。固定4条真实查询完成本地检索/引用功能冒烟。这不是相关性评测、正式S4或QA准确率；人工审核/GPU训练仍未授权，生产默认配置未切换。

索引：`outputs/indices/20261214-registry-bge-m3-v1/index`；功能证据：`outputs/indices/20261214-registry-bge-m3-v1/pipeline/smoke/smoke.json`；索引manifest SHA256：`a75cbeeff354842b81bef38e2f012621ed94b328d4f29ed850a1c397c66be4db`。0模型API，CPU嵌入推理，无训练。


## 2026-12-16 R3图谱离线修复完成（v2.4-material-hygiene）

**触发**：金标准保真审计（`audit_kg_gold_fidelity.py`）报告 `matched_full` 仅 39.6%，`wrong_material` 59 条。

**根因分析**：

1. `wrong_material` 59 条全部是审计脚本的假阳性——gold mention 含全电池后缀（`||HC`/`//HC full cell`）或审计扫描"同值另材料"时不要求 mention 相同，导致把正常的"未提取"误报为"挂错材料"。
2. 接近一半的 `value_only`（条件不符）来自电压窗口缺失，已由 v2.3 电压回填解决。
3. `missing`（44 条）与 `value_not_found`（58 条）是抽取 recall 问题，无法离线修复。

**修复内容（零模型调用）**：

| 修复 | 数量 | 说明 |
|---|---|---|
| 化学式解析器拒绝 → 升格 `formula` 节点 | 34 个节点 | `O3-/P2-` 前缀、`-δ` 末尾、LaTeX 下标等规范化后可解析 |
| 化学式正规化后与已有节点重合 → 边重定向 | 19 个节点 | 重复边去重后 −40 条边 |
| full-cell mention 加入材料别名 | 25 条 | `NNFM-CaTi||HC` → `NNFM-CaTi` 节点 `mentions` |

**审计脚本同步修复**：

- `_norm(gold_mention)` → `_mention_aliases()`：同时匹配 raw 写法与剥离全电池后缀后的写法
- `missing` 细分为 `value_not_found`（材料可解析但值不在其上，属 recall）与 `wrong_material`（同 mention 字符串挂到不同节点，属真正归属错误）

**修复后 v2.4 金标准保真审计（616 行）**：

| 指标 | v2.0 | v2.3（电压回填） | v2.4（本次） |
|---|---|---|---|
| matched_full | 39.6% | 54.5% | 54.5% |
| found（匹配+条件缺） | — | 84.4% | 84.4% |
| material_found（材料可解析） | — | — | 93.8% |
| wrong_material（真正归属错） | 59 条（审计误报） | 52 条（审计误报） | **0 条** |
| value_not_found（recall 缺失） | — | — | 58 条 |
| missing（图谱无该篇该属性） | 44 条 | 44 条 | 38 条 |

matched_full 54.5% 未达 R3 验收线 ≥85%。剩余缺口全部是抽取 recall（58+38=96 条），无法靠图谱后处理提升，须等 R2 重抽取后重建图谱。

**产物**：

- `backend/infrastructure/graph/material_backfill.py`（新建，7 单测全通）
- `scripts/backfill_formula_materials.py`（新建）
- `data/kg/v2.4-material-hygiene/`（nodes 51091 / edges 106626 / decisions.jsonl / manifest.json）
- `outputs/thesis/kg_gold_fidelity/v2.4-material-hygiene.json`
- `outputs/thesis/numbers.csv` +7 行
- Neo4j 主库 7687 已更新为 v2.4（formula 节点 2574 / paper_scoped 2700）
- 全仓 3032 passed / 14 skipped / 0 failed；ruff 通过
