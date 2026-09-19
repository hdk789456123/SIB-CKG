# ── Stage 1: builder ────────────────────────────────────────
FROM python:3.11-slim AS builder

ARG PROJECT_DIR="/workspace/sib_ckg"

WORKDIR ${PROJECT_DIR}

# 安装系统依赖（EasyOCR / PyMuPDF 需要）
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# 仅复制稳定化后的 Python manifest，利用 Docker 层缓存
COPY requirements.txt pyproject.toml ./
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt

# ── Stage 2: runtime ────────────────────────────────────────
FROM python:3.11-slim

ARG PROJECT_DIR="/workspace/sib_ckg"

WORKDIR ${PROJECT_DIR}

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# 从 builder 复制已安装的包
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# 复制运行所需文件
COPY backend/ ./backend/
COPY scripts/ ./scripts/
COPY config/ ./config/
COPY run_api.py ./
COPY mcp_servers.json ./
COPY .env.example ./.env.example
COPY README.md ./
COPY ARCHITECTURE.md ./

# 把工作区根目录加入 Python 路径，兼容当前 backend 源码按工作区路径运行
ENV PYTHONPATH=/workspace
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["uvicorn", "backend.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
