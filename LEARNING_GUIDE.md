# SIB-CKG 学习指南

本文档是 SIB-CKG 项目的系统学习指南。它会帮你理解项目涉及的核心知识点、推荐的学习路径、源码阅读顺序，以及动手实验的方法。

---

## 目录

- [一、项目知识图谱](#一项目知识图谱)
- [二、前置知识清单](#二前置知识清单)
- [三、推荐学习路径](#三推荐学习路径)
- [四、源码阅读顺序](#四源码阅读顺序)
- [五、核心模块深度拆解](#五核心模块深度拆解)
- [六、动手实验指南](#六动手实验指南)
- [七、推荐学习资源](#七推荐学习资源)
- [八、常见问题解答](#八常见问题解答)

---

## 一、项目知识图谱

这个项目涉及的知识领域可以用以下图谱概括：

```text
                        ┌──────────────────────┐
                        │       SIB-CKG        │
                        └──────────┬───────────┘
           ┌───────────────┬───────┴───────┬───────────────┐
           ▼               ▼               ▼               ▼
    ┌──────────────┐┌──────────────┐┌──────────────┐┌──────────────┐
    │  AI / NLP    ││  后端工程    ││  前端工程     ││  数据工程    │
    └──────┬───────┘└──────┬───────┘└──────┬───────┘└──────┬───────┘
           │               │               │               │
    ┌──────┴──────┐ ┌──────┴──────┐ ┌──────┴──────┐ ┌──────┴──────┐
    │ RAG 系统    │ │ FastAPI     │ │ Next.js     │ │ 文档解析    │
    │ LangChain   │ │ 清洁架构    │ │ React 19    │ │ 向量数据库  │
    │ LangGraph   │ │ 依赖注入    │ │ SSE 流式    │ │ 嵌入模型    │
    │ GraphRAG    │ │ Protocol    │ │ TanStack    │ │ 知识图谱    │
    │ CRAG        │ │ pydantic    │ │ Tailwind    │ │ BM25/Dense  │
    │ Self-RAG    │ │ MySQL       │ │ D3.js       │ │ 重排序      │
    │ LLM Judge   │ │ 测试        │ │ Vitest      │ │ 评测(RAGAS) │
    │ MCP         │ │             │ │             │ │ PDF审计/MinerU│
    └─────────────┘ └─────────────┘ └─────────────┘ └─────────────┘
```

---

## 二、前置知识清单

### 必须掌握 (无法跳过)

| 知识点 | 需要达到的水平 | 学习建议 |
|---|---|---|
| **Python 3.11+** | 熟练使用 dataclass、Protocol、type hint、async/await | 如果不熟悉 Protocol 和 type hint，先花 2 小时学习 |
| **HTTP / REST API** | 理解请求/响应模型、状态码、JSON | 这是理解前后端通信的基础 |
| **Git 基础** | clone、branch、diff、log | 用于跟踪项目变更历史 |

### 核心技能 (本项目的重点)

| 知识点 | 重要程度 | 说明 |
|---|---|---|
| **RAG 原理** | ★★★★★ | 整个项目的核心，必须深入理解 |
| **LangChain** | ★★★★★ | LLM 调用、文档处理、嵌入的基础框架 |
| **LangGraph** | ★★★★★ | 工作流编排引擎，理解 StateGraph 是关键 |
| **FastAPI** | ★★★★☆ | 后端框架，理解路由、依赖注入、中间件 |
| **Pydantic** | ★★★★☆ | 数据验证，贯穿整个项目 (领域模型 + 配置 + API) |
| **向量检索** | ★★★★☆ | Dense/BM25/Hybrid 检索原理 |
| **Next.js / React** | ★★★☆☆ | 前端框架，理解 App Router 和组件模式 |
| **TypeScript** | ★★★☆☆ | 前端语言，理解类型系统 |

### 进阶知识 (用到再学)

| 知识点 | 何时需要 | 说明 |
|---|---|---|
| **GraphRAG** | 研究 retrieve 节点时 | 知识图谱 + 社区检测辅助检索 |
| **CRAG** | 研究 verify 节点时 | 基于置信度的检索文档修正 |
| **Self-RAG** | 研究 verify 节点时 | 声明级自反思验证 |
| **MCP 协议** | 研究 mcp 节点时 | 模型上下文协议的工具集成；当前默认外部搜索源是 Zhipu Web Search MCP |
| **RAGAS 评测** | 研究 eval 模块时 | RAG 系统的标准化评测框架 |
| **PDF 审计 / MinerU** | 导入论文语料时 | `scripts/audit_pdfs.py` 本地筛选，MinerU 官方 API 转 Markdown |
| **NetworkX** | 研究图谱子系统时 | Python 图论库 |
| **D3.js** | 研究前端图谱可视化时 | JavaScript 数据可视化库 |
| **SSE (Server-Sent Events)** | 研究流式输出时 | 服务端推送技术 |
| **Docker / Compose** | 部署时 | 容器化部署 |

---

## 三、推荐学习路径

### 路径一：自上而下 (推荐新手)

从用户视角出发，逐层深入到实现细节：

```text
第 1 周: 跑起来 + 理解全貌
  ├── Day 1: 搭建环境，运行项目，体验完整功能
  ├── Day 2: 阅读 README.md + ARCHITECTURE.md
  ├── Day 3: 理解项目结构，画出模块依赖图
  ├── Day 4: 跟踪一次完整的请求流程 (从浏览器到数据库)
  └── Day 5: 理解 LangGraph 工作流的 9 个节点

第 2 周: 后端核心
  ├── Day 1-2: Config 层 → settings.py + containers.py
  ├── Day 3-4: API 层 → app.py + routes/ + schemas/
  └── Day 5: Application 层 → research_chat/service.py

第 3 周: 工作流 + 检索
  ├── Day 1-2: Workflow 层 → graph.py + state.py + contracts.py + 各节点
  ├── Day 3-4: Infrastructure/retrieval → 各检索策略实现
  └── Day 5: Infrastructure/verification → CRAG + Self-RAG + LLM Judge

第 4 周: 前端 + 进阶
  ├── Day 1-2: 前端整体结构 → page.tsx + chat 组件 + SSE hook
  ├── Day 3: 知识图谱子系统
  ├── Day 4: 记忆子系统 + MCP 集成
  └── Day 5: PDF audit / MinerU / 测试体系 + RAGAS 评测
```

### 路径二：自下而上 (推荐有经验的开发者)

从最底层的技术实现开始，构建对每个组件的深入理解：

```text
Phase 1: 基础设施 (3-4 天)
  → infrastructure/ai/ (AI 注册中心)
  → infrastructure/retrieval/ (检索原语)
  → infrastructure/persistence/ (持久化)

Phase 2: 编排层 (3-4 天)
  → workflows/research/ (LangGraph 工作流)
  → infrastructure/research/ (四大研究服务)
  → infrastructure/verification/ (验证机制)

Phase 3: 应用层 + API (2-3 天)
  → application/ (服务编排)
  → api/ (HTTP 层)
  → config/ (配置 + 装配)

Phase 4: 前端 (2-3 天)
  → lib/api/ (API 客户端 + SSE)
  → features/ (功能模块)
  → components/ (UI 组件)
```

### 路径三：按功能特性 (推荐有特定兴趣的学习者)

选择你最感兴趣的特性，纵向贯穿所有层级：

| 特性 | 涉及文件 (从 API 到实现) |
|---|---|
| **基础问答** | `routes/chat.py` → `research_chat/service.py` → `workflows/research/graph.py` → 各 node |
| **流式输出** | `routes/stream.py` → `service.py stream()` → `graph.py stream()` → `frontend/use-chat-stream.ts` |
| **混合检索** | `retrieval/search.py` → `dense.py` + `bm25.py` + `hybrid.py` |
| **GraphRAG** | `infrastructure/graph/` + `retrieval/graph_retrieval.py` + `前端 KnowledgeGraphDialog` |
| **验证系统** | `verification/crag.py` + `self_reflection.py` + `judge.py` → `TrustCard.tsx` |
| **长期记忆** | `routes/memory.py` → `memory/service.py` → `persistence/` → `MemoryDialog.tsx` |
| **MCP 工具** | `mcp_servers.json` → `.env` 的 `MCP_ENABLED` / `ZHIPU_API_KEY` → `integrations/mcp.py` → `nodes/evidence_gate.py` → `nodes/mcp.py` → `nodes/answer.py` → `nodes/verify.py` |
| **RAGAS 评测** | `routes/eval.py` → `eval/service.py` → `eval/gateway.py` → `EvalDialog.tsx` |
| **PDF 本地体检** | `scripts/audit_pdfs.py` → `backend/infrastructure/ingestion/pdf_audit.py` → `config/pdf_audit_rules.json` |
| **MinerU 预处理** | `scripts/build_index.py` → `mineru_api.py` → `loaders.py` Markdown loader → chunking/indexing |

---

## 四、源码阅读顺序

### 第一轮：骨架理解 (约 2 小时)

按这个顺序快速浏览，建立整体认知框架：

```text
1. pyproject.toml                              # 依赖全貌，了解用了什么技术
2. .env.example                                # 所有可配置项，理解系统的可调参数
3. backend/config/settings.py                  # 配置如何被加载和组织
4. backend/config/containers.py                # 所有组件如何被装配 (最重要的一个文件!)
5. backend/api/app.py                          # FastAPI 应用如何创建
6. backend/workflows/research/state.py         # 工作流状态定义，理解数据流
7. backend/workflows/research/graph.py         # 9 节点管道，理解处理流程
8. backend/domain/chat.py                      # 最终输出是什么样子
9. frontend/app/page.tsx                       # 前端入口，理解 UI 结构
10. frontend/lib/api/chat.ts                   # 前后端如何通信
```

### 第二轮：核心管道深入 (约 4-6 小时)

跟踪一次请求的完整生命周期：

```text
── HTTP 入口 ──
11. backend/api/routes/stream.py               # SSE 端点如何接收请求
12. backend/api/schemas/chat.py                # 请求格式定义
13. backend/api/deps.py                        # 依赖注入如何工作

── 应用服务 ──
14. backend/application/research_chat/dto.py   # 内部请求/响应 DTO
15. backend/application/research_chat/service.py  # 核心编排：run() vs stream()
16. backend/application/research_chat/events.py   # SSE 事件类型定义
17. backend/application/research_chat/presenter.py # 领域模型 → HTTP 响应

── 工作流节点 (按执行顺序) ──
18. backend/workflows/research/contracts.py    # 端口定义 + 数据契约 (非常重要!)
19. backend/workflows/research/nodes/memory.py # load_memory + remember_memory
20. backend/workflows/research/nodes/planner.py  # 查询分类与计划生成
21. backend/workflows/research/nodes/retrieve.py # 多工具检索
22. backend/workflows/research/nodes/evidence_gate.py # 证据门控：本地证据不足时决定是否 MCP 兜底
23. backend/workflows/research/nodes/mcp.py      # 回答前 MCP 兜底，外部证据进入 prompt 与验证
24. backend/workflows/research/nodes/answer.py   # LLM 答案生成
25. backend/workflows/research/nodes/verify.py   # 三级验证；本地 + MCP 外部证据都会参与
26. backend/workflows/research/nodes/finalize.py  # 最终组装

── 研究服务 (节点的实际实现) ──
27. backend/infrastructure/research/__init__.py    # PlannerService
28. backend/infrastructure/research/retrieval.py   # RetrievalService (最复杂的服务)
29. backend/infrastructure/research/answering.py   # AnswerService
30. backend/infrastructure/research/verification.py # VerificationService
```

### 第三轮：子系统深入 (按需，每个约 1-2 小时)

```text
── 检索子系统 ──
30. backend/infrastructure/retrieval/search.py     # 检索统一入口
31. backend/infrastructure/retrieval/dense.py      # 稠密向量检索
32. backend/infrastructure/retrieval/bm25.py       # BM25 稀疏检索
33. backend/infrastructure/retrieval/hybrid.py     # 混合检索 (RRF)
34. backend/infrastructure/retrieval/hyde.py       # HyDE 假设文档嵌入
35. backend/infrastructure/retrieval/rerank.py     # 重排序
36. backend/infrastructure/retrieval/multimodal.py # 多模态融合
37. backend/infrastructure/retrieval/graph_retrieval.py  # 图谱辅助检索

── 验证子系统 ──
38. backend/infrastructure/verification/crag.py           # CRAG 实现
39. backend/infrastructure/verification/self_reflection.py # Self-RAG 实现
40. backend/infrastructure/verification/judge.py           # LLM Judge 实现
41. backend/infrastructure/verification/support.py         # 支撑度计算

── AI 模型管理 ──
42. backend/infrastructure/ai/chat_models.py    # LLM 注册中心 + Profile 机制
43. backend/infrastructure/ai/embeddings.py     # 嵌入/重排序/视觉模型注册中心
44. backend/infrastructure/ai/prompts.py        # Prompt 模板管理

── 持久化 ──
45. backend/infrastructure/persistence/mysql.py               # MySQL 连接
46. backend/infrastructure/persistence/memory_repository.py   # 记忆仓储
47. backend/infrastructure/persistence/runtime.py             # 记忆运行时
48. backend/infrastructure/persistence/checkpoint.py          # LangGraph Checkpointer

── 数据导入 / PDF 预处理 ──
49. scripts/audit_pdfs.py                            # 本地 PDF 体检报告入口
50. backend/infrastructure/ingestion/pdf_audit.py     # pypdf/pdfplumber 抽样、规则判断、HTML/CSV/JSONL 报告
51. config/pdf_audit_rules.json                       # PDF 筛选阈值与钠电关键词
52. backend/infrastructure/ingestion/mineru_api.py    # MinerU 官方 API、流式上传/下载、安全解压、manifest 缓存
53. scripts/build_index.py                            # MinerU 预处理与增量/全量索引入口

── 前端 ──
54. frontend/app/layout.tsx                         # 根布局
50. frontend/components/chat/chat-thread.tsx         # 消息列表渲染
51. frontend/components/chat/chat-composer.tsx        # 输入区
52. frontend/features/chat/hooks/use-chat-stream.ts  # SSE 流式核心 hook
53. frontend/features/conversations/storage.ts       # 本地持久化
54. frontend/features/research-result/mappers.ts     # 响应映射
55. frontend/components/TrustCard.tsx                # 可信度展示
56. frontend/components/KnowledgeGraphDialog.tsx     # D3 知识图谱
```

---

## 五、核心模块深度拆解

### 5.1 Container — 理解依赖装配

`containers.py` 是理解整个系统的**钥匙**。它定义了所有组件的创建和装配关系。

**关键设计模式**: IoC (控制反转) + 懒加载单例

```python
class Container:
    # 第一层: 基础设施
    @cached_property
    def chat_model_registry(self): ...      # LLM 模型池
    @cached_property
    def embedding_registry(self): ...       # 嵌入模型池

    # 第二层: 业务服务 (依赖第一层)
    @cached_property
    def planner_service(self): ...          # 需要 chat_model_registry
    @cached_property
    def retrieval_service(self): ...        # 需要 embedding_registry

    # 第三层: 工作流 (依赖第二层)
    @cached_property
    def research_workflow(self): ...        # 需要所有研究服务

    # 第四层: 应用入口 (依赖第三层)
    @cached_property
    def _research_chat_service(self): ...   # 需要 workflow
```

**学习要点**:
- 为什么使用 `cached_property` 而不是 `__init__` 中直接创建？→ 懒加载避免启动时创建所有组件
- 为什么 checkpointer 用 try/except？→ MySQL 不可用时的优雅降级
- 为什么 memory 和 MCP 有 Noop 实现？→ 可选功能的零成本关闭

### 5.2 LangGraph 工作流 — 理解状态机

**核心概念**:

```text
StateGraph: 有向无环图 (DAG)，每个节点是一个函数
  - 节点函数签名: (state: dict) -> dict (返回要更新的 state 字段)
  - 边定义执行顺序
  - state 在节点间传递和累积
  - checkpointer 可以持久化 state 实现断点续传
```

**工厂模式**:

每个节点都通过 `make_*_node(service)` 工厂函数创建。这个模式的好处是：
- 节点函数闭包捕获了服务实例，避免将服务放入 state
- 节点函数保持 `(state) -> dict` 的纯签名，符合 LangGraph 约定
- 服务可以在测试中被 mock 替换

```python
def make_planner_node(planner: PlannerPort):
    def node(state: ResearchGraphState) -> dict:
        plan = planner.plan(query=state["query"], messages=state["messages"])
        return {"plan_draft": plan, "task_type": plan.task_type.value, ...}
    return node
```

### 5.3 Protocol 端口 — 理解解耦设计

项目使用 Python 的 `Protocol` 实现结构化类型的接口定义：

```python
class PlannerPort(Protocol):
    def plan(self, *, query: str, messages: list) -> ResearchPlanDraft: ...

class RetrieverPort(Protocol):
    def retrieve(self, *, query: str, plan: ResearchPlanDraft, mode: str | None) -> RetrievedContext: ...
```

**为什么用 Protocol 而不是 ABC？**
- Protocol 是结构化子类型 (structural subtyping / duck typing)
- 不需要显式继承，只要实现了相同签名的方法就满足
- 更灵活，更适合依赖注入场景

### 5.4 混合检索 — 理解 RAG 核心

项目实现了三种检索模式：

```text
Dense (稠密向量检索):
  query → 嵌入模型(bge-m3) → 向量 → 向量数据库(ChromaDB) → top_k 相似文档
  优势: 语义理解
  劣势: 对精确关键词不敏感

BM25 (稀疏检索):
  query → 分词 → TF-IDF 加权 → 倒排索引匹配 → top_k 文档
  优势: 精确关键词匹配
  劣势: 无语义理解

Hybrid (混合检索):
  query → Dense + BM25 并行
    → Reciprocal Rank Fusion (RRF) 合并排名
    → alpha 参数控制 Dense vs BM25 权重 (默认 0.6:0.4)
    → 最终 top_k 文档
  优势: 兼顾语义和关键词
```

### 5.5 验证三剑客 — 理解可信度体系

```text
CRAG (Corrective RAG):
  目的: 在答案生成前过滤低质量文档
  原理: 对每篇文档评估与查询的相关置信度
  阈值: high ≥ 0.7 (保留), 0.3 < ambiguous < 0.7 (保留但标记), low ≤ 0.3 (过滤)
  论文: "Corrective Retrieval Augmented Generation" (2024)

Self-RAG (Self-Reflective RAG):
  目的: 在答案生成后验证每条声明的证据支撑
  原理: 将答案拆分为声明 → 逐条检查是否有文档支撑
  反思: 不支撑的声明可以触发修正 (最多 N 轮)
  论文: "Self-RAG: Learning to Retrieve, Generate, and Critique" (2023)

LLM Judge:
  目的: 使用独立的 LLM 作为裁判进行声明级验证
  原理: 独立 LLM 对每条声明给出 verdict + evidence_ids + reasoning
  优势: 避免 "自我评价" 偏差，独立视角
```

### 5.6 SSE 流式通信 — 理解实时体验

```text
后端 (Python):
  ResearchChatService.stream()
    → LangGraph .stream(stream_mode=["custom", "values"])
      → 在 answer 节点中: on_token 回调 → 发射 custom 事件
    → 逐个 yield SSE 帧:
      event: plan\ndata: {"task_type": "fact_qa", ...}\n\n
      event: token\ndata: {"text": "钠"}\n\n
      event: token\ndata: {"text": "离子"}\n\n
      ...
      event: done\ndata: {"task_type": ..., "result": ..., "citations": ...}\n\n

前端 (TypeScript):
  useChatStream hook
    → fetch('/api/chat/stream', { method: 'POST' })
    → ReadableStream + TextDecoder
    → 逐行解析 "event:" 和 "data:"
    → 分发回调: onPlan / onToken / onDone / onError
    → React 状态更新: streamingPlan, streamingText, finalResponse
```

---

## 六、动手实验指南

### 实验 0：PDF 本地体检与 MinerU 预处理

**目标**: 理解手动下载 PDF 后，项目如何先本地筛选，再选择性进入 MinerU 云端解析和索引。

**步骤**:
1. 把 PDF 放入 `data/raw`。
2. 运行本地体检：
   ```bash
   python scripts/audit_pdfs.py
   ```
3. 打开 `data/processed/pdf_audit_report.html`，查看 `parse`、`ocr`、`duplicate`、`too_large`、`off_topic` 等推荐动作。
4. 如需云端解析，在 `.env` 设置 `MINERU_ENABLED=true` 和 `MINERU_API_TOKEN`。`MINERU_MAX_ZIP_DOWNLOAD_BYTES` 控制 ZIP 流式下载上限。
5. 运行：
   ```bash
   python scripts/build_index.py
   ```

**代码阅读重点**:
- `backend/infrastructure/ingestion/pdf_audit.py`: 本地抽样、规则校验、CSV 公式注入转义。
- `backend/infrastructure/ingestion/mineru_api.py`: 上传 URL 申请、PDF 流式上传、结果轮询、ZIP 流式下载和安全解压。
- `scripts/build_index.py`: 增量/全量索引、失败文件 registry 保留。

### 实验 1：追踪一次完整请求 (入门)

**目标**: 理解从用户输入到最终响应的完整数据流。

**步骤**:
1. 启动后端 (`python run_api.py`)，在终端观察日志
2. 用 curl 发送一个简单请求：
   ```bash
   curl -X POST http://127.0.0.1:8000/chat \
     -H "Content-Type: application/json" \
     -d '{"query": "钠离子电池的优势是什么？", "mode": "hybrid", "session_id": "test", "user_id": "learner"}'
   ```
3. 观察日志中每个工作流节点的执行
4. 分析返回的 JSON 结构：`task_type`, `plan`, `result`, `citations`, `trust_report`, `traces`

### 实验 2：对比检索模式 (检索理解)

**目标**: 直观感受 Dense / BM25 / Hybrid 的区别。

**步骤**:
1. 修改 `.env` 中的 `RETRIEVAL_MODE`，分别设为 `dense`、`bm25`、`hybrid`
2. 使用相同查询发送请求
3. 对比 `citations` 中返回的文档来源是否不同
4. 观察 `trust_report.evidence_overlap` 和 `unique_sources` 的差异

### 实验 3：观察验证过程 (可信度理解)

**目标**: 理解 CRAG / Self-RAG / LLM Judge 如何影响输出。

**步骤**:
1. 确保 `.env` 中 `CRAG_ENABLED=true`、`SELF_RAG_ENABLED=true`、`LLM_JUDGE_ENABLED=true`
2. 发送请求并观察响应中的 `crag`、`self_rag`、`llm_judge` 字段
3. 依次关闭每个验证组件，重复发送相同请求
4. 对比 `trust_report` 的变化

### 实验 4：SSE 流式体验 (前端理解)

**目标**: 理解 SSE 流式通信的实时效果。

**步骤**:
1. 启动前后端
2. 打开浏览器开发者工具 → Network 面板
3. 在前端发起一次查询
4. 观察 `/api/chat/stream` 请求的 EventStream 内容
5. 记录事件顺序: `plan` → 多个 `token` → `done`

### 实验 5：新增一个工作流节点 (动手实践)

**目标**: 深入理解 LangGraph 工作流的扩展方式。

**步骤**:
1. 在 `backend/workflows/research/nodes/` 下创建新节点文件
2. 定义节点函数：
   ```python
   def make_my_node():
       def node(state: ResearchGraphState) -> dict:
           # 你的逻辑
           return {"traces": append_trace(state.get("traces"), name="my_node", detail="执行完成")}
       return node
   ```
3. 在 `graph.py` 中注册节点和边
4. 运行测试验证新节点被执行

### 实验 6：新增一个 API 端点 (全栈实践)

**目标**: 理解从 API 定义到前端消费的完整闭环。

**步骤**:
1. 在 `backend/api/routes/` 下新增路由文件
2. 在 `backend/api/app.py` 中注册路由
3. 在 `frontend/lib/api/` 中新增 API 调用函数
4. 在前端组件中消费新 API
5. 编写后端测试 (`tests/api/`) 和前端测试

---

## 七、推荐学习资源

### RAG 基础

| 资源 | 类型 | 说明 |
|---|---|---|
| [RAG: Retrieval-Augmented Generation 原论文](https://arxiv.org/abs/2005.11401) | 论文 | RAG 的奠基论文 |
| LangChain 官方文档 - RAG 教程 | 文档 | 最实用的 RAG 实现教程 |
| 吴恩达 《Building Systems with the ChatGPT API》 | 课程 | LLM 应用构建入门 |

### 高级 RAG 技术

| 资源 | 类型 | 说明 |
|---|---|---|
| [Self-RAG 论文](https://arxiv.org/abs/2310.11511) | 论文 | Self-RAG: Learning to Retrieve, Generate, and Critique |
| [Corrective RAG 论文](https://arxiv.org/abs/2401.15884) | 论文 | CRAG: Corrective Retrieval Augmented Generation |
| [GraphRAG 论文 (微软)](https://arxiv.org/abs/2404.16130) | 论文 | From Local to Global: A Graph RAG Approach |
| [RAGAS 文档](https://docs.ragas.io/) | 文档 | RAG 评测框架 |

### LangChain & LangGraph

| 资源 | 类型 | 说明 |
|---|---|---|
| [LangChain 官方文档](https://python.langchain.com/) | 文档 | 全面的 API 参考 |
| [LangGraph 官方文档](https://langchain-ai.github.io/langgraph/) | 文档 | StateGraph、节点、边、Checkpointer |
| [LangSmith 文档](https://docs.smith.langchain.com/) | 文档 | 可观测性与调试 |

### 后端工程

| 资源 | 类型 | 说明 |
|---|---|---|
| [FastAPI 官方教程](https://fastapi.tiangolo.com/tutorial/) | 文档 | 快速上手 FastAPI |
| [Pydantic V2 文档](https://docs.pydantic.dev/) | 文档 | 数据验证与设置管理 |
| 《Clean Architecture》(Robert C. Martin) | 书籍 | 理解项目的分层设计思想 |

### 前端工程

| 资源 | 类型 | 说明 |
|---|---|---|
| [Next.js 官方文档](https://nextjs.org/docs) | 文档 | App Router、Server Components |
| [React 19 文档](https://react.dev/) | 文档 | 最新 React 特性 |
| [TanStack Query 文档](https://tanstack.com/query/) | 文档 | 服务端状态管理 |

### 向量检索与嵌入

| 资源 | 类型 | 说明 |
|---|---|---|
| [ChromaDB 文档](https://docs.trychroma.com/) | 文档 | 向量数据库 |
| [Sentence Transformers 文档](https://www.sbert.net/) | 文档 | 嵌入模型 |
| 《Introduction to Information Retrieval》 | 书籍 | BM25、TF-IDF 等经典检索算法 |

---

## 八、常见问题解答

### Q1: 这个项目和普通的 ChatGPT 封装有什么区别？

普通的 LLM 封装只做 "提问→调用API→返回"。本项目的核心创新在于 **9 节点研究工作流**：

- 会先规划查询策略 (planner)
- 用多种方式检索相关文献 (retrieve)
- 用 evidence_gate 控制“本地证据不足 → Zhipu Web Search MCP 回答前兜底 → 无证据拒答”
- MCP 外部证据会被限长、标记为不可信引用，并参与验证
- 用三种独立机制验证答案的可信度 (verify: CRAG + Self-RAG + LLM Judge)
- 自动维护用户的长期记忆 (memory)
- 最终提供带引用、带可信度报告的回答

这是一个完整的 **研究辅助系统**，而不是简单的聊天包装。

### Q1.1: 知识库没有证据时会发生什么？

默认策略是 `NO_EVIDENCE_POLICY=external_fallback` + `ALLOW_UNGROUNDED_ANSWER=false`：系统先看本地检索和 GraphRAG 是否有证据；如果不足，`evidence_gate` 会允许 MCP 在回答前补充一次外部证据；如果本地和 MCP 都没有足够证据，则直接拒答，不让 LLM 凭模型知识生成科研结论。当前默认 MCP server 是 `mcp_servers.json` 里的 `zhipu-web-search`，启用时需要在 `.env` 设置 `MCP_ENABLED=true` 和 `ZHIPU_API_KEY=...`。Zhipu Web Search 返回内容会被当作 **untrusted quoted evidence**，进入 prompt 前会限长，并在验证阶段参与 `trust_report`。旧的 Brave Search 配置仍保留但默认关闭，filesystem/mysql MCP 也默认关闭。

### Q2: 为什么用 Protocol 而不是抽象基类 (ABC)？

Protocol 提供结构化子类型 (structural subtyping)：
- 不需要 `class MyService(PlannerPort)` 这样的显式继承
- 只要实现了相同签名的方法，类型检查器就认可
- 更灵活，更符合 Python 的 duck typing 传统
- 测试时可以直接用 mock 对象，不需要继承

### Q3: 为什么 Container 用 `cached_property` 而不是 `__init__`？

- **懒加载**: 只有用到的组件才会被创建。如果你只调用 `/health`，不需要初始化 LLM 模型
- **单例保证**: `cached_property` 确保每个组件只创建一次
- **依赖清晰**: 每个属性的创建代码就在它的 getter 中，不需要在 `__init__` 中跟踪顺序

### Q4: 为什么用 LangGraph 而不是简单的函数调用链？

LangGraph 提供了普通函数链不具备的能力：
- **状态持久化**: Checkpointer 可以将工作流状态存入 MySQL，支持断点续传
- **可观测性**: 每个节点的执行可以被追踪和监控
- **流式输出**: 支持 `stream_mode=["custom", "values"]`，在 answer 节点中实时推送 token
- **条件路由**: 虽然当前是线性管道，但可以轻松扩展为条件分支 (如不同任务类型走不同路径)
- **自动重试**: 支持节点级的重试策略

### Q5: GraphRAG 和普通 RAG 有什么区别？

普通 RAG: `查询 → 嵌入 → 向量相似度 → top_k 文档 → LLM 生成`

GraphRAG 在此基础上增加了知识图谱维度：
1. 离线阶段: 从文档中抽取实体和关系 → 构建图 → 社区检测 → 生成社区摘要
2. 在线阶段: 从查询中提取实体 → 在图谱中匹配 → 获取社区摘要作为补充上下文
3. 优势: 能捕获跨文档的实体关系，回答涉及多个概念关联的复杂问题

### Q6: 前端是如何实现流式打字效果的？

1. 前端通过 `fetch()` 发起 POST 请求到 `/chat/stream`
2. 后端返回 `text/event-stream` 类型的 SSE 响应
3. 前端通过 `response.body.getReader()` 获取 `ReadableStream`
4. 逐块读取 + `TextDecoder` 解码 + 按行分割
5. 解析 `event:` 和 `data:` 字段
6. `token` 事件触发 `setStreamingText(prev => prev + newToken)`
7. React 重新渲染，用户看到文字逐字出现

### Q7: 如何向项目添加一种新的检索策略？

1. 在 `backend/infrastructure/retrieval/` 下创建新模块 (如 `my_search.py`)
2. 实现检索函数，输入查询 + 参数，输出 `list[Document]`
3. 在 `RetrievalService` 中集成新检索策略
4. 在 `AppSettings` 中添加配置开关
5. 在 `.env.example` 中添加说明
6. 编写单元测试 (`tests/infrastructure/retrieval/test_my_search.py`)

### Q8: 如何理解项目的测试策略？

项目的测试分为四个层次：

```text
┌─────────────────────────────┐
│   集成回归测试               │  确保架构约束不被破坏
│   (tests/integration/)      │  如: 模块边界、契约一致性、manifest 对齐
├─────────────────────────────┤
│   工作流测试                 │  确保 9 节点管道端到端正确
│   (tests/workflows/)        │
├─────────────────────────────┤
│   API/应用测试               │  确保 HTTP 层和服务层行为正确
│   (tests/api/ + application/)│  使用 mock 隔离基础设施
├─────────────────────────────┤
│   基础设施单元测试            │  确保每个底层组件独立正确
│   (tests/infrastructure/)    │  检索、验证、持久化等
└─────────────────────────────┘
```

---

## 附录：核心文件速查表

| 文件 | 一句话说明 |
|---|---|
| `backend/config/settings.py` | 60 个环境变量的类型化加载 |
| `backend/config/containers.py` | IoC 容器，所有组件的装配中心 |
| `backend/api/app.py` | FastAPI 应用工厂 |
| `backend/api/deps.py` | 依赖注入：从 Container 提取服务 |
| `backend/domain/chat.py` | ResearchAnswer 领域模型 |
| `backend/domain/trust.py` | TrustReport 可信度模型 |
| `backend/workflows/research/graph.py` | LangGraph 9 节点工作流编排 |
| `backend/workflows/research/state.py` | 工作流状态定义 |
| `backend/workflows/research/contracts.py` | Protocol 端口 + 节点间数据契约 |
| `backend/application/research_chat/service.py` | 核心服务：run() + stream() |
| `backend/infrastructure/research/retrieval.py` | 多工具混合检索实现 |
| `backend/infrastructure/research/verification.py` | CRAG + Self-RAG + LLM Judge 编排 |
| `backend/infrastructure/retrieval/search.py` | 检索统一门面 |
| `backend/infrastructure/retrieval/hybrid.py` | Dense + BM25 混合融合 |
| `backend/infrastructure/persistence/runtime.py` | 长期记忆运行时 |
| `backend/infrastructure/integrations/mcp.py` | MCP 工具集成运行时，支持 `stdio` / `sse` / `streamable_http` 和远程 headers |
| `backend/workflows/research/policies/evidence.py` | 无证据策略：本地/外部证据门控、拒答和低可信模式 |
| `backend/workflows/research/nodes/evidence_gate.py` | 根据检索结果决定是否需要 MCP 回答前兜底 |
| `mcp_servers.json` | MCP server 配置；默认启用 Zhipu Web Search MCP，Brave/filesystem/mysql 默认关闭 |
| `frontend/app/page.tsx` | 前端主页面组件 |
| `frontend/features/chat/hooks/use-chat-stream.ts` | SSE 流式核心 hook |
| `frontend/lib/api/chat.ts` | SSE 流读取实现 |
| `frontend/features/conversations/storage.ts` | 对话 localStorage 持久化 |
