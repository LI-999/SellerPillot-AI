# SellerPilot AI

面向 Amazon 跨境卖家的单店铺运营助手 MVP：同步订单、商品与 FBA 库存，提供经营分析、库存风险预警、确定性补货建议，以及带业务工具的 AI 运营助手。

> 当前版本已完成 `TASK-001` ～ `TASK-014`：后端 8 张核心表、Mock/SP-API 适配、分析与补货、LangGraph Agent 与 SSE 接口均已实现并通过测试；React 前端六个页面已联调可运行。本地 MySQL + Redis + FastAPI + Celery + Vite 全链路已实测通过；Docker Compose 五服务编排已就绪，首次启动会自动执行数据库迁移与 Mock 数据初始化。

## 核心能力

- **店铺与鉴权**：Demo 账号登录、JWT 鉴权、Fernet 加密保存 SP-API Refresh Token、日志敏感信息脱敏。
- **平台数据同步**：Mock / SP-API 双适配器、Celery 异步同步、方言感知幂等 Upsert。
- **经营分析**：销售额、订单量、趋势、SKU 销量 Top 10；统一排除 `Canceled` 订单。
- **库存风险**：可售天数、三级风险、`NO_RECENT_SALES`、`INSUFFICIENT_DATA`。
- **智能补货**：纯函数确定性算法、计算依据快照、确认/忽略状态流转。
- **AI 运营助手**：LangGraph 工具调用、SSE 流式输出、会话持久化；工具不直接查库，`store_id` 由可信上下文注入。

## 系统架构

```mermaid
flowchart LR
    Browser["React + Ant Design + ECharts"] --> Nginx["Nginx :3000"]
    Nginx --> API["FastAPI :8000"]
    API --> MySQL[("MySQL 8.0")]
    API --> Redis[("Redis 7")]
    API --> LLM["OpenAI Compatible LLM"]
    Redis --> Worker["Celery Worker"]
    Worker --> Adapter["Mock / SP-API Adapter"]
    Adapter --> MySQL
```

后端采用分层结构：`api -> services -> models`，平台差异由 `adapters` 隔离；补货算法位于 `services/replenishment_engine.py`，不依赖数据库，保证可复现。

## 技术栈

| 层级 | 技术 |
| :--- | :--- |
| 后端 | Python 3.11+、FastAPI、Pydantic v2、SQLAlchemy 2.0、Alembic |
| Agent | LangGraph、LangChain Core、OpenAI 兼容接口 |
| 异步任务 | Celery、Redis |
| 数据库 | MySQL 8.0 |
| 前端 | React 18、TypeScript、Vite、Ant Design 5、ECharts、react-markdown |
| 部署 | Docker Compose、Nginx |

## 目录结构

```text
SellerPillot-AI/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # REST 与 SSE 路由
│   │   ├── adapters/        # Mock / SP-API 适配器
│   │   ├── agent/           # LangGraph 图、工具与提示词
│   │   ├── core/            # 配置、数据库、安全、异常
│   │   ├── models/          # 8 张核心表 ORM
│   │   ├── schemas/         # Pydantic 请求/响应模型
│   │   ├── services/        # 业务编排与确定性算法
│   │   └── tasks/           # Celery 任务
│   ├── alembic/             # 数据库迁移
│   └── tests/               # SQLite 离线测试
├── docs/PRD.md
├── SPEC.md
├── ARCHITECTURE.md
├── TASKS.md
└── docker-compose.yml
```

## 快速开始

### 1. 准备环境变量

```bash
cp .env.example .env
```

生成 JWT 密钥与 Fernet 密钥：

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

将结果分别填入 `.env` 的 `JWT_SECRET_KEY` 与 `ENCRYPTION_KEY`，并填写 `LLM_API_KEY`。`.env` 已被 `.gitignore` 排除，禁止提交真实密钥。

### 2. 后端本地运行

