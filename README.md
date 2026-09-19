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

```bash
python -m pytest tests -q
npm --prefix frontend run typecheck
npm --prefix frontend run test:run
```

补充说明：
- 文档命令均对应当前仓库入口：后端从 `run_api.py` 启动，索引从 `scripts/build_index.py` 构建，不再使用旧 `src/` 路径命令。
- 若未启用 MySQL / MCP / Milvus，系统会按当前实现走默认或 noop 路径，不阻塞基础问答链路。

## 📜 License

This repository is released under the MIT License. See [`LICENSE`](LICENSE) for the complete terms.
