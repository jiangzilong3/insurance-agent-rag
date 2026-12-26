# 智盾 · 智能保险商城

面向保险销售场景的全栈示例项目：包含保险产品商城前端、基于 LangGraph 的智能保险顾问后端，以及本地可一键启动的 PostgreSQL / Milvus 基础设施。顾问后端结合 **RAG 条款检索** 与 **候选产品查询工具**，根据用户画像推荐保险方案并基于条款内容回答咨询。

## 项目结构

```text
.
├── agent-service/              # 后端：FastAPI + LangGraph + RAG
│   ├── app/
│   │   ├── agents/            # 意图路由、保险顾问 Agent、工具
│   │   ├── modules/           # 产品、会话、对话接口
│   │   ├── rag/               # 条款解析、切分、检索
│   │   ├── infra/             # 数据库、Checkpointer
│   │   └── scripts/           # RAG 知识库构建脚本
│   ├── data/raw/kb/           # 保险条款 PDF
│   ├── data/raw/rate_tables/  # 费率表 PDF
│   └── pyproject.toml
├── frontend/                   # 前端：React + Vite + Ant Design
│   └── src/
├── deploy/                     # 本地基础设施：Docker Compose + 初始化 SQL
│   ├── docker-compose.yml
│   ├── milvus/user.yaml
│   └── postgres/init/
└── README.md
```

## 技术栈

| 模块 | 技术 |
| --- | --- |
| 后端 | Python ≥ 3.14、FastAPI、LangGraph / LangChain、SQLAlchemy（asyncpg） |
| 模型能力 | 阿里云百炼 OpenAI 兼容接口（对话 / 条款 Markdown 优化）、MinerU（PDF 解析） |
| 检索 | Milvus 3.0（dense + sparse 混合检索、`gte-rerank-v2` 重排）、Ollama `qwen3-embedding:0.6b` |
| 存储 | PostgreSQL 16（业务表、会话、父块、LangGraph 对话状态）；MinIO / etcd（Milvus 依赖） |
| 前端 | React 18、TypeScript、Vite、Ant Design 5 |
| 部署 | Docker Compose、Nginx |

## 快速开始

### 1. 启动基础设施（PostgreSQL + Milvus）

```bash
cd deploy
docker compose up -d
```

首次启动时 PostgreSQL 会自动执行 `deploy/postgres/init/` 下的初始化脚本：创建保险业务表并写入 12 个示例产品，同时创建 `chat_threads`、`parent_chunks` 等表。

- PostgreSQL：`localhost:5432`（默认库 `insurance`，用户 `insurance`）
- Milvus：`localhost:19530`
- Attu（Milvus 可视化控制台）：`http://localhost:3000`
- MinIO 控制台：`http://localhost:9001`

> 敏感配置：`docker-compose.yml` 中密码默认值为占位符 `change-me`，可通过环境变量覆盖，例如在 `deploy` 目录创建 `.env`：
>
> ```dotenv
> POSTGRES_PASSWORD=change-me
> MINIO_ROOT_PASSWORD=change-me
> ```
>
> 请确保 `POSTGRES_PASSWORD` 与 `agent-service/.env` 中的 `DB_PASSWORD` 一致；`milvus/user.yaml` 中的 `apikey` 需要填入自己的阿里云百炼 API Key（用于 Milvus 服务端 rerank），切勿提交真实密钥。

### 2. 启动后端 agent-service