```bash
cd backend
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

- API 文档：<http://localhost:8000/docs>
- 健康检查：<http://localhost:8000/api/v1/health>
- 本地未启动 MySQL/Redis 时，健康检查会返回 `503`；单元测试使用 SQLite 内存库，不依赖外部服务。

### 3. Docker Compose

`docker-compose.yml` 已编排 `mysql`、`redis`、`backend`、`celery-worker`、`frontend` 五个服务，并配置健康检查与依赖顺序。后端容器首次启动会自动执行 `alembic upgrade head` 与 `python -m scripts.seed_demo`，无需手动初始化数据：

```bash
docker compose config
docker compose up -d --build
```

启动完成后访问：

- 前端：<http://localhost:3000>
- 后端 API 文档：<http://localhost:8000/docs>
- 健康检查：<http://localhost:8000/api/v1/health>

> 首次构建需要从 Docker Hub 拉取 `python:3.11-slim`、`node:20-alpine`、`nginx:1.27-alpine`，请确保网络可访问镜像仓库。

> 若本机 `3000` 端口被 Windows 保留（可用 `netsh interface ipv4 show excludedportrange protocol=tcp` 确认），请在 `.env` 中设置 `FRONTEND_PORT=8080`，再执行 `docker compose up -d frontend`，并通过实际端口访问。

## 演示账号与 Mock 模式

| 项目 | 默认值 |
| :--- | :--- |
| 用户名 | `demo@sellerpilot.ai` |
| 密码 | `SellerPilot2026!` |
| 店铺 | `SellerPilot US Demo` |
| Seller ID | `MOCK-SELLER-US-001` |
| Marketplace | `ATVPDKIKX0DER` |
| 同步模式 | `mock` |

Mock 数据固定随机种子 `20261203`，包含 18 个典型 SKU、连续 60 天订单，覆盖高/中/低风险、无近期销量、库存缺失与取消订单边界。接口返回的 `sync_mode` 会明确标识 `mock`，不会伪装为真实平台数据。

### 切换到 SP-API 真实模式

1. 在 `.env` 中填写 `SP_API_CLIENT_ID`、`SP_API_CLIENT_SECRET`、`SP_API_REDIRECT_URI`，并按需设置 `SP_API_SANDBOX=true`。
2. 调用 `PUT /api/v1/stores/current`，提交 `{"sync_mode": "sp_api", "refresh_token": "<LWA Refresh Token>"}`。后端会用 Fernet 加密后写入 `encrypted_refresh_token`，接口只返回 `has_sp_api_token`。
3. 顶部模式标签会从「演示数据 (Mock)」切换为「SP-API」；SP-API 适配器已包含 LWA Token 缓存与 429 指数退避重试。
4. 不要把真实 Refresh Token、Client Secret 写入代码或提交到 Git。

### AI 助手示例提问

- 最近 30 天销售额是多少？
- 哪些 SKU 库存不足？
- 帮我生成一份库存风险与补货报告。
- 销量 Top 5 的商品是哪些？
- 如果采购周期改成 20 天，哪些 SKU 需要补货？

## 主要 API

前缀：`/api/v1`

| 模块 | 端点 |
| :--- | :--- |
| 鉴权 | `POST /auth/login`、`GET /auth/me` |
| 店铺 | `GET /stores/current`、`PUT /stores/current` |
| 同步 | `POST /sync/trigger`、`GET /sync/jobs` |
| 分析 | `GET /analytics/overview`、`/trend`、`/top-skus` |
| 商品 | `GET /products` |
| 库存 | `GET /inventory` |
| 补货 | `POST /replenishment/calculate`、`GET /replenishment/plans`、`PATCH /replenishment/plans/{id}/status` |
| Agent | `POST /agent/chat`（SSE）、`GET /agent/conversations`、`GET /agent/conversations/{uuid}` |

SSE 帧格式严格为 `event: <type>\ndata: <json>\n\n`，事件类型包括 `meta`、`tool_start`、`tool_end`、`token`、`done`、`error`。

## 测试

```bash
cd backend
.venv\Scripts\python.exe -m pytest -q
```

测试使用 SQLite 内存库，覆盖数据库结构、Mock 确定性、幂等同步、分析口径、库存风险、补货算法、Agent 工具与 API/SSE 流程。

```bash
cd frontend
npx tsc --noEmit
npm test -- --run
npm run build
```

前端测试覆盖 SSE 分片解析器；构建产物输出到 `frontend/dist`，由 Nginx 提供服务。

## 项目进度

- [x] TASK-001 项目脚手架与 Compose 编排
- [x] TASK-002 8 张核心表与 Alembic 迁移
- [x] TASK-003 JWT、Fernet、日志脱敏与店铺 API
- [x] TASK-004 AmazonAdapter 抽象与确定性 MockProvider
- [x] TASK-005 SP-API 适配器、LWA 缓存与指数退避重试
- [x] TASK-006 ~ TASK-011 后端功能（分析、库存、补货、Agent 工具、SSE 接口）
- [x] TASK-012 ~ TASK-014 前端页面（登录、总览、商品、库存、补货、AI 助手）
- [x] TASK-015 全链路 Docker 联调（五服务 `healthy`，容器内 `pytest` 42 项通过，Nginx 代理登录/同步/健康检查验证通过）

> AI 助手需要有效的 `LLM_API_KEY` 才能生成真实回答；未配置时接口会流式返回「AI 助手服务暂时不可用，请检查模型配置后重试」，不会编造经营数据。

详细需求、计算口径与验收标准见：

- [docs/PRD.md](docs/PRD.md)
- [SPEC.md](SPEC.md)
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [TASKS.md](TASKS.md)

## 安全说明

- 金额统一使用 `Decimal` / `DECIMAL(12, 2)`，禁止 `float` 累加。
- 所有查询强制按可信 `store_id` 隔离；Agent 工具参数不包含 `store_id`。
- `encrypted_refresh_token` 仅以 Fernet 密文存储，API 只返回 `has_sp_api_token`。
- 日志过滤器会掩码 `Bearer`、`api_key`、`refresh_token`、`client_secret`、`password` 等字段。
- 请勿提交 `.env`、真实 LLM Key、JWT 或 SP-API Secret。
