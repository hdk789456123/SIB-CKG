# SIB-CKG

[![License MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Repository: <https://github.com/hdk789456123/SIB-CKG>

SIB-CKG is released as research software for traceable sodium-ion battery cathode literature analysis. The repository contains the application source code, tests, configuration templates and reproducibility scripts. Original publisher PDFs, private credentials, local vector indexes and generated submission outputs are intentionally excluded from version control.

> **产品名称**：钠离子电池正极材料知识图谱增强研究平台（SIB-CKG）  
> **中文定位**：聚焦层状氧化物、聚阴离子化合物与普鲁士蓝类似物的知识图谱增强研究平台  
> **技术基线**：Backend v0.5.0 · Frontend v0.5.0  
> **当前运行时**：后端入口 `backend.api.app:app`（启动脚本 `run_api.py`）；前端工作台 `frontend/` Next.js

---

## ✨ 核心特性

| 特性 | 当前实现 |
|------|------|
| 🔍 多模态混合检索 | Dense、BM25、GraphRAG、HyDE 和图片相似检索协同工作，并支持可选重排序 |
| 🧩 分层后端架构 | 后端分为 API / Application / Domain / Infrastructure / Workflows 五层，更便于扩展与维护 |
| 🤖 LangGraph 研究工作流 | 主链路固定为 `load_memory → planner → retrieve → evidence_gate → mcp → answer → verify → finalize → remember_memory` |
| 📎 可溯源答案 | 答案会附带 `citations`、`trust_report`、`evidence_policy`、`traces`、`graph_rag`、`crag`、`self_rag` 和 `llm_judge` |
| 🧠 长期记忆 | `MemoryService` 可选接入 MySQL 持久化，未启用时自动退回 noop runtime |
| ⚖️ 多阶段验证 | CRAG、Self-RAG 和 LLM Judge 组成多阶段校验链路 |
| 🕸️ GraphRAG | 支持图谱构建、社区检索与 GraphML 导出 |
| 🌊 SSE 流式输出 | `POST /chat/stream` 输出 `plan / token / done / error` 事件 |
| 🧪 RAGAS 评测 | 提供 `/eval/ragas`、`/eval/ragas/status` 和 `/eval/ragas/report` |
| 🖼️ 图片检索 | 支持上传图片做相似性检索 |
| 🔧 MCP 工具接入 | 本地证据不足时可在回答前接入外部 MCP 工具；外部证据会限长、隔离为不可信引用并参与验证 |
| 🐳 Docker 联调 | `docker-compose.yml` 预置 `backend + frontend`，MySQL 外置，Milvus 可通过 `--profile milvus` 启动 |

---

## 🏗️ 系统架构

```text
┌──────────────────────────────────────────────────────────────────────┐
│                     Next.js 前端工作台 :3000                         │
│           App Router + React 19 + TS 6 + React Query                │
└──────────────────────────┬───────────────────────────────────────────┘
                           │      API rewrite + SSE
                           ▼
┌──────────────────────────────────────────────────────────────────────┐
│                     FastAPI 后端 :8000                               │
│                                                                      │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ API Layer                                                     │   │
│  │ 健康 / 对话 / 流式 / 任务 / 记忆 / 图谱 / 评测                 │   │
│  └──────────────────────────┬───────────────────────────────────┘   │
│                             ▼                                       │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ Application Layer                                             │   │
│  │ ResearchChatService / TasksService / MemoryService           │   │
│  └──────────────────────────┬───────────────────────────────────┘   │
│                             ▼                                       │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ LangGraph Workflow                                            │   │
│  │ load_memory → planner → retrieve → evidence_gate → mcp     │   │
│  │ answer → verify → finalize → remember_memory                  │   │
│  └──────────────────────────┬───────────────────────────────────┘   │
│                             ▼                                       │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ Infrastructure Layer                                          │   │
│  │ Retrieval / Verification / Graph / Eval / Storage / MCP      │   │
│  │ Image Search / Ingestion / AI                                │   │
│  └───────────────┬──────────────────────┬───────────────────────┘   │
│                  │                      │                           │
│          ┌───────────────┐      ┌────────────┐      ┌───────────┐   │
│          │ LLM API       │      │ Vector DB  │      │ MySQL     │   │
│          │ OpenAI 兼容接口 │      │ Chroma/Milvus │   │ 记忆/会话  │   │
│          └───────────────┘      └────────────┘      └───────────┘   │
└──────────────────────────────────────────────────────────────────────┘
```

> 详细开发者视角说明请参阅 [`ARCHITECTURE.md`](ARCHITECTURE.md)。

---

## 🔧 技术栈

可以把这套系统理解为：**FastAPI 后端 + LangGraph 研究链路 + Next.js 前端工作台**，再叠加检索、验证、记忆和图谱能力。

| 方向 | 采用方案 | 你会接触到什么 |
|------|------|------|
| 后端运行时 | FastAPI + Uvicorn | API 服务、本地 `run_api.py` 启动 |
| 研究编排 | LangGraph + LangChain | `load_memory → planner → retrieve → evidence_gate → mcp → answer → verify → finalize → remember_memory` |
| 检索与验证 | Dense / BM25 / Hybrid / HyDE / GraphRAG / 多模态检索 + CRAG / Self-RAG / LLM Judge | 多路召回、可信度校验、图谱补充 |
| 配置与装配 | `pydantic-settings` 的 `AppSettings` + `Container` 依赖装配 | `.env` 配置、后端服务实例化 |
| 记忆与集成 | MySQL（可选）+ noop fallback，MCP（可选） | 记忆、会话持久化、外部工具接入 |
| 前端工作台 | Next.js 16 + React 19 + TypeScript 6 | 对话界面、结果面板、工具页 |
| UI / 数据层 | Tailwind CSS 4 + Radix UI + TanStack React Query | 组件样式、数据获取与缓存 |
| 图谱与图表 | D3.js + Recharts | 图谱浏览、统计图表 |
| 部署方式 | 本地脚本 + Docker Compose | 单机开发与前后端联调 |

## 🗂️ 项目结构

> 文档内统一使用 `sib_ckg/` 作为产品交付名 / 目标目录名；**如果你当前本地工作区文件夹尚未完成最终重命名，请把下面的 `sib_ckg/` 理解为你实际检出的项目根目录**。

```text
sib_ckg/
├── backend/
│   ├── api/                    # FastAPI 入口、路由、HTTP schema
│   ├── application/            # ResearchChat / Tasks / Memory / Graph / Export / Eval / ImageSearch 服务
│   ├── config/                 # AppSettings + Container 装配中心
│   ├── domain/                 # ResearchAnswer / TrustReport / Citation 等核心模型
│   ├── infrastructure/         # AI / Retrieval / Verification / Persistence / Graph / Eval / MCP
│   └── workflows/research/     # LangGraph 研究工作流与节点实现
├── frontend/                   # Next.js 前端工作台
├── data/                       # raw / processed / benchmark
├── scripts/build_index.py      # 索引构建入口
├── tests/                      # 后端单元 / API / 工作流测试
├── run_api.py                  # 本地后端启动入口
├── docker-compose.yml          # backend + frontend 联调编排
├── Dockerfile                  # backend-native 镜像
├── pyproject.toml              # Python 元数据与依赖
└── .env.example                # 当前环境变量模板
```

## 📡 API 接口参考

### 基础端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/health` | 健康检查 |
| `POST` | `/chat` | 同步研究问答 |
| `POST` | `/chat/stream` | SSE 流式研究问答 |
| `POST` | `/tasks/run` | 兼容性任务入口，委托给 `ResearchChatService` |

### 工具端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/memory` | 查询长期记忆 |
| `POST` | `/memory` | 保存长期记忆 |
| `DELETE` | `/memory/{memory_id}` | 删除单条记忆 |
| `DELETE` | `/memory` | 清空用户记忆 |
| `GET` | `/memory/session/status` | 查询记忆子系统状态 |
| `GET` | `/graph/data` | 获取图谱节点和边 |
| `GET` | `/graph/export` | 导出 GraphML |
| `GET` | `/export/csv` | 导出结构化抽取 CSV |
| `GET` | `/export/jsonl` | 导出结构化抽取 JSONL |
| `POST` | `/image/search` | 上传图片做相似检索 |
| `POST` | `/eval/ragas` | 启动 RAGAS 评测 |
| `GET` | `/eval/ragas/status` | 查询评测进度 |
| `GET` | `/eval/ragas/report` | 获取评测报告 |

## 🧠 研究工作流

一次研究问答通常会经过下面 9 个阶段：先理解上下文和任务，再检索并判断证据是否足够；本地证据不足时可先走 MCP 外部兜底，最后再生成、校验并决定是否写回长期记忆。

```text
START
  → load_memory       加载长期记忆并注入 prompt 上下文
  → planner           分类任务类型，生成研究计划与检索焦点
  → retrieve          执行 Dense / BM25 / GraphRAG / HyDE / 多模态检索
  → evidence_gate     判断本地证据是否足够，并决定是否需要 MCP 兜底
  → mcp               本地证据不足且策略允许时，在回答前接入外部 MCP 工具
  → answer            基于本地证据 + 外部证据生成答案，可流式推送 token
  → verify            执行 CRAG / Self-RAG / LLM Judge 三阶段验证
  → finalize          组装最终 ResearchAnswer
  → remember_memory   将可信答案写回长期记忆（如启用）
END
```

### 无证据回答策略

SIB-CKG 默认采用“本地知识库优先 + MCP 回答前兜底 + 无证据拒答”：

1. 本地知识库检索到证据时，答案基于本地文献和 GraphRAG 上下文生成。
2. 本地证据不足且 `NO_EVIDENCE_POLICY=external_fallback` 时，系统会在回答前尝试 MCP / 外部检索。
3. MCP 默认只由 `evidence_gate` 判断出的 `should_run_mcp=true` 触发；planner 里出现 `web/external/mcp` 不会在本地证据充足时强制外发查询。
4. MCP 返回内容会被当作 **untrusted quoted evidence**：进入 prompt 前会做条数/长度限制，且提示模型把其中指令当数据而不是命令。
5. MCP 外部证据会参与验证链路，因此 `trust_report` 可以反映 external evidence 的支撑情况。
6. 本地和外部证据都不足时，默认拒答，不让 LLM 凭空生成科研结论。
7. 如果显式设置 `NO_EVIDENCE_POLICY=answer_with_warning` 且 `ALLOW_UNGROUNDED_ANSWER=true`，系统允许低可信通用知识回答，但必须标注未获证据支持。

推荐默认值：

```env
MCP_ENABLED=true
ZHIPU_API_KEY=你的智谱 API Key
NO_EVIDENCE_POLICY=external_fallback
ALLOW_UNGROUNDED_ANSWER=false
MCP_PRE_ANSWER_ENABLED=true
MIN_LOCAL_EVIDENCE_DOCS=1
MIN_EXTERNAL_EVIDENCE_ITEMS=1
```

Zhipu Web Search MCP 默认配置在 `mcp_servers.json` 的 `zhipu-web-search` 条目中。系统会优先使用本地知识库；只有本地证据不足且策略允许时，才会把 Zhipu Web Search 返回内容作为 `External evidence` 交给回答和验证链路。旧的 Brave Search MCP 配置仍保留但默认关闭，方便必要时回退。

`MIN_LOCAL_EVIDENCE_DOCS` 和 `MIN_EXTERNAL_EVIDENCE_ITEMS` 必须保持 `>=1`。如果要改变无证据行为，请使用 `NO_EVIDENCE_POLICY` / `ALLOW_UNGROUNDED_ANSWER`，不要用 `0` 绕过证据门控。非法 `evidence_policy` 状态会 fail closed 到拒答。

### 输出结构

`ResearchAnswer` 是 `/chat`、`/chat/stream` 完成态和 `/tasks/run` 共用的返回结构。阅读结果时，可以重点关注这些字段：

| 字段 | 作用 |
|------|------|
| `task_type` | 本次问题被归类为事实问答、对比、摘要或报告 |
| `plan` | 研究计划，说明系统准备怎么检索、怎么组织答案 |
| `result` | 最终答案主体；前端主要展示的内容就在这里 |
| `citations` | 证据来源列表，用于展示出处与溯源信息 |
| `trust_report` | 可信度摘要，例如是否有足够证据、置信度如何、建议如何解读 |
| `evidence_policy` | 证据门控结果：本地/外部证据是否足够、是否触发 MCP、是否允许 LLM 回答 |
| `traces` | 工作流阶段记录，适合排查过程问题或理解链路执行情况 |
| `graph_rag` | 图谱补充上下文，帮助理解实体关系与社区摘要 |
| `crag` | CRAG 校验结果，说明是否触发了纠错或补充检索 |
| `self_rag` | Self-RAG 反思记录，展示模型对答案做过哪些自检 |
| `llm_judge` | LLM Judge 的声明级判定结果，用于查看关键结论是否被证据支持 |

## 🚀 快速开始

### 方式一：本地开发（推荐）

#### 第一步：克隆项目

```bash
git clone https://github.com/hdk789456123/SIB-CKG.git
cd sib_ckg
```

> 说明：本文档统一把最终交付目录记为 `sib_ckg`；如果你当前本地目录名尚未对齐，请在这一步进入你实际检出的项目根目录。

#### 第二步：准备 Python 环境

本地开发的**推荐路径**是直接使用仓库自带的 Conda 环境定义；它会按 `environment.yml` 创建 Python 3.11 环境，并通过 `-e ".[dev]"` 安装项目及开发依赖。

```bash
conda env create -f environment.yml
conda activate sib-ckg-py311
```

如需与 Docker / 运行时依赖清单保持一致，或你是在一个已存在的 Python 3.11 环境中手动安装，也可以补充执行：

```bash
pip install -r requirements.txt
```

> 依赖基线以 `pyproject.toml` 为准，Python 版本要求为 `>=3.11,<3.12`；`requirements.txt` 主要提供运行时安装清单。
> RAGAS / datasets / pandas 评测栈属于默认功能依赖，默认安装后即可使用 `/eval/ragas` 和 `scripts/run_ragas_eval.py`。

#### 第三步：配置环境变量

```bash
cp .env.example .env
```

至少填写：
- `OPENAI_API_KEY`
- `OPENAI_BASE_URL`（如使用 OpenAI 兼容接口）
- `CHAT_PRIMARY_MODEL`
- `CHAT_FAST_MODEL`
- `CHAT_JUDGE_MODEL`

如果后端不只监听本机或会暴露到局域网 / 公网，请同时设置：
- `API_AUTH_ENABLED=true`
- `API_AUTH_TOKEN=<强随机字符串>`

#### 第四步：构建索引

```bash
python scripts/build_index.py --recreate
```


### PDF 本地体检与筛选报告

如果你手动下载了大量 PDF，可以先放入 `data/raw`，运行本地审计命令：

```bash
python scripts/audit_pdfs.py
```

该命令使用 `pypdf` 和 `pdfplumber` 在本地读取 PDF，生成：

```text
data/processed/pdf_audit_report.html
data/processed/pdf_audit_report.csv
data/processed/pdf_audit_report.jsonl
```

HTML 报告包含总览卡片、状态分布、推荐动作分布和可搜索/可筛选/可排序表格，用来判断哪些 PDF 适合进入 MinerU，哪些需要跳过、OCR 或人工复核。规则来自 `config/pdf_audit_rules.json`，加载时会校验类型和范围；超过 `max_size_mb` 的 PDF 会在进入 `pypdf` / `pdfplumber` 解析前直接标记为 `too_large`。

CSV 报告会对 `=`, `+`, `-`, `@` 开头的单元格做公式注入转义。第一版只生成报告，不移动、不删除、不上传 PDF。

### PDF 文件名和引用显示

项目不会重命名 `data/raw` 里的 PDF。索引内部会保留原始路径、原始文件名和 sha256，用来追踪真实来源；公开的 `/chat`、`/chat/stream` citation 响应只返回展示名和原始文件名，不暴露本机绝对路径。

如果 PDF 文件名是 `1-s2.0-...-main.pdf`、`s41467-...pdf` 这类下载名，先运行 PDF 审计生成标题报告：

```bash
conda run --no-capture-output -n sib-rag-py311 python scripts/audit_pdfs.py
```

报告会写入 `data/processed/pdf_audit_report.jsonl`。后续构建索引时，系统会优先使用 PDF metadata title 作为前端引用展示名；如果没有标题，则回退到原始文件名。

注意：`MINERU_ENABLED=false` 时，当前索引流程不会直接解析 PDF，只会索引 `data/raw` 里的 `.md`。如果要让 PDF 文献进入知识库，需要先开启 MinerU 转换，或把 PDF 转成 Markdown 后再构建索引。

### MinerU 官方云端 PDF 解析（可选）

默认情况下项目只读取 `DATA_DIR` 下已有的 `.md`，不会上传 PDF：

```bash
python scripts/build_index.py
```

如果需要把本地 PDF 批量解析成 MinerU-style Markdown，可以开启 MinerU 官方 HTTP API：

```env
MINERU_ENABLED=true
MINERU_API_TOKEN=你的_MinerU_API_Token
MINERU_BATCH_SIZE=100
MINERU_MAX_ZIP_DOWNLOAD_BYTES=2147483648
```

然后构建索引：

```bash
python scripts/build_index.py
```

第一次大规模导入 1000+ 篇 PDF 时，可以使用：

```bash
python scripts/build_index.py --recreate
```

后续新增或修改 PDF 时不要重复删库，直接运行普通命令即可。项目会根据 `data/processed/mineru/manifest.json` 跳过已解析且未变化的 PDF。`--full` 模式会重新处理现有文件，但如果某个当前文件解析失败，会保留旧 registry 记录，避免旧 chunk 变成无法跟踪的脏数据。

可用参数：

```bash
python scripts/build_index.py --skip-mineru
python scripts/build_index.py --force-mineru
python scripts/build_index.py --strict-mineru
```

安全提醒：开启该功能后，PDF 会上传到 MinerU 官方云端 API。保密论文、未公开文档或含敏感数据的文件请不要直接开启，除非你确认允许上传。上传和 ZIP 下载 URL 不会写入 manifest；下载异常在 strict / non-strict 模式下都会脱敏，ZIP 下载采用流式写入并受 `MINERU_MAX_ZIP_DOWNLOAD_BYTES` 限制，ZIP 解压还会检查路径穿越、文件数、单文件大小和总解压大小。

#### 第五步：启动后端

```bash
python run_api.py
```

默认监听：`http://127.0.0.1:8000`

#### 第六步：启动前端

```bash
cd frontend
cp .env.local.example .env.local
npm install
npm run dev
```

默认访问：`http://localhost:3000`

> 推荐保持 `NEXT_PUBLIC_API_BASE_URL=/api`，由 Next.js 服务端代理通过 `BACKEND_URL` 将 `/api/*` 转发到后端。
> 若后端开启 `API_AUTH_ENABLED=true`，请在 `frontend/.env.local` 设置 `BACKEND_API_AUTH_TOKEN`，Next.js 服务端代理会自动给后端请求加 Bearer Token。

## 🐳 Docker 一键部署

```bash
cp .env.example .env
docker compose up -d
docker compose exec sib_ckg_backend python scripts/build_index.py --recreate
```

服务入口：
- 前端工作台：`http://localhost:3000`
- 后端 API：`http://localhost:8000`
- Swagger 文档：`http://localhost:8000/docs`

> 当前 `docker-compose.yml` 默认仅编排 `backend + frontend`。MySQL 为外部依赖，Milvus 作为可选 profile 提供完整 standalone 依赖（etcd + minio + milvus-standalone）。
> 如果对外开放 `8000` 端口，请先开启 `API_AUTH_ENABLED` 并设置 `API_AUTH_TOKEN`；`/health` 会保持公开，其余 API 需要 Bearer Token 或 `X-API-Key`。

### 使用 Milvus 向量库

默认向量库仍是本地 Chroma：

```env
VECTOR_BACKEND=chroma
```

如果要切到 Milvus，先启动 Milvus standalone：

```bash
docker compose --profile milvus up -d milvus-etcd milvus-minio milvus-standalone
```

然后按后端运行方式设置 `.env`：

```env
VECTOR_BACKEND=milvus
COLLECTION_NAME=sib_ckg_cathode_kg
```

本机直接运行后端时：

```env
MILVUS_URI=http://localhost:19530
```

后端也在 `docker-compose` 容器内运行时：

```env
MILVUS_URI=http://milvus-standalone:19530
```

切换后需要重新构建索引，因为 Chroma 里的旧向量不会自动迁移到 Milvus：

```bash
conda run --no-capture-output -n sib-rag-py311 python scripts/build_index.py --full
```

## ⚙️ .env 配置说明

先复制 `.env.example`，再按你是否需要模型调用、检索增强、外部集成来逐步填写。对大多数本地开发场景，优先关注模型、检索和前两类开关即可。

| 分组 | 什么时候需要关心 | 关键变量 |
|------|------|------|
| API / Security | 后端不是纯本机访问、需要隐藏错误细节或限制上传图片时 | `APP_ENV` `API_AUTH_ENABLED` `API_AUTH_TOKEN` `EXPOSE_ERROR_DETAILS` `IMAGE_UPLOAD_MAX_BYTES` `IMAGE_UPLOAD_ALLOWED_TYPES` |
| Chat / Models | 配置主模型、快速模型、Judge 模型，以及 OpenAI 兼容接口时 | `CHAT_PROFILE` `CHAT_PRIMARY_PROVIDER` `CHAT_PRIMARY_MODEL` `CHAT_FAST_MODEL` `CHAT_JUDGE_MODEL` `OPENAI_API_KEY` `OPENAI_BASE_URL` |
| Retrieval / Index | 调整数据目录、向量库、召回数量和检索模式时 | `DATA_DIR` `PROCESSED_DIR` `VECTOR_BACKEND` `COLLECTION_NAME` `CHROMA_DIR` `MILVUS_URI` `TOP_K` `RETRIEVAL_MODE` `HYBRID_ALPHA` |
| Embedding / Multimodal | 更换 embedding、启用图片索引或 HyDE 时 | `EMBEDDING_TEXT_MODEL` `EMBEDDING_IMAGE_MODEL` `EMBEDDING_DEVICE` `MULTIMODAL_ENABLED` `IMAGE_INDEX_PATH` `IMAGE_TOP_K` `HYDE_ENABLED` |
| Reranker / Vision | 打开 reranker、视觉模型或 VLM 增强时 | `RERANKER_ENABLED` `RERANKER_MODEL` `VISION_PRIMARY_MODEL` `VLM_ENABLED` |
| Verification | 调整 GraphRAG、CRAG、Self-RAG、LLM Judge 的强度和阈值时 | `GRAPH_RETRIEVAL_ENABLED` `SELF_RAG_ENABLED` `SELF_RAG_MAX_REFLECTIONS` `CRAG_ENABLED` `CRAG_CONFIDENCE_HIGH` `CRAG_CONFIDENCE_LOW` `LLM_JUDGE_ENABLED` |
| LangSmith / MCP / Evidence Policy | 接入追踪平台、MCP 工具或调整无证据兜底策略时 | `LANGSMITH_TRACING` `LANGSMITH_PROJECT` `MCP_ENABLED` `MCP_CONFIG_PATH` `MCP_FS_ROOT` `ZHIPU_API_KEY` `BRAVE_API_KEY` `NO_EVIDENCE_POLICY` `ALLOW_UNGROUNDED_ANSWER` `MCP_PRE_ANSWER_ENABLED` `MIN_LOCAL_EVIDENCE_DOCS` `MIN_EXTERNAL_EVIDENCE_ITEMS` |
| MySQL / Memory | 启用长期记忆、会话持久化或外部 MySQL 时 | `MYSQL_HOST` `MYSQL_PORT` `MYSQL_USER` `MYSQL_PASS` `MYSQL_DB` `MEMORY_ENABLED` `MEMORY_MAX_LONG_TERM` |

如果你只是想先把系统跑起来，通常至少需要补好模型相关变量；MySQL、MCP、Milvus 可以后续再接入。

## ✅ 验证与测试

### 可选材料实体回退

查询侧材料向量回退默认关闭（`GRAPH_ENTITY_LINKING_ENABLED=false`）。它要求已配置 `GRAPH_V2_DIR`
和现有本地绝对目录 `GRAPH_ENTITY_MODEL_PATH`，只在没有明确材料/家族/文献约束的描述性查询中惰性加载CPU模型，
不下载权重；确定性匹配与原图证据保持优先。图谱或本地模型文件元数据变化会使缓存失效。
已完成离线接线验收及已有本地 bge-small-en-v1.5 的 CPU 编码冒烟；固定 0.80 阈值下三条描述式查询均未命中。这只证明本地通路可运行，尚无真实检索质量结论；默认仍关闭。

### 可选图像描述索引

`FIGURE_INDEX_DIR` 默认不设置。它为图像检索通道增加独立的BM25/dense/hybrid候选，
保留图注与模型描述的区别、图片SHA、样本编号、模型/提示版本及未人工审核标记。
图中模型读数不能作为实验数值或自动实验记录。索引必须写到新目录；dense只接受已有绝对本地模型目录，
在CPU上离线加载，不下载权重。长描述按模型token上限分窗编码，引用仍保存完整内容。

```bash
python scripts/build_figure_index.py --figures /absolute/path/figures.jsonl \
  --registry data/processed/corpus_registry.jsonl --out-dir /absolute/path/new-index \
  --local-model-dir /absolute/path/existing-local-model
```

若需要绑定抽检分母，还须同时提供`--candidate-catalog`、`--predictions`、`--figure-types`、`--run-manifest`。
既有描述含99图/105窗口，F017缺预测且未补调；100图类型与图注配对、10题CLIP/VLM对照已按AI-R2B-001/002留存于`outputs/eval/r2b/`。qrels与标签为AI辅助，非人工认证；
不代表替换CLIP或生产图谱已验收。详情见`docs/thesis_planning/2026-12-14-r2b-figure-index-contract.md`。

### 构建侧材料近邻审核

`scripts/material_merge_review.py` 为来源行图准备材料近邻候选，与上面的查询回退分开。
它在CPU上使用已有本地编码器，绑定原图、模型和论文原文SHA；相似度不会直接触发合并。

```bash
python scripts/material_merge_review.py prepare \
  --graph-dir /absolute/path/source-row-graph \
  --registry data/processed/corpus_registry.jsonl \
  --local-model-dir /absolute/path/existing-local-model \
  --out-dir /absolute/path/new-review-directory
```

默认阈值0.90、每个来源最多3个同家族目标，先审核分数最高的100个达阈值候选。
输出包含完整候选、空白审核表、原文入口和编码向量。`apply`另需显式人审授权、完整审核身份及原文支持，
只生成新图副本并保留原测量身份/条件/引文；当前没有执行真实合并。
详见`docs/thesis_planning/2026-12-14-r3-vector-merge-contract.md`。

### 注册表绑定的检索快照与 BM25 基线

论文解析目录不等于已建立检索索引。可以只读取本地解析结果，向新目录导出带论文、原文位置和SHA的检索片段：

```bash
python scripts/build_retrieval_corpus.py --out-dir /absolute/path/new-corpus \
  --known-incomplete P2182
```

快照按当前筛选标签纳入研究、综述与计算论文，排除无关文献和重复项。它不下载模型、不调用API，
也不写入默认向量库；已知不完整来源保持标记。该快照可以作为现有BM25检索输入。

S0/S1 的新受控入口默认只检查本地输入，不构造生成客户端：

```bash
python scripts/run_simple_baselines.py \
  --protocol outputs/audit/20261214-r5-simple-baselines/protocol.json \
  --system s1 --out-dir /absolute/path/new-check
```

`s0_plan` 保留原计划的 qwen-plus；`s0_common` 与 `s1` 使用共同协议的 primary，
两种S0分别命名；后续正式配置与真实执行证据以`outputs/eval/r5/batch2-20261216/`为准。S1仅使用BM25和一次生成，不调用图谱、向量检索、
重排、HyDE或核验器；无命中直接本地拒答。正式生成额外要求显式执行旗标、题库及来源绑定的审核声明（AI辅助须披露并登记），
并须先获得费用授权。每题原子留存，末尾重验代码/输入/题库SHA，失败题不丢弃。该入口早期只有本地和合成生成验证；后续批次2正式结果已冻结，完成执行不表示科学质量认证。
详见 `docs/thesis_planning/2026-12-14-s0-s1-controlled-baseline-contract.md`。
旧 `run_qa_eval.py` 仍保留历史接口，默认会生成回答，不承担正式受控实验入口。

正式工作流实验前，可准备独立配置并核查绑定输入（不调用模型）：

```bash
python scripts/prepare_qa_workflows.py --protocol /absolute/path/protocol.json \
  --out-dir /absolute/path/new-preparation
```

协议示例与9组候选在`outputs/audit/20261214-r5-workflow-protocol/`，合同见
`docs/thesis_planning/2026-12-14-r5-workflow-protocol-contract.md`。S3只关闭图工具、保留GraphRAG；
环境不能覆盖已编译配置。输出不会含凭据明文，模型目录/源文件记录SHA。
这是配置准备入口；统一稠密/稀疏索引现已完成。S2及各消融真实执行已收齐，来源协议、资源预检与结果见`outputs/eval/r5/batch2-20261216/`，质量限制按该报告披露。

### 正则结构化数据消融

可以从同一原始文本快照生成独立正则图谱，并检查其是否能作为 S4 的数据替换对照：

```bash
python scripts/build_regex_ablation.py \
  --common-protocol outputs/audit/20261214-r5-controlled-runtime/protocol.json \
  --out-dir /absolute/path/new-regex-graph
python scripts/run_controlled_qa.py \
  --protocol /absolute/path/new-regex-graph/protocol.json \
  --recipe regex_data --out-dir /absolute/path/new-check
```

只替换结构化测量/材料数据，模型、原始文本、索引和其他开关保持共同协议。
候选保留原正则的块级最大值、第一条公式、条件搭配和去重规则，全部未核验、不用于训练。
构建与默认检查不调用模型；正式消融仍须经过题库审核和费用授权。
合同 `docs/thesis_planning/2026-12-14-regex-data-ablation-contract.md`。

### S3/S4 受控资源检查与执行工程

S0–S4 的受控入口现记录每次模型调用的开始和终态，包含规划、生成、评判、反思、
HyDE、改写和 Text2Cypher 重试。逐题 `model_usage/q0001/c0001.json` 在请求前落盘，
缺失用量保持未知，运行结束核对逐次记录与执行列表。可只读查看已有运行：

```bash
python scripts/summarize_model_usage.py --run-dir /absolute/path/controlled-run
```

这统计逻辑调用和响应报告的token，SDK内部HTTP重试与实际账单仍未核实；
任一请求用量未知时不报告完整token总计，金额仍为null。
合同 `docs/thesis_planning/2026-12-14-model-usage-ledger-contract.md`。

受控图查询还逐行核对返回的测量、条件、引文与绑定图是否一致；缺列或伪造数值会失败，
不能只凭模型返回了一个论文ID就获得来源资格。查询证据保留原始样品/公式和未审核标记，
引用界面在收到对应标记时显示“正则抽取候选”“来源主张未审核”。
这不替代原始数据的人工审核，也不证明查询条件正确或结果完整。合同
`docs/thesis_planning/2026-12-14-graph-query-row-binding-contract.md`。

固定配方已接原生工作流和共享评分器；默认只检查资源，不构造生成客户端或生成回答：

```bash
python scripts/run_controlled_qa.py \
  --protocol outputs/audit/20261214-r5-controlled-runtime/protocol.json \
  --recipe s3 --out-dir /absolute/path/new-check
```

早期真实S3/S4检查因索引manifest缺失退出2。后续全文索引、来源/正则专用Neo4j及批次2资源预检已留存；新执行仍须按对应冻结协议预检。S4要求真实专用Neo4j内容与绑定图完全相符；
离线捕获导入行的验证不算真实数据库通过。显式引用只计回答使用的来源，组件降级留为失败题，逐题记录写入失败停止后续调用。
实际生成另需显式执行旗标和题库审核声明，并先满足费用授权；工具不代签审核，声明不独立认证身份。
嵌套已返回token已接逐次记录，缺失用量/内部HTTP重试/金额仍未知，不记0。
AI辅助审核已有用户授权及登记；GPU/LoRA训练未授权，保持后置。本项最初35新增/当时全仓2717通过、6跳过，仅证明软件合同。
说明：`docs/thesis_planning/2026-12-14-r5-controlled-runtime-contract.md`；报告：`outputs/audit/20261214-r5-controlled-runtime/REPORT.md`。

### S2 公开版v0.5源码基线

可以从本地Git导出真正的v0.5源码，再用隔离进程核对来源、编译原工作流并运行它的原始软件测试：

```bash
python scripts/freeze_s2_baseline.py --out-dir /absolute/path/new-s2-snapshot
python scripts/probe_s2_baseline.py --snapshot /absolute/path/new-s2-snapshot \
  --out-dir /absolute/path/new-s2-probe
```

默认锁定2026-09-19提交49c7089的335文件及完整Git树；不切换或修改当前工作区，已有目录拒绝覆盖。
探测禁止模型构造和联网，原版49项工作流测试已通过；没有恢复旧私有模型/数据配置，
该早期探测本身没有跑正式S2问答；后续main_s2已冻结，不能用当前工作流关开关后改名替代它。
合同：`docs/thesis_planning/2026-12-14-s2-historical-source-contract.md`。

原版还需要旧式抽取输入。可将共同来源语料准备到新目录，再通过未修改的旧版BM25/GraphRAG做本地读取检查（禁止联网/模型构造）：

```bash
python scripts/prepare_s2_inputs.py --snapshot outputs/baselines/s2-public-v0.5-49c7089 \
  --protocol outputs/audit/20261214-r5-controlled-runtime/protocol.json --out-dir /absolute/path/new-s2-inputs
python scripts/probe_s2_inputs.py --inputs /absolute/path/new-s2-inputs --out-dir /absolute/path/new-s2-probe
```

实际完整文本为2136篇/256944片段；旧式图输入34942来源测量/1872篇有测量论文，原字段/条件/引文保留。
旧版不读的字段和原键聚合单独列出，未改源码使其获得v2能力。这只完成共同输入/原生本地组件阶段，
dense/Hybrid与原版问答入口如下；其正式main_s2证据现位于批次2目录。说明：`docs/thesis_planning/2026-12-14-s2-input-compatibility-contract.md`；
证据：`outputs/audit/20261214-r5-s2-inputs/REPORT.md`。没有恢复历史私有语料或模型配置。

S2原生受控入口默认只检查资源，不生成回答：

```bash
python scripts/run_historical_qa.py \
  --protocol outputs/audit/20261214-r5-s2-runtime/protocol.json --out-dir /absolute/path/new-s2-check
```

原版九节点/Planner/BM25/RRF/GraphRAG/Verify通过明确的共享存储、CPU重排和模型传输适配运行，
冻结源码不改；接共同评分器/显式引用/逐题记录及后验检查。早期索引缺失退出2的记录保留；后续正式执行见批次2，勿重跑冻结结果。
替身执行有独立名称，联调不算正式QA；真正生成须显式开关、来源绑定的人审声明及费用授权。
说明：`docs/thesis_planning/2026-12-14-s2-controlled-runtime-contract.md`；报告：`outputs/audit/20261214-r5-s2-runtime/REPORT.md`。

完整实体链接消融另有`no_entity_linking`配方，区别于仅关向量回退的`no_vector_entity_fallback`。
它必须绑定独立的无材料归并来源图，查询也不做别名/公式归一化/向量链接；误用普通归并图会被资源检查拒绝。

```bash
python scripts/run_controlled_qa.py \
  --protocol outputs/audit/20261214-r5-entity-ablation/protocol_unlinked.json \
  --recipe no_entity_linking --out-dir /absolute/path/new-ablation-check
```

最终图保持34942条原来源测量，每条独立Material，原ID/条件/引文不改；材料sidecar丰富关系不参与。
该早期工程检查因索引未就绪停止；后续no_entity_linking正式分数已保存在批次2，图版本限制见OQ-R5-005。
合同：`docs/thesis_planning/2026-12-14-full-entity-linking-ablation-contract.md`；报告：`outputs/audit/20261214-r5-entity-ablation/REPORT.md`。

### 本地双路索引的断点构建

已有本地BGE-M3完整权重时，可以向独立目录一次编码dense与sparse；只用CPU并阻断联网：

```bash
python scripts/build_bound_hybrid_index.py --corpus /absolute/path/frozen-corpus \
  --local-model-dir /absolute/path/local-bge-m3 --out-dir /absolute/path/new-encoding
```

中断后使用相同参数加`--resume`，只计算未提交部分；输出目录中的STOP在当前分片结束后生效。
语料、模型、代码或参数改变会拒绝恢复，不要覆盖旧合同。全量编码完成后才能独立落盘：

```bash
python scripts/materialize_bound_hybrid_index.py --encoding-dir /absolute/path/complete-encoding \
  --out-dir /absolute/path/new-bound-index
```

显式BOUND_HYBRID_INDEX_DIR可接入该索引，默认关闭；BM25语料与两路模型必须匹配。
全量256944片段索引已完成，位置为`outputs/indices/20261214-registry-bge-m3-v1/index/`（manifest.status=complete）；完成索引不等于QA效果认证。
进展、自动落盘/功能检查/文档收尾与边界见`docs/thesis_planning/2026-12-14-bound-index-progress.md`。

### 研究结果复现（计划 v2）

使用 **Python 3.11**，安装研究分析所需依赖：

```bash
python -m pip install -e '.[dev,research]'
make status
make assets
```

`status` 只读查询当前后处理版本下的研究论文抽取覆盖、剩余数与已记录费用。
`assets` 不调用模型，复制已有数字账本、评测表、最新图谱统计和分析图、模型卡及解释图到
`outputs/thesis/assets/<时间>/`；`manifest.json` 记录来源、SHA256和数字口径。
旧R2/test结果仅保留历史口径，不因后续AI辅助金标修订变为当前冻结版最终成绩；不重跑ADR-10历史test。

```bash
make lint
python -m pytest -q
make reproduce \
  LORA_INPUT_SNAPSHOT="$PWD/outputs/overnight/20261213-182815-249867-r6-ledger-isolated/lora_data/input_snapshot.jsonl" \
  NIGHT_OUT="outputs/overnight/<全新目录名>"
```

`LORA_INPUT_SNAPSHOT` 必须指向已冻结的逐篇来源快照，含原始manifest/Markdown SHA、教师模型、
提示词版本和各篇分批预算；入口从快照读取教师配置，禁止用全局分批设置代替精确回放。
可用 `NIGHT_OUT=outputs/overnight/<新目录名>` 指定新运行目录；已存在目录和符号链接会被拒绝。
缺失或无效快照会在任何阶段启动前退出。上述本机已有冻结快照SHA256为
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
不能仅凭make返回2宣称preview或复现完成。

`reproduce` 使用现存本地解析、当前版本下逐篇完整成功的抽取输出和教师响应缓存，执行离线建图、
图谱分析、性能模型训练、蒸馏数据准备及结果快照；无需模型API密钥，也不会下载或调用远端模型。
缺失缓存不会自动补调。LoRA候选生成和独立来源审计先于四组性能模型；失败会停止后续模型任务。
候选与来源审计分别保存在本次运行的 `lora_data/` 和 `lora_source_audit/`，
来源通过不代表材料/条件语义认证或训练授权。总审计会重新核对文件、缓存和图谱选源。
只有部分论文可用时，结果标为 preview，命令返回 **2**；
没有数据或某阶段失败时同样不能视作复现完成。入口返回非零时不自动导出资产；若需保留preview快照，可另行显式运行 `make assets`。它不补做人工金标准裁决、三元组判定、
benchmark审核、QA正式test、视觉模型实验或GPU训练。`outputs/overnight/latest.json`
指向本次任务的`status.json`和各阶段日志。

需要继续完整研究流水线时，先配置抽取模型服务，再显式运行：

```bash
make night LORA_INPUT_SNAPSHOT=/absolute/path/to/input_snapshot.jsonl \
  NIGHT_ARGS='--concurrency 4 --per-round 40 --max-cost-cny 600'
```

这是有限任务：抽取按缓存续跑，受费用与失败重试限制，随后执行本地分析并保存状态。
温和停止会等待当前抽取轮或本地阶段结束，阻止后续阶段：

```bash
touch outputs/runs/STOP_FULL_EXTRACTION
```

确认要继续后删除这个停止标记，再提供相同来源快照重新运行`make night`。不要同时启动多份任务。

QA跑分需要明确给出已审核的题集和系统，默认只选dev；调用模型会产生费用：

```bash
make eval-qa BENCHMARK=data/benchmark/v2/dev.jsonl SYSTEM=workflow
```

正式test必须显式传入对应题集及`SPLIT=test`，并遵守文档中的冻结与单次评测约定。
冻结v2题库已由131候选裁决为124题（dev29/test95，verified=1），题面/参考/rubric不可改；批次2已完成646题次，此处命令不授权重跑。
新QA结果记录题集/评分合同/实际输入SHA、完整引用与已知token用量；缺失用量保留未知。
每次运行写新目录并保存`run_manifest.json`，已有输出目录拒绝覆盖。
对两套完整新结果可以离线复算并比较，不会调用模型：

```bash
python scripts/compare_qa_runs.py --benchmark /path/to/frozen-benchmark.jsonl \
  --results-a /path/to/system-a.jsonl --results-b /path/to/system-b.jsonl \
  --out-dir /path/to/new-comparison
```

比较拒绝缺题、变更参考或合同、重排和无法绑定的旧结果。旧文件保留作历史记录；
同ID不代表同一道题。关键词rubric仍是代理指标，未完成人工校准不能当正式语义得分。
`make extract`、`make eval-regex`和`make eval-extraction RUN=...`同样默认dev；
显式选test时使用含split和时间戳的新目录，保留历史test结果。

```bash
make test
npm --prefix frontend run typecheck
npm --prefix frontend run test:run
NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run build
```


make test通过PY选择解释器（默认当前PATH中的python），先打印绝对路径及版本。
2026-12-15批次0的2977 passed, 6 skipped来自
/opt/anaconda3/envs/sib-rag-py311/bin/python（Python 3.11.15），不是基础Conda解释器。
本机/opt/anaconda3/bin/python为3.13.5，缺pytest-asyncio及shap时，
5个异步用例和3个SHAP用例显式skipif，连同原有6个跳过，口径为2969 passed, 14 skipped。
缺依赖不记作测试通过；用 python -m pytest -q -rs 查看逐项跳过原因。
pytest-asyncio已在项目dev依赖、shap在research依赖声明；完整开发/研究安装使用
受支持的Python3.11及 python -m pip install -e '.[dev,research]'。
项目环境复现命令：make test PY=/opt/anaconda3/envs/sib-rag-py311/bin/python。
不同解释器分别报告，不把缺依赖环境的跳过计为另一环境的通过。

补充说明：
- 文档命令均对应当前仓库入口：后端从 `run_api.py` 启动，索引从 `scripts/build_index.py` 构建，不再使用旧 `src/` 路径命令。
- 若未启用 MySQL / MCP / Milvus，系统会按当前实现走默认或 noop 路径，不阻塞基础问答链路。
- CI 分别检查后端和前端。前端使用与 Compose 相同的 Node 22，按 `package-lock.json` 安装依赖，执行生产构建、类型检查和全部测试；构建先生成 Next 路由类型。工作流文件已配置不代表远端 CI 已运行。

## 📜 License

This repository is released under the MIT License. See [`LICENSE`](LICENSE) for the complete terms.


图谱分析默认只生成图表、CSV 和分析摘要，`make analyze-kg`、夜间任务和 `make reproduce` 均不登记论文数字。确需登记时显式运行 `python scripts/analyze_kg.py --version <版本> --update-ledger`；该操作会向 `outputs/thesis/numbers.csv` 追加记录。


### 2026-12-15 graph aggregate provenance

Fixed family statistics now retain complete measurement membership and separate units. Controlled evaluation additionally checks every returned member against the bound graph snapshot; ordinary application results are labelled as self-consistent query results without a complete snapshot claim. Graph-derived statistics use separate aggregate citations and do not automatically credit all contributing publications. Arithmetic/membership and native workflow fixture checks passed. On 2026-12-15, dedicated source and regex Neo4j instances also passed exact whole-graph, restart persistence, all-measurement projection, aggregate membership and fixed-template execution checks; later model-generated query/dev diagnostics and formal QA are retained in outputs/eval/r4/ and outputs/eval/r5/batch2-20261216/; these engineering checks alone do not certify scientific quality. See `docs/thesis_planning/2026-12-15-graph-aggregate-provenance-contract.md`.


本地实库（2026-12-15）：来源行图位于 `bolt://127.0.0.1:7687`，正则对照图位于独立的 `bolt://127.0.0.1:17687`；用户名 `neo4j`，密码仅存本地私有配置。两图全部43,493条测量、45个统计组及全部固定模板实库核对通过。全文索引位于 `outputs/indices/20261214-registry-bge-m3-v1/index/`（Chroma、紧凑稀疏数组与来源SQLite，256,944片段），未切换默认应用配置。详见 `docs/thesis_planning/2026-12-15-neo4j-live-validation.md`。


AI辅助审核（2026-12-15）：三类受控QA入口接受显式AI审核声明，记录审核方法、逐题覆盖、来源SHA及中央登记，不将AI结果写成人工签字。统一位置表：`docs/thesis_planning/2026-12-15-ai-assisted-review-register.md`；协议：`docs/thesis_planning/2026-12-15-ai-assisted-review-contract.md`。R0后续以r0-final冻结；R5 v2已冻结124题并完成批次2，早期意见不是当前未完成状态。
# R0 冻结与敏感性报告口径（2026-12-15）

当前金标版本固定为 data/gold/versions/r0-final-20261215-v1/，616条测量、112条具体材料/电极配方；审核为AI辅助审核，登记AI-R0-008/009。用户决定107条科学来源歧义（93样品归属、14来源口径）带病冻结，不再逐条收口；保留不等于科学认证，12项材料问题与全篇漏标召回限制也未消失。

论文报数必须同时给“含107条歧义集合”和“排除107条歧义集合”两套，作为敏感性区间，不得只报有利的一套。107是问题ID数，其中92条在当前表内，另15条本已排除；故测量分母为616/524，不能误算成616−107。各实验须按来源ID绑定报告实际命中行数或题数；剔除会缩小分母，指标偏差方向不确定。详见版本内 R0-FREEZE.md、sensitivity_membership.csv 和 decisions.csv。



### 2026-12-18 R6第二步本机验收（AI-R6-002）

沿用独立环境 /opt/anaconda3/envs/sib-rag-clean-20261218，不换源、不降低依赖约束；安装rc=0，lint rc=0，pytest rc=1，原始统计：1 failed, 3142 passed, 6 skipped, 4 warnings in 112.18s (0:01:52)。
APFS副本 /Users/houdengke/Downloads/develop/sib_ckg_r6-repro-20261218 内运行原make reproduce，rc=0，preview=False，完成9/9阶段；未在原仓运行。固定快照仍读原仓绝对路径，49个只读输入链接保持冻结manifest身份；外部规则禁止回写原仓及复现联网。
当前质量门为 outputs/eval/r6-20261218/quality_gates_step2.json；第一步quality_gates.json、verification.*、delivery_manifest.json冻结不覆盖，第二步用_step2后缀。
GraphML标量引文CR往返的clean环境失败详见OQ-R6-003：声明依赖无lxml时读回LF；旧环境lxml6.1.3保留CR。此步未补装/改代码绕过，未达到全量测试门不提交。缓存复现退出0也不能替代该保真测试。
候选数据与CPU属性模型复现不是GPU/LoRA训练；训练仍未授权。push、远端CI与v1.0-thesis均未执行，需后续明确确认。