环境要求：Python ≥ 3.14、[uv](https://docs.astral.sh/uv/)、本地 Ollama（用于条款向量化）。

```bash
cd agent-service

# 复制配置并填写真实值
cp .env.example .env      # Windows cmd 使用: copy .env.example .env

# 安装依赖
uv sync

# 准备向量模型（Ollama）
ollama pull qwen3-embedding:0.6b

# 构建 RAG 知识库（解析条款 PDF → 优化 Markdown → 父/子块入库）
uv run python -m app.scripts.ingest_rag

# 启动服务
uv run uvicorn app.main:app --host 0.0.0.0 --port 8001
```

启动后：

- 接口文档：<http://127.0.0.1:8001/docs>
- 健康检查：<http://127.0.0.1:8001/health>

> `ingest_rag` 会对 `data/raw/kb/` 下每个产品的条款调用 MinerU 解析、大模型整理 Markdown，并分别写入 PostgreSQL（父块 `parent_chunks`）与 Milvus（子块，集合 `insurance_collection`），耗时较长。

### 3. 启动前端

环境要求：Node.js 20+。

```bash
cd frontend
npm ci
npm run dev
```

访问 <http://localhost:5173>。开发服务器会把 `/api` 代理到 `VITE_BACKEND_HOST:VITE_BACKEND_PORT`（默认 `127.0.0.1:8001`），可复制 `.env.example` 为 `.env.local` 修改。

也可以使用 `frontend/Dockerfile` 构建 Nginx 镜像，运行环境变量 `BACKEND_HOST`、`BACKEND_PORT` 控制反向代理目标：

```bash
docker build -t insurance-frontend ./frontend
docker run -d -p 5173:80 -e BACKEND_HOST=host.docker.internal -e BACKEND_PORT=8001 insurance-frontend
```

## 环境变量

后端配置位于 `agent-service/.env`（模板见 `agent-service/.env.example`）：

| 变量 | 说明 | 示例 |
| --- | --- | --- |
| `APP_NAME` / `APP_HOST` / `APP_PORT` | 应用名称、监听地址、端口 | `安心保` / `0.0.0.0` / `8001` |
| `APP_DEBUG` / `LOGGING_LEVEL` | 调试开关、日志级别 | `true` / `INFO` |
| `DB_HOST` / `DB_PORT` / `DB_NAME` / `DB_USER` / `DB_PASSWORD` | PostgreSQL 连接配置 | `localhost` / `5432` / `insurance` / `insurance` |
| `DASHSCOPE_API_KEY` | 阿里云百炼 API Key（必填） | `sk-...` |
| `DASHSCOPE_BASE_URL` | 百炼 OpenAI 兼容接口地址 | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| `CHAT_MODEL` / `RAG_OPTIMIZE_MODEL` | 对话模型 / 条款 Markdown 优化模型 | `qwen-plus` |
| `MINERU_TOKEN` | MinerU 文档解析 Token（必填） | — |
| `MILVUS_HOST` / `MILVUS_PORT` | Milvus 地址 | `localhost` / `19530` |

前端变量（`frontend/.env.local`）：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `VITE_BACKEND_HOST` | `127.0.0.1` | 开发代理的后端主机 |
| `VITE_BACKEND_PORT` | `8001` | 开发代理的后端端口 |

## 主要接口

除 `/health` 与产品查询外，会话和对话接口通过请求头 `x-user-id` 标识当前用户。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 存活探针 |
| GET | `/api/v1/products?category=` | 产品列表，`category` 可选 `medical`、`critical_illness`、`life`、`accident` |
| GET | `/api/v1/products/candidates` | 候选产品查询：`categories`（必填、可多个）、`premium_min`、`limit_per_category` |
| POST | `/api/v1/chat-threads` | 创建会话 |
| GET | `/api/v1/chat-threads` | 当前用户会话列表 |
| PATCH | `/api/v1/chat-threads/{thread_id}` | 重命名会话 |
| DELETE | `/api/v1/chat-threads/{thread_id}` | 删除会话 |
| GET | `/api/v1/chat-threads/{thread_id}/messages` | 查询会话历史消息 |
| POST | `/api/v1/chat` | 流式对话（SSE），请求体 `{ "thread_id": "<uuid>", "message": "..." }` |

## 智能顾问工作流

后端使用 LangGraph 编排对话（状态持久化在 PostgreSQL 的 LangGraph checkpointer 中）：

1. **意图识别**：先用规则处理简单寒暄，其余交给模型识别为 `recommendation_plan`、`claim`、`human_handoff`、`fallback`。
2. **保险推荐 / 条款问答**：进入保险顾问 Agent，可调用：
   - `query_candidate_products`：按险种、保费条件查询候选产品；
   - `query_product_clause`：在指定产品的条款中混合检索（Milvus dense + BM25、重排），并回查 PostgreSQL 父块获取完整上下文。
3. **占位工作流**：`claim`、`human_handoff`、`fallback` 当前返回固定提示，预留后续接入。

前端包含三个页面：

- **商城首页**：按险种筛选产品、查看产品信息；
- **智能顾问**：会话列表管理、SSE 流式对话、条款引用查看、方案确认卡片；
- **投保页**：投保流程骨架，依赖业务服务的计划相关接口（`/insurance-plans/...`，本仓库暂未包含该业务服务）。

> 当前登录为前端演示会话（`demo` 用户），尚未接入真实的登录与鉴权；后端直接信任 `x-user-id` 请求头。

## 安全与提交说明

- `.env`、`.env.*`、`.venv/`、`.idea/`、`node_modules/`、`dist/`、`*.tsbuildinfo` 等均已在 `.gitignore` 中忽略。
- 仓库中的 `deploy/milvus/user.yaml` 及 `deploy/docker-compose.yml` 密码均为占位符，使用前请按上文在本地填写，并避免将真实密钥再次提交到版本库。
- 生成/修改真实配置后，提交前可用 `git status` 与 `git diff` 确认没有误提交密钥或内网地址。
