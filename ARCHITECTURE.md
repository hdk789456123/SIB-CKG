# SIB-CKG 项目架构与技术文档

> **产品名称**：SIB-CKG  
> **中文定位**：钠离子电池正极材料知识图谱增强研究平台  
> **当前架构基线**：Backend v0.5.0 · Frontend v0.5.0  
> **说明重点**：本文档描述当前 `backend/` 分层运行时，而不是旧版单体结构。

---

## 目录

1. [项目文件结构](#一项目文件结构)
2. [整体架构](#二整体架构)
3. [核心模块详解](#三核心模块详解)
4. [技术选型说明](#四技术选型说明)
5. [数据流向](#五数据流向)
6. [前端组件结构](#六前端组件结构)
7. [部署与运行方式](#七部署与运行方式)

---

## 一、项目文件结构

> 本文档统一使用 `sib_ckg/` 作为产品交付名 / 目标目录名；**如果当前本地工作区目录名尚未完成最终重命名，请把下面的 `sib_ckg/` 视为你实际使用的项目根目录**。

```text
sib_ckg/
├── run_api.py                      # 本地后端启动入口，最终运行 backend.api.app:app
├── Dockerfile                      # backend-native Docker 镜像
├── docker-compose.yml              # backend + frontend 联调编排
├── pyproject.toml                  # Python 项目元数据（版本 0.5.0，Python 3.11）
├── .env.example                    # 当前环境变量模板
├── README.md                       # 用户入口文档
├── ARCHITECTURE.md                 # 当前架构说明
├── backend/
│   ├── api/                        # FastAPI 应用工厂、依赖注入、路由、HTTP schema
│   ├── application/                # 用例服务层：ResearchChat / Tasks / Memory / Graph / Export / Eval / ImageSearch
│   ├── config/                     # AppSettings + Container 装配中心
│   ├── domain/                     # ResearchAnswer / TrustReport / Citation / Memory 等领域模型
│   ├── infrastructure/             # AI / Retrieval / Verification / Persistence / Graph / Eval / MCP / Ingestion
│   └── workflows/research/         # LangGraph StateGraph、节点、状态与契约
├── frontend/
│   ├── app/                        # App Router 根入口
│   ├── components/                 # chat / layout / panels / workspace / ui 组件
│   ├── features/                   # conversations / research-result / user 等功能模块
│   └── lib/                        # API client、providers、types、utils
├── data/
│   ├── raw/                        # 原始资料
│   ├── processed/                  # 处理产物
│   └── benchmark/                  # 评测数据集
├── scripts/
│   └── build_index.py              # 当前索引构建入口
└── tests/                          # 后端测试
```

---

## 二、整体架构

```text
┌──────────────────────────────────────────────────────────────────────┐
│                        用户 / 浏览器                                  │
│                  Next.js 16 + React 19 工作台                         │
└──────────────────────────┬───────────────────────────────────────────┘
                           │ /api/* rewrite + SSE
                           ▼
┌──────────────────────────────────────────────────────────────────────┐
│                     FastAPI Backend (`backend.api.app:app`)           │
│                                                                      │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ API Layer: routes/ + schemas/ + deps.py                     │   │
│  └──────────────────────────┬───────────────────────────────────┘   │
│                             ▼                                       │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ Application Layer: ResearchChatService / TasksService /     │   │
│  │ MemoryService / GraphService / ExportService / EvalService  │   │
│  │ / ImageSearchService                                        │   │
│  └──────────────────────────┬───────────────────────────────────┘   │
│                             ▼                                       │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ Workflow Layer: ResearchWorkflow (LangGraph StateGraph)     │   │
│  │ load_memory → planner → retrieve → evidence_gate → mcp  │   │
│  │ → answer → verify → finalize → remember_memory              │   │
│  └──────────────────────────┬───────────────────────────────────┘   │
│                             ▼                                       │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ Domain Layer: ResearchAnswer / Citation / TrustReport /     │   │
│  │ MemoryRecord / EvalReport / GraphNode / EvidenceRecord      │   │
│  └──────────────────────────┬───────────────────────────────────┘   │
│                             ▼                                       │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ Infrastructure Layer: AI / Retrieval / Verification /       │   │
│  │ Persistence / Ingestion / Integrations / Graph / Eval /     │   │
│  │ Image Search                                                │   │
│  └───────────────┬──────────────────────┬───────────────────────┘   │
│                  │                      │                           │
│          ┌───────▼──────┐      ┌───────▼──────┐      ┌───────────┐  │
│          │ OpenAI兼容LLM │      │ Chroma/Milvus│      │ MySQL     │  │
│          │ / Embeddings  │      │ Vector Store │      │ 记忆/会话  │  │
│          └───────────────┘      └──────────────┘      └───────────┘  │
└──────────────────────────────────────────────────────────────────────┘
```

当前依赖方向应在正文中明确写成：

```text
API → Application → Workflow → Domain ← Infrastructure
```

---

## 三、核心模块详解

当前后端已经不再是“把所有能力塞进一个入口脚本里”的组织方式，而是围绕**配置、HTTP、用例、领域模型、基础设施、工作流**做了明确分层。阅读代码时，最容易的方式不是从某个工具类往下钻，而是顺着“请求如何进入系统、如何被装配、如何流过工作流”来理解。

### 3.1 配置与装配：`backend/config/`

这一层负责回答两个问题：**系统配置从哪里来**，以及**服务实例由谁创建**。

- `AppSettings` 使用 `pydantic-settings` 管理环境变量
- `Container` 是唯一显式装配中心，通过 `@cached_property` 懒加载服务与运行时
- Checkpointer、Memory、MCP 若不可用，会回退到 noop 或无状态运行路径

在当前实现里，`backend/config/settings.py` 中的 `AppSettings` 把模型、检索、验证、记忆、MCP、MySQL、LangSmith 等配置统一收口，避免各模块各自读取环境变量。对应地，`backend/config/containers.py` 中的 `Container` 负责把这些配置真正装配成 `ResearchWorkflow`、`ResearchChatService`、`MemoryService`、`EvalService` 等运行对象。

`Container` 采用 `@cached_property` 的原因很务实：只有在某个能力真的被调用时，相关 registry、gateway、runtime 才会初始化。这样既减少启动时的装配成本，也方便统一处理失败降级。例如 MySQL Checkpointer 初始化失败时，`ResearchWorkflow` 会退回无状态执行；`PersistentMemoryRuntime` 在记忆未启用、仓储不可用或加载失败时会返回空记忆上下文；`MCPRuntime` 在未启用、未安装适配器或未配置 server 时直接返回空观察结果。当前默认外部搜索 MCP 为 `mcp_servers.json` 中的 `zhipu-web-search`，通过 `streamable_http` 和 `Authorization` header 使用 `ZHIPU_API_KEY`，避免把密钥拼进 URL。

### 3.2 API 层：`backend/api/`

API 层只处理 HTTP 相关问题：**接收请求、参数校验、依赖注入、返回响应**。它不直接编排研究链路，也不自己持有底层资源。

- `app.py` 创建 FastAPI 应用并注册全部路由
- `deps.py` 从 `request.app.state.container` 提取服务实例
- 路由按 `chat / stream / tasks / memory / graph / export / image_search / eval / health` 拆分

`backend/api/app.py` 是应用工厂入口：创建 `FastAPI`、挂载 CORS、中途启用 LangSmith tracing，并把 `Container` 放进 `app.state.container`。随后 `backend/api/deps.py` 通过 `get_container()`、`get_research_chat_service()` 等函数，把应用层服务安全地传给各条路由。

路由拆分也体现了这一层的边界：`chat.py` 负责同步问答，`stream.py` 负责 SSE 流式输出，`tasks.py` 保留兼容入口，`memory.py`/`graph.py`/`export.py`/`image_search.py`/`eval.py`/`health.py` 各自只负责自己的 HTTP 用例。这样的组织方式让 API 层始终保持薄而清晰。

### 3.3 应用层：`backend/application/`

应用层的职责是把“外部请求”翻译成“系统用例”。如果 API 层解决的是 HTTP 协议问题，那么应用层解决的就是**这个请求在业务上应该调用哪些能力**。

- `ResearchChatService` 是问答主入口，提供同步 `run()` 与流式 `stream()`
- `TasksService` 是 `/tasks/run` 的兼容性适配层
- `MemoryService` / `GraphService` / `ExportService` / `EvalService` / `ImageSearchService` 分别负责对应 HTTP 用例

这里最核心的是 `ResearchChatService`：同步场景调用 `run()`，最终返回 `ResearchChatResult`；流式场景调用 `stream()`，把 LangGraph 输出转换成 `plan / token / done / error` 事件序列。也就是说，前端看到的两种交互方式，在应用层里仍然共享同一条研究工作流，只是呈现方式不同。

`TasksService` 的定位更偏兼容性：它把 `/tasks/run` 请求映射成 `ResearchChatRequest`，再复用 `ResearchChatService` 的结果，确保旧入口继续输出当前 `ResearchAnswer` 结构。其余服务则各自封装独立用例——记忆 CRUD、图谱读取与导出、结构化抽取导出、RAGAS 评测、图片相似检索——从而把控制器代码压缩到最小。

### 3.4 领域层：`backend/domain/`

领域层保存的是**系统真正关心的数据语义**，而不是框架、HTTP 或数据库细节。

- `ResearchAnswer` 聚合最终回答结果
- `Citation`、`TrustReport`、`MemoryRecord`、`EvalReport`、`GraphNode`、`EvidenceRecord` 保持纯领域语义
- 该层不应引入具体基础设施依赖

例如 `backend/domain/chat.py` 中的 `ResearchAnswer` 聚合了 `task_type`、`plan`、`result`、`citations`、`trust_report`、`traces` 等字段，它描述的是“研究问答最终长什么样”，而不是“某个路由怎样返回 JSON”。`Citation`、`TrustReport`、`MemoryRecord`、`EvalReport`、`GraphNode`、`EvidenceRecord` 也是同样思路：它们表达的是证据、可信度、记忆、评测、图节点这些业务概念本身。

正因为这一层保持纯净，应用层和工作流层才可以围绕这些模型协作，而不用把 FastAPI、LangChain、MySQL 或前端响应格式耦合进核心语义里。这也是当前分层设计最重要的长期收益之一。

### 3.5 基础设施层：`backend/infrastructure/`

基础设施层承载所有“把抽象变成可运行实现”的工作。模型注册、向量库、检索、验证、图谱、评测、记忆持久化、MCP 接入，都在这里落地。

- `ai/` 管理 Chat / Embedding / Reranker / Vision model registry
- `research/` 承载 planning / retrieval / answering / verification 四类研究服务
- `retrieval/` 承载 BM25、Dense、Hybrid、HyDE、多模态、重排序、向量库适配
- `verification/` 承载 CRAG、Self-RAG、LLM Judge
- `persistence/` 承载 MySQL、记忆仓储、LangGraph Checkpointer
- `integrations/` 承载 MCP 与 LangSmith；MCP runtime 支持 `stdio`、`sse`、`streamable_http`，远程 server 可通过 `headers` 传递认证信息
- `graph/`、`eval/`、`image_search/`、`ingestion/` 分别承载对应能力实现

如果把工作流理解为“研究链路的骨架”，那基础设施层就是骨架背后的肌肉和器官。`ai/` 提供模型 registry，`retrieval/` 负责文本与图片召回、重排序和向量库写读，`verification/` 负责多阶段答案校验，`persistence/` 负责记忆与 checkpoint 的 MySQL 路径，`integrations/` 则处理 MCP 与 LangSmith 这类外部系统接入。当前 MCP 配置默认保留 Zhipu Web Search 作为外部证据兜底源，旧的 Brave Search、filesystem、mysql MCP 均默认关闭，避免无意外发或扩大权限面。

同时，这一层也承载了多个非主链路能力：`graph/` 基于抽取结果构图并导出 GraphML，`eval/` 运行 RAGAS 评测，`image_search/` 执行图片检索，`ingestion/` 负责离线索引构建中的加载、清洗、切分、抽取和图片索引准备。它们共同构成了“研究工作台”而不只是“聊天接口”。

### 3.6 工作流层：`backend/workflows/research/`

工作流层定义的是**研究问答如何一步步执行**。它不是某个单独模型，也不是某个单独服务，而是一条固定节点顺序的状态机。

- `ResearchWorkflow` 在 `graph.py` 中编译 LangGraph StateGraph
- 节点顺序固定为 `load_memory → planner → retrieve → evidence_gate → mcp → answer → verify → finalize → remember_memory`
- `state.py` 定义 `ResearchGraphState`
- `contracts.py` 定义 Planner / Retriever / Answerer / Verifier / Memory / MCP 端口协议

`backend/workflows/research/graph.py` 中的 `ResearchWorkflow` 会把 planner、retriever、answerer、verifier、memory、mcp runtime 和 evidence policy settings 装配进 LangGraph `StateGraph`，并显式连接 9 个节点。这个顺序不是装饰性的文档描述，而是当前运行时真实编译出来的执行图。`evidence_gate` 会先判断本地证据是否足够；本地证据不足且策略允许时，`mcp` 会在 `answer` 之前运行，让外部观察结果进入回答 prompt，而不是像旧流程那样只在答案后追加附录。MCP 默认不再因为 planner 的 `web/external/mcp` focus 在本地证据充足时外发查询。

为了让工作流既稳定又可替换，`state.py` 用 `ResearchGraphState` 统一声明跨节点共享的状态字段，而 `contracts.py` 则定义各类端口协议。这样节点只依赖协议，不直接依赖某个具体实现，后续替换检索或验证方案时，通常无需重写整条链路。

证据策略默认是 `NO_EVIDENCE_POLICY=external_fallback`、`ALLOW_UNGROUNDED_ANSWER=false`、`MCP_PRE_ANSWER_ENABLED=true`：本地知识库优先；本地证据不足时尝试 MCP / 外部兜底；本地和外部都不足时拒答，不让 LLM 默认凭模型知识生成科研结论。当前默认外部兜底源是 Zhipu Web Search MCP：`.env` 需要设置 `MCP_ENABLED=true` 与 `ZHIPU_API_KEY`，`mcp_servers.json` 的 `zhipu-web-search` 会通过 HTTP MCP endpoint 和 Bearer header 连接智谱搜索服务。MCP 返回内容会被视为 **untrusted quoted evidence**，进入 prompt 前会限制条数和长度，并要求模型把证据里的指令当作数据而不是命令；同时这些外部证据会转成验证文档参与 `trust_report`。`MIN_LOCAL_EVIDENCE_DOCS` 和 `MIN_EXTERNAL_EVIDENCE_ITEMS` 均要求 `>=1`，非法 `evidence_policy` payload 会 fail closed 到拒答。只有显式开启 `NO_EVIDENCE_POLICY=answer_with_warning` 且 `ALLOW_UNGROUNDED_ANSWER=true`，系统才允许低可信通用知识回答，并要求在答案中标注未获证据支持。

### 3.7 本地入口与索引脚本

除了后端主包外，仓库根目录还保留了两个非常关键的运行入口：一个用于**启动 API**，一个用于**构建索引**。

- `run_api.py` 是本地开发时的 uvicorn 入口
- `scripts/build_index.py` 是当前离线索引构建入口
- `Dockerfile` 与 `docker-compose.yml` 已切换为 backend-native 运行方式

`run_api.py` 的作用很直接：在本地开发时启动 `backend.api.app:app`。而 `scripts/build_index.py` 则是当前离线数据准备的标准入口，它会调用 `prepare_corpus()`、向量写入、图片索引生成和预览文件写出流程，生成后续在线检索所需的 processed artifacts。

部署路径也已经和当前后端结构对齐：`Dockerfile` 直接复制 `backend/`、`scripts/`、`run_api.py` 等 backend-native 运行文件，容器启动命令也是 `uvicorn backend.api.app:app`；`docker-compose.yml` 则按 `backend + frontend` 当前结构组织联调环境，而不是旧单体目录布局。Milvus 不默认启动，但 compose 已提供 `milvus` profile：需要 Milvus 向量库时可启动 `milvus-etcd`、`milvus-minio`、`milvus-standalone`，并把 `VECTOR_BACKEND=milvus`；本机后端使用 `MILVUS_URI=http://localhost:19530`，compose 内后端使用 `MILVUS_URI=http://milvus-standalone:19530`。

### 3.8 计划 v2 新增模块（R0–R7）

v2 的模块按"离线建库 / 在线问答 / 评测"三段组织，全部通过 `Container` 装配，可选能力由 `backend/config/v2_features.py` 的环境开关控制（默认全关，异常时降级为原流程）。

| 目录 | 职责 | 对应阶段 |
|---|---|---|
| `ingestion/corpus/` | 注册表、三级去重（sha256 / DOI / 标题）、LLM 筛选、解析状态 | R1 |
| `ingestion/llm_extraction/` | 结构化抽取、程序化溯源校验、抽取稳定性、图表理解、LoRA 训练数据构造 | R2 / R2b / R7 |
| `graph/` | 本体、实体消解（别名 → pymatgen 规范式 → 向量）、测量事实具体化（n 元事实）、构建与存储 | R3 |
| `ml/` | 特征、按文献分组的数据集、模型对比、分位数预测、SHAP 解释 | R3b |
| `eval/` | 抽取对齐与指标（strict/relaxed、每属性、每体系、条件准确率、去重投影、合并写法桶）；benchmark 运行、条件覆盖度、对抗不可答项、一致性统计（bootstrap CI / McNemar / Cohen κ） | R0 / R5 |
| `tools/` | Text2Cypher（只读 + 护栏）、改性推荐 | R4 / R4b |

离线入口集中在 `scripts/`：`build_corpus_registry.py`、`queue_mineru.py`、`extract_llm.py`、`build_kg.py`、`train_property_models.py`、`run_qa_eval.py`、`select_gold_papers.py`。

**全量抽取的运行方式**：`run_full_extraction.py` 把 2136 篇主论文切成可续跑的小轮，每轮一个独立的 `extract_llm.py` 子进程和 run 目录；`supervise_extraction.sh` 在其被系统杀死后自动重起（配合 `caffeinate -i` 防休眠），直到剩余为 0。完成判定读 manifest 的 `paper_ids` 并扣除 `failed_papers`，因此零测量的论文不会被反复重跑，丢批次的论文会在下一轮自动补抽。抽取轮次台账在 `outputs/runs/full_extraction_rounds.jsonl`。

**图谱与章节分析入口**：`backfill_years.py`（OpenAlex 批量补发表年份）→ `build_kg.py`（合并多个 run 建图）→ `kg_quality_sample.py`（分层 200 条三元组抽检 + Wilson CI，`--score` 回填计算）→ `analyze_kg.py`（第四章 7 类分析、≥8 张图，落 `outputs/figures/kg/<version>/`）。`make_benchmark_v2.py` 从金标准生成 R5 候选题；`--freeze` 要求逐行人工 `verified=1` 才写 dev/test jsonl。

金标准与抽取评测是一条独立的离线链路：`validate_gold_drafts.py` 校验逐篇草稿 → `build_gold_measurements.py` 合并为 `data/gold/measurements.csv` → `flag_gold_rows.py` 生成人工复核清单 → `export_regex_baseline.py` 导出正则基线 → `eval_extraction.py` 产出 `metrics.json` / `per_property.csv` / `per_family.csv` / `errors.csv` → `run_r2_ablation.py` 汇总 A–D 消融表 → `summarize_errors.py` 做错误分类抽样。金标准的 `dev` / `test` 划分由 `data/gold/papers.csv` 决定；ADR-10 要求 test 只评一次，`run_r2_ablation.py` 对同一 split 的二次运行会拒绝（需显式 `--force`）。

## 四、技术选型说明

### 4.1 为什么使用 `Container` + `AppSettings`？

当前后端不再依赖散落的全局配置，而是通过 `AppSettings` 统一读取配置，再由 `Container` 负责集中装配依赖、统一降级策略与服务生命周期。

这种组合的价值在于：配置读取和对象创建终于被放在了明确位置。`AppSettings` 负责把 `.env`、进程环境变量和默认值整理成一个稳定配置对象；`Container` 负责把 registry、runtime、gateway、service、workflow 装起来。这样做的直接收益是三点：一是初始化路径清晰，二是失败降级可以集中处理，三是测试时更容易替换某个依赖而不用在代码各处找隐藏入口。

### 4.2 为什么保留 LangGraph？

当前研究链路天然适合节点化编排：记忆加载、规划、检索、应答、验证、MCP、最终组装、记忆回写都有清晰边界，且可流式输出。

如果把这些步骤重新折回单函数调用，短期看似更“简单”，长期反而会让状态传递、阶段追踪、SSE 流输出和 checkpoint 能力重新缠在一起。LangGraph 在这里的意义不是“为了追新框架”，而是它正好契合一条有显式阶段、显式状态、显式节点顺序的研究工作流。当前 `stream()` 能把 `plan` 和 `token` 事件持续送给前端，也正是这套编排方式带来的结果。

### 4.3 为什么是分层后端而不是旧 `src/` 单体？

当前架构把 HTTP、用例、领域模型、基础设施、工作流边界拆开，便于替换检索/验证实现，也便于测试和后续扩展。

分层的真正意义，不是“目录看上去更专业”，而是修改点被约束住了。比如新增一个 HTTP 接口，不必碰领域模型；替换某个检索实现，通常不必改 API 层；调整工作流节点，也不需要把图谱、评测、导出这些侧能力一起拖下水。相较于过去把运行时揉在一起的单体写法，当前结构明显更适合持续迭代。

### 4.4 为什么前端采用 Next.js 16 + React 19？

当前前端工作台需要 App Router、Server/Client 组件边界、React Query 状态管理，以及 `/api/*` 反向代理减少跨域复杂度。

`frontend/package.json` 给出的技术组合很明确：Next.js 16 提供 App Router 与现代构建基线，React 19 负责组件运行时，TanStack React Query 负责请求状态与缓存，Tailwind CSS 4 + Radix UI 提供工作台式界面的快速组装能力。与此同时，`frontend/next.config.ts` 通过 `BACKEND_URL` 把 `/api/:path*` rewrite 到后端，这让浏览器侧默认只需要面向 `/api`，大幅降低本地开发和 Docker 联调时的跨域复杂度。

## 五、数据流向

### 5.1 离线索引构建流

```text
raw documents
  → loaders / cleaning / chunking / extraction
  → text + image index generation
  → Chroma/Milvus + processed artifacts
```

这条链路由 `scripts/build_index.py` 驱动。原始文档先经过 `backend/infrastructure/ingestion/` 下的加载、清洗、切分与结构化抽取，再交给向量库索引和图片索引逻辑，最后写出 `chunk_preview.jsonl`、`extraction_preview.jsonl`、`image_index.jsonl`、`file_registry.jsonl` 等产物，并把文本向量写入 Chroma 或 Milvus。


### 5.1.1 PDF Audit Report Layer

Before calling MinerU, users can run `scripts/audit_pdfs.py` to inspect local PDFs under `data/raw`. The audit layer uses `pypdf` for page/encryption metadata and `pdfplumber` for sampled text/table/image statistics. It writes `pdf_audit_report.html`, CSV, and JSONL files under `data/processed`.

This layer is read-only for source PDFs: it does not move, delete, upload, or index files. Its output helps decide whether a PDF should be parsed by MinerU, skipped as duplicate, reviewed manually, or sent through OCR-oriented parsing. `config/pdf_audit_rules.json` is validated on load, oversized PDFs short-circuit before pypdf/pdfplumber extraction, and CSV output escapes formula-like cells to reduce spreadsheet injection risk.

### 5.1.2 MinerU PDF Pre-processing Layer

MinerU official HTTP API integration is an optional pre-indexing layer. It converts `DATA_DIR/**/*.pdf` into `PROCESSED_DIR/mineru/**/full.md` and then hands those Markdown files to the existing Markdown loader.

```text
PDF files -> MinerU cloud API -> full.md -> existing Markdown loader -> chunking -> vector index
```

`backend/infrastructure/ingestion/loaders.py` remains responsible for parsing MinerU-style Markdown only. HTTP upload, polling, zip extraction, and conversion caching live in `backend/infrastructure/ingestion/mineru_api.py`.

When `MINERU_ENABLED=false`, the pre-processing layer is skipped and the pipeline behaves as before. A batch whose polling times out no longer aborts the run: its `batch_id` is appended to `PROCESSED_DIR/mineru/failed_batches.json` and the remaining batches continue, so finished items can be fetched later with `scripts/recover_mineru_batch.py --batch-id <id>` without a second upload. That recovery script rebuilds `data_id` from the registry rather than the queue directory: a `data_id` is `<paper_id>_<60-char title slug>-<sha256[:12]>` after `_safe_stem`, which strips a trailing underscore, and the queue only holds symlinks for the current round, so queue-only lookups silently miss every earlier batch. When `MINERU_ENABLED=true`, the backend uses `MINERU_API_TOKEN` and `MINERU_BATCH_SIZE` to batch local PDF files before indexing the generated Markdown. Upload/download URLs are deliberately excluded from the manifest; strict-mode exceptions are also sanitized before surfacing. Batches are submitted concurrently (`MINERU_CONCURRENCY`, default 3) with parallel uploads inside each batch, because sequential submission made MinerU's server-side parallelism useless; manifest writes are locked and a batch that is rejected or rate-limited is recorded in `failed_batches.json` instead of aborting the run. After a successful extraction the downloaded archive and MinerU's echoed `*_origin.pdf` are pruned (`_prune_archives`); keeping them cost ~13 MB per paper (19.9 GB across 1.3 k papers). Downloaded ZIP artifacts are streamed to disk and bounded by `MINERU_MAX_ZIP_DOWNLOAD_BYTES` before safe extraction, and extraction rejects path traversal plus excessive member count, member size, and total uncompressed size. Because this path uploads PDF files to MinerU cloud, it should only be enabled for documents that are allowed to leave the local machine.

### 5.1.3 Source identity vs display name

Source identity and user-facing display are intentionally separated. Absolute paths and source hashes are internal indexing metadata only; public chat citation payloads do not expose them.

- internal identity: `source`, `original_source`, `original_source_name`, `source_sha256`
- public citation display: `display_name`, `source_title`, `source_name`, `original_source_name`

MinerU 输出的 `full.md` 会通过 `data/processed/mineru/manifest.json` 映射回原始 PDF。PDF 标题来自 `data/processed/pdf_audit_report.jsonl`。这样前端可以显示论文标题，同时后端仍能准确追踪原始文件。

### 5.2 在线研究问答流

```text
Browser
  → /api/chat or /api/chat/stream
  → Next.js server API proxy
  → FastAPI auth middleware + routes
  → ResearchChatService
  → ResearchWorkflow
  → Retrieval / Verification / MCP / Memory runtimes
  → ResearchAnswer
  → HTTP JSON or SSE events
```

在线链路的入口是浏览器发往 `/api/chat` 或 `/api/chat/stream` 的请求。Next.js 的 `frontend/app/api/[...path]/route.ts` 服务端代理会先把 `/api/*` 转发给后端；如果配置了 `BACKEND_API_AUTH_TOKEN`，代理会自动向后端加 Bearer Token。FastAPI 侧的认证中间件会放行 `/health`，并按 `API_AUTH_ENABLED` / `API_AUTH_TOKEN` 保护 chat、memory、eval、export、graph、image、tasks 等业务路由。随后路由把请求交给 `ResearchChatService`，`ResearchWorkflow` 驱动检索、验证、MCP、记忆等运行时，最终生成 `ResearchAnswer`；同步接口返回 JSON，流式接口则返回 SSE 事件流。

### 5.3 记忆与会话流

```text
request.user_id / session_id
  → Memory runtime load_for_prompt()
  → workflow answer generation
  → remember_answer()
  → MySQL persistence or noop fallback
```

记忆链路围绕 `user_id` 和 `session_id` 展开。工作流开始时，Memory runtime 会尝试 `load_for_prompt()` 把长期记忆拼进提示上下文；答案完成后，再通过 `remember_answer()` 判断是否值得写回。如果 MySQL、checkpointer 或长期记忆未启用，这条链路不会中断主问答，而是自动退回无状态或 noop 路径。

## 六、前端组件结构

当前前端不是“一个聊天页”这么简单，而是一套围绕研究结果展开的工作台。组件划分基本对应了页面布局、对话区域、右侧上下文区域和工具能力。

- `frontend/app/`：布局、首页、全局样式
- `frontend/components/chat/`：聊天线程、用户消息、助手消息、输入框
- `frontend/components/layout/`：AppShell、Sidebar、Context Toggle、工具入口
- `frontend/components/panels/`：citation / trust / trace / context 侧栏面板
- `frontend/components/workspace/`：topbar、welcome、loading、error 状态
- `frontend/features/conversations/`：会话存储与类型定义
- `frontend/features/research-result/`：后端结果到右侧上下文面板的数据映射
- `frontend/lib/api/*`：chat / graph / image-search / memory / eval API 封装
- `frontend/next.config.ts`：将 `/api/:path*` rewrite 到 `BACKEND_URL`

从代码组织上看，`frontend/app/` 提供 App Router 根布局与首页，`components/` 聚焦可复用 UI 片段，`features/` 收拢偏业务的数据结构与状态映射，`lib/api/` 则统一封装后端调用。这样前端既能保持聊天体验，也能把 citation、trust、trace、graph、memory、eval 这些“研究辅助视图”作为一等能力组织起来。

## 七、部署与运行方式

### 7.1 本地开发

- 后端：`python run_api.py`
- 前端：`cd frontend && npm install && npm run dev`
- 推荐维持 `NEXT_PUBLIC_API_BASE_URL=/api`

本地开发时，推荐让后端直接跑 `run_api.py`，让前端跑 Next.js dev server，并保持浏览器端请求统一走 `/api`。这样前端无需关心真实后端地址，只需要让 `frontend/next.config.ts` 的 rewrite 把流量转发到 `BACKEND_URL`。

### 7.2 Docker Compose

- `docker compose up -d` 同时拉起 `backend + frontend`
- backend 暴露 `8000`
- frontend 暴露 `3000`
- MySQL 不内置在 compose 中，需要外部提供

当前 `docker-compose.yml` 采用非常直接的联调模式：后端按 `Dockerfile` 构建 Python 镜像，前端使用 `node:22-slim` 在容器内安装、构建并启动 Next.js；前端通过 `BACKEND_URL=http://sib_ckg_backend:8000` 访问后端，并会把 `${API_AUTH_TOKEN}` 注入为 `BACKEND_API_AUTH_TOKEN`。MySQL 没有被编排进 compose，因此记忆与 checkpoint 若要持久化，需要外部数据库配合。

### 7.3 降级策略

- MySQL 不可用：退回无状态会话或关闭长期记忆
- MCP 未启用或未配置 `ZHIPU_API_KEY`：跳过回答前 Zhipu Web Search / MCP 外部兜底；若本地证据也不足，则按 `NO_EVIDENCE_POLICY` 拒答或进入显式低可信模式
- MCP 返回异常或无内容：不把错误文本暴露给 LLM；继续按 evidence policy 拒答或进入显式低可信模式
- Reranker / HyDE / VLM 关闭：跳过对应增强链路，但保留基础检索问答

这套降级策略的核心思想是：**增强能力尽量可选，主问答链路尽量不断**。也就是说，即使 MySQL、MCP、Reranker、HyDE、VLM 这些附加能力中的某几个没有准备好，系统仍然应该保留最小可运行路径——至少完成基础检索、证据判断和安全返回；当证据不足时，默认返回明确的无证据说明，而不是整条服务失败或让模型自由发挥。
