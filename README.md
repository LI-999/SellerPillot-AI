# SellerPilot AI · Amazon 跨境运营与 FBA 补货助手

> 把订单、商品与 FBA 库存同步进一个工作台，用**确定性补货引擎**给出可审计的补货建议，再让 AI 助手通过业务工具查询和解释数据。**补货数字永远由代码算，不由大模型估算。**

<p>
  <img alt="python" src="https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white">
  <img alt="api" src="https://img.shields.io/badge/API-FastAPI%20%2B%20SSE-009688?logo=fastapi&logoColor=white">
  <img alt="agent" src="https://img.shields.io/badge/Agent-LangGraph-1C3C3C">
  <img alt="frontend" src="https://img.shields.io/badge/Frontend-React%2018%20%2B%20TypeScript-3178C6?logo=react&logoColor=white">
  <img alt="infra" src="https://img.shields.io/badge/Infra-Docker%20Compose-2496ED?logo=docker&logoColor=white">
  <img alt="status" src="https://img.shields.io/badge/status-MVP%20%E5%AE%8C%E6%88%90-brightgreen">
</p>

## 项目简介

### 要解决的问题

单店铺 Amazon 卖家每天要面对三件事：

1. **数据散**：订单、商品、FBA 库存在不同报表里，销售额、销量、库存要手工汇总。
2. **补货靠经验**：采购周期、安全库存、在途库存、日均销量混在一起算，容易拍脑袋，也无法解释「为什么建议补 240 件」。
3. **AI 只会说不会算**：直接让大模型回答经营数据，很容易编造销售额或补货数量，且无法核对口径。

### 解决思路

把「同步 → 分析 → 预警 → 补货 → 问答」拆成一条可验证的链路：

```
Amazon 订单 / 商品 / FBA 库存
            │
            ▼
   Mock / SP-API 适配层
            │  Celery 异步同步 + 幂等 Upsert
            ▼
        MySQL 8  ───────────────┐
            │                   │
            ▼                   ▼
  经营分析 / 库存风险      LangGraph Agent
            │                   │  6 个业务工具（只读 / 试算）
            ▼                   ▼
  确定性补货引擎  ◀────────  Service 层
            │
            ▼
  React 工作台（总览 / 商品 / 库存 / 补货 / AI 助手）
```

核心不是「让大模型写一份运营报告」，而是：

- **计算与解释分离**：补货数量由纯函数计算，LLM 只负责调用工具和组织语言。
- **口径可审计**：每条补货建议都带 `calculation_snapshot`，能看到输入、中间值和公式。
- **店铺隔离不可绕过**：所有查询强制按 JWT 中的可信 `store_id` 过滤，Agent 工具参数里没有 `store_id`。

> MVP 边界：单店铺、Mock/SP-API 二选一、只读分析 + 补货建议。**不包含**多租户 RBAC、广告分析、利润核算、自动下单与 RAG 知识库。

## 系统架构

### 整体链路

```mermaid
flowchart LR
    Browser["React + Ant Design + ECharts"] --> Nginx["Nginx :80"]
    Nginx --> API["FastAPI :8000"]
    API --> MySQL[("MySQL 8.0")]
    API --> Redis[("Redis 7")]
    Redis --> Worker["Celery Worker"]
    Worker --> Adapter["Mock / SP-API Adapter"]
    Adapter --> MySQL
    API --> LLM["OpenAI Compatible LLM"]
```

### AI 助手调用环

```text
START ──▶ agent ──(无 tool_calls)──▶ END
            │  ▲
    tool_calls│  │ tools
            ▼  │
         ToolNode
            │
            ▼
    app/services/*  ◀── store_id 由 RunnableConfig 注入
```

Agent 只拿到 6 个受控工具，工具内部只调用 Service 层，不写 SQL、不直接查 ORM：

| 工具 | 用途 |
|---|---|
| `get_sales_summary` | 查询指定天数销售额与订单量 |
| `get_top_selling_skus` | 查询销量 Top N SKU |
| `get_inventory_summary` | 查询库存摘要与风险分布 |
| `get_low_stock_products` | 查询高/中风险 SKU |
| `calculate_replenishment` | 调用确定性引擎做补货试算 |
| `generate_replenishment_report` | 生成库存风险与补货建议报告数据 |

### 模块划分

| 模块 | 当前实现 | 说明 |
|---|---|---|
| **确定性补货引擎** | ✅ 完成 | 纯函数、无数据库依赖，输出计算快照 |
| **平台同步** | ✅ 完成 | Mock / SP-API 双适配器、Celery 异步任务、幂等 Upsert |
| **经营分析** | ✅ 完成 | 销售额、订单量、趋势、Top SKU，统一排除 `Canceled` |
| **库存风险** | ✅ 完成 | 三级风险 + `NO_RECENT_SALES` + `INSUFFICIENT_DATA` |
| **AI 运营助手** | ✅ 完成 | LangGraph + 6 工具 + SSE 流式输出 + 会话持久化 |
| **前端工作台** | ✅ 完成 | 登录、总览、商品、库存、补货、AI 助手六个页面 |
| **部署编排** | ✅ 完成 | Docker Compose 五服务、健康检查、首次启动自动迁移与种子数据 |

### 分层调用原则

- `api -> services -> models`：路由只做参数校验与鉴权，业务口径集中在 Service。
- `adapters` 隔离平台差异：Mock 与 SP-API 返回同一组 DTO，互不渗透。
- `agent/tools.py` 只能调用 `app/services/*`，禁止直接拼接 SQL。
- `replenishment_engine.py` 不依赖数据库，可被 API、Agent 与测试复用。

## 界面预览

> 以下截图来自本地 Docker 演示环境，数据为确定性 Mock 数据。

<p align="center">
  <img src="docs/screenshots/overview.jpg" alt="经营总览" width="480">
  <img src="docs/screenshots/inventory.jpg" alt="库存管理" width="480">
</p>
<p align="center">
  <img src="docs/screenshots/replenishment.jpg" alt="智能补货" width="480">
  <img src="docs/screenshots/agent.jpg" alt="AI 运营助手" width="480">
</p>

## 关键设计

### 1. 店铺隔离：可信上下文注入，而不是请求参数

所有业务查询都以 JWT 里的 `store_id` 为准。Agent 工具的 Pydantic `args_schema` **不允许出现 `store_id`**，运行期从 LangGraph `RunnableConfig` 注入：

```python
def get_runtime_context(config: RunnableConfig) -> tuple[int, Callable[[], Session]]:
    configurable = config.get("configurable") or {}
    store_id = configurable.get("store_id")
    if not isinstance(store_id, int) or store_id <= 0:
        raise ValueError("Missing valid store_id in LangGraph configurable runtime context")
    session_factory = configurable.get("db_session_factory") or SessionLocal
    return store_id, session_factory
```

这样即使模型被诱导输出 `store_id=2`，也无法跨店读取数据。

### 2. 金额与订单口径

- 数据库金额统一 `DECIMAL(12, 2)`，Python 侧统一 `decimal.Decimal`，**禁止 float 累加或乘法**。
- 销售额、订单量、趋势、Top SKU、30 天销量统一过滤：

```sql
order_status IN ('Shipped', 'Unshipped', 'PartiallyShipped')
```

`Canceled` 订单不计入任何经营指标。Mock 数据里专门放了一个带取消订单的边界 SKU 来守这条口径。

### 3. 确定性补货引擎

补货算法固定在 `backend/app/services/replenishment_engine.py`，严格按公式计算：

```text
daily_sales = (Decimal(sales_30d) / 30).quantize(Decimal("0.0001"), ROUND_HALF_UP)
target_stock = (exact_daily * (lead_time_days + safety_stock_days)).quantize(Decimal("0.01"), ROUND_HALF_UP)
recommended_qty = max(0, ceil(target_stock - fulfillable_qty - eligible_inbound_qty))
```

边界处理：

| 条件 | 结果 |
|---|---|
| `fulfillable_qty is None` | 不生成计划，`INSUFFICIENT_DATA` |
| `sales_30d <= 0` | 不生成自动建议，`NO_RECENT_SALES` |
| 在途库存 | 只抵扣采购周期内可到仓的部分 |
| 参数越界 | `lead_time_days` 限 1~180，`safety_stock_days` 限 0~90 |

每条计划保存完整 `calculation_snapshot`：公式、输入、日均销量、目标库存、原始缺口、建议数量。前端「查看计算依据」直接渲染这份快照，不需要二次计算。

### 4. 同步幂等

平台同步统一走 `services/upsert.py`，按数据库方言选择 MySQL `ON DUPLICATE KEY UPDATE` 或 SQLite `ON CONFLICT`，配合唯一约束实现幂等更新：

- 重复执行同步不会产生重复订单、商品或库存行。
- 实测：首次同步后 `18` 个商品、`945` 个订单；再次手动同步后行数保持不变。
- 同步任务由 Celery 执行，`sync_job` 记录状态、行数与错误信息，前端轮询展示。

### 5. SSE 协议与前端解析

后端严格输出：

```text
event: <type>
data: <json>

```

事件类型：`meta`、`tool_start`、`tool_end`、`token`、`done`、`error`。

前端不用 `EventSource`，而是 `fetch + ReadableStream`，以便携带 `Authorization` Header 并支持跨 chunk 分片缓冲；Nginx 显式配置 `proxy_buffering off;`，保证逐字流式输出。

### 6. 凭据与日志安全

- SP-API Refresh Token 使用 Fernet 加密后写入 `encrypted_refresh_token`，API 只返回 `has_sp_api_token: bool`。
- 日志过滤器会掩码 `Bearer`、`api_key`、`refresh_token`、`client_secret`、`password` 等字段。
- `.env` 被 Git 忽略，`.env.example` 只放占位符。

### 7. Mock 标识诚实

Mock 模式的数据在接口中始终返回 `sync_mode = "mock"`，页面顶部明确显示「演示数据 (Mock)」，不会伪装成真实 Amazon 数据。

## 快速开始

### 环境要求

- Docker Desktop + Docker Compose v2（推荐）
- 或本地运行：Python 3.11+、Node.js 20+、MySQL 8.0、Redis 7
- 可选：一个 OpenAI 兼容的模型服务（用于 AI 助手真实回答）

### 启动检查清单

1. Docker Desktop 已启动（执行 `docker info` 能看到 `Server Version`）。
2. 项目根目录已存在 `.env`（由 `.env.example` 复制）。
3. `JWT_SECRET_KEY` 与 `ENCRYPTION_KEY` 已替换为随机值。
4. `docker compose up -d --build` 退出码为 0。
5. `docker compose ps` 五个服务全部为 `healthy` 后，再打开前端地址。

### 一键启动

```bash
cp .env.example .env
# Windows PowerShell: Copy-Item .env.example .env
```

生成 JWT 密钥与 Fernet 密钥，填入 `.env`：

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

如需真实 AI 回答，再填写 `LLM_API_KEY`；不填也能启动，助手会返回友好的配置提示。

```bash
docker compose up -d --build
docker compose ps
```

首次启动后端会自动执行 `alembic upgrade head` 与 `python -m scripts.seed_demo`，前端打开即可看到完整的 60 天 Mock 数据。

| 服务 | 地址 |
|---|---|
| 前端工作台 | <http://localhost:3000> |
| 后端 API 文档 | <http://localhost:8000/docs> |
| 健康检查 | <http://localhost:8000/api/v1/health> |

> 若本机 `3000` 被 Windows 保留端口占用，可在 `.env` 设置 `FRONTEND_PORT=8080`，再执行 `docker compose up -d frontend`，通过实际端口访问。

### 常用命令

| 目的 | 命令 |
|---|---|
| 启动或重新构建 | `docker compose up -d --build` |
| 只启动现有镜像 | `docker compose up -d` |
| 查看五服务状态 | `docker compose ps` |
| 查看后端日志 | `docker compose logs -f backend` |
| 查看 Celery 日志 | `docker compose logs -f celery-worker` |
| 重启前端 | `docker compose restart frontend` |
| 停止服务（保留数据） | `docker compose down` |
| 停止并删除数据卷（谨慎） | `docker compose down -v` |

> `docker compose down -v` 会删除 MySQL 数据卷，演示数据需要重新执行种子初始化。

### 本地开发

```bash
# 后端
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m scripts.seed_demo
uvicorn app.main:app --reload --port 8000

# Celery（Windows 使用 solo pool）
celery -A app.tasks.celery_app worker --loglevel=info --pool=solo
```

```bash
# 前端
cd frontend
npm ci
npm run dev                    # http://localhost:5173
```

### 演示账号

| 项目 | 默认值 |
|---|---|
| 用户名 | `demo@sellerpilot.ai` |
| 密码 | `SellerPilot2026!` |
| 店铺 | `SellerPilot US Demo` |
| 同步模式 | `mock` |

Mock 数据固定随机种子 `20261203`，包含 18 个典型 SKU、连续 60 天订单，覆盖高风险、中风险、健康、无近期销量、库存缺失与取消订单边界。

## API

### 通用约定

- 前缀：`/api/v1`
- 鉴权：除 `/health` 与 `/auth/login` 外均需 `Authorization: Bearer <JWT>`
- 成功响应：`{"code": 0, "message": "ok", "data": ...}`
- 错误响应：`{"code": 4001, "message": "...", "detail": null}`

### 端点清单

| 模块 | 方法与路径 | 说明 |
|---|---|---|
| Health | `GET /health` | `{"status":"ok","db":"ok","redis":"ok"}` |
| Auth | `POST /auth/login` | 演示账号登录，返回 JWT |
| Auth | `GET /auth/me` | 当前用户与店铺模式 |
| Store | `GET /stores/current` | 店铺配置（脱敏） |
| Store | `PUT /stores/current` | 更新店铺、模式与 Refresh Token |
| Sync | `POST /sync/trigger` | 触发全量同步 |
| Sync | `GET /sync/jobs` | 同步任务分页列表 |
| Analytics | `GET /analytics/overview` | KPI 总览（`days` 或日期区间） |
| Analytics | `GET /analytics/trend` | 每日销售额/订单量趋势 |
| Analytics | `GET /analytics/top-skus` | 销量 Top N |
| Products | `GET /products` | 商品分页 + 窗口内销量/销售额 |
| Inventory | `GET /inventory` | 库存摘要 + 风险分页 |
| Replenish | `POST /replenishment/calculate` | 全店或单 SKU 补货计算 |
| Replenish | `GET /replenishment/plans` | 补货计划分页 + 汇总 |
| Replenish | `PATCH /replenishment/plans/{id}/status` | 确认 / 忽略 |
| Agent | `POST /agent/chat` | SSE 流式对话 |
| Agent | `GET /agent/conversations` | 历史会话列表 |
| Agent | `GET /agent/conversations/{uuid}` | 会话详情与工具摘要 |

登录并调用 Agent：

```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"demo@sellerpilot.ai","password":"SellerPilot2026!"}'

curl -N -X POST http://localhost:8000/api/v1/agent/chat \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"message":"最近 30 天销售额是多少？"}'
```

### SSE 事件

| 事件 | 触发时机 | 数据 |
|---|---|---|
| `meta` | 会话初始化完成 | `conversation_id` |
| `tool_start` | 开始调用业务工具 | `run_id`、`tool`、`input` |
| `tool_end` | 工具返回 | `tool`、`status`、`summary` |
| `token` | 模型逐字输出 | `content` |
| `done` | 本轮完成 | `conversation_id` |
| `error` | 会话或模型异常 | `message` |

## 配置项

密钥类配置从 `.env` 读取，`.env.example` 提供了全部占位符。

| 配置 | 默认值 | 说明 |
|---|---|---|
| `APP_PORT` | `8000` | 后端端口 |
| `FRONTEND_PORT` | `3000` | 前端映射端口 |
| `DATABASE_URL` | `mysql+pymysql://...@mysql:3306/sellerpilot` | 数据库连接 |
| `REDIS_URL` | `redis://redis:6379/0` | 缓存与 Celery |
| `JWT_SECRET_KEY` | 占位符 | JWT 签名密钥，生产必须替换 |
| `JWT_EXPIRE_MINUTES` | `1440` | Token 有效期 |
| `ENCRYPTION_KEY` | 占位符 | Fernet 密钥 |
| `DEMO_USERNAME` / `DEMO_PASSWORD` | 演示账号 | 登录凭据 |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | OpenAI 兼容接口 |
| `LLM_API_KEY` | 占位符 | 模型密钥；不填则助手返回配置提示 |
| `LLM_MODEL` | `gpt-4o-mini` | 模型名称 |
| `SP_API_CLIENT_ID` / `SP_API_CLIENT_SECRET` | 空 | SP-API LWA 凭据 |
| `SP_API_REDIRECT_URI` | 空 | LWA 回调地址 |
| `SP_API_SANDBOX` | `true` | 是否使用 SP-API 沙箱 |

### 切换到 SP-API 真实模式

1. 在 `.env` 中填写 `SP_API_CLIENT_ID`、`SP_API_CLIENT_SECRET`、`SP_API_REDIRECT_URI`。
2. 调用 `PUT /api/v1/stores/current`：

```json
{"sync_mode": "sp_api", "refresh_token": "<LWA Refresh Token>"}
```

3. 后端用 Fernet 加密保存 Refresh Token，接口只返回 `has_sp_api_token`。
4. 顶部标签从「演示数据 (Mock)」切换为「SP-API」；适配器已包含 LWA Token 缓存与 429 指数退避重试。
5. 不要把真实 Refresh Token、Client Secret 写入代码或提交进 Git。

## 数据库表

| 表 | 用途 |
|---|---|
| `amazon_store` | 店铺配置、同步模式、加密后的 SP-API Token |
| `amazon_product` | 商品目录（SKU / ASIN / 标题 / 价格 / 状态） |
| `amazon_order` | 订单头（状态、金额、购买时间） |
| `amazon_order_item` | 订单行（SKU、数量、单价） |
| `amazon_inventory` | FBA 可售、预留、在途与快照时间 |
| `replenishment_plan` | 补货计划、状态与 `calculation_snapshot` |
| `sync_job` | 同步任务状态、行数与错误信息 |
| `agent_conversation` | AI 会话与消息历史 |

## 目录结构

```text
SellerPillot-AI/
├── backend/
│   ├── app/
│   │   ├── adapters/          # base.py / mock_provider.py / sp_api_adapter.py
│   │   ├── agent/             # state / prompts / tools / graph
│   │   ├── api/v1/            # auth stores sync analytics products inventory replenishment agent health
│   │   ├── core/              # config database deps exceptions security
│   │   ├── models/            # 8 张核心表
│   │   ├── schemas/           # Pydantic v2 请求/响应模型
│   │   ├── services/          # 分析、库存、补货引擎、同步、Upsert、Agent
│   │   └── tasks/             # Celery 应用与异步任务
│   ├── alembic/               # 数据库迁移
│   ├── scripts/seed_demo.py   # Mock 演示数据初始化
│   ├── tests/                 # SQLite 离线测试
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/api/               # 鉴权、分析、商品、库存、补货、Agent SSE
│   ├── src/components/        # 布局、风险标签、状态标签
│   ├── src/pages/             # 登录、总览、商品、库存、补货、AI 助手
│   ├── Dockerfile
│   └── nginx.conf             # SPA 回退 + /api 反向代理 + proxy_buffering off
├── docs/PRD.md
├── SPEC.md                    # 表结构、计算口径、API 与 SSE 协议
├── ARCHITECTURE.md            # 分层、目录与 ADR
├── TASKS.md                   # TASK-001 ~ TASK-015
├── AGENTS.md                  # 工程协作与硬性约束
└── docker-compose.yml         # 五服务编排
```

### 文档导航

| 想了解 | 看哪份 |
|---|---|
| 项目是什么、怎么跑 | `README.md`（本文档） |
| 产品边界与验收定义 | `docs/PRD.md` |
| 表结构、公式、API/SSE 协议 | `SPEC.md` |
| 分层原则与架构决策 | `ARCHITECTURE.md` |
| 任务拆解与验收要求 | `TASKS.md` |
| 工程红线与协作规范 | `AGENTS.md` |

## 测试

```bash
# 本地后端：SQLite 内存库，不依赖 MySQL / Redis / 外网
cd backend
.venv\Scripts\python.exe -m pytest -q

# Docker 后端
docker compose exec -T backend pytest -q

# 前端
cd frontend
npx tsc --noEmit
npm test -- --run
npm run build
```

当前结果：后端 `42 passed`；前端 `tsc` 零报错、Vitest `3 passed`、生产构建成功。

测试覆盖：

- `test_schema_spec.py`：8 张表结构、金额精度、默认值与唯一约束。
- `test_mock_provider.py`：Mock 确定性、18 SKU、60 天订单与风险分布。
- `test_sync_idempotency.py`：重复同步不产生重复行。
- `test_analytics_service.py`：有效订单口径、趋势零填充、Top SKU。
- `test_inventory_risk.py`：三级风险、无近期销量、数据不足。
- `test_replenishment_engine.py`：公式、Decimal 精度、越界参数与跳过条件。
- `test_agent_tools.py`：6 个工具契约、`store_id` 不可伪造注入。
- `test_sp_api_adapter.py`：LWA Token 缓存、429 重试与错误映射。
- `test_api_endpoints.py` / `test_auth_store.py`：鉴权、CRUD、SSE 与会话持久化。

## 当前状态与路线图

| 阶段 | 内容 | 状态 |
|---|---|---|
| Day 1 / TASK-001 ~ 003 | 脚手架、8 张表与 Alembic、JWT / Fernet / 店铺 API | ✅ |
| Day 2 / TASK-004 ~ 006 | Mock / SP-API 适配、幂等 Upsert、Celery 同步 | ✅ |
| Day 3 / TASK-007 | 经营分析与商品列表 API | ✅ |
| Day 4 / TASK-008 ~ 009 | 库存风险、确定性补货引擎与计划管理 | ✅ |
| Day 5 / TASK-010 ~ 011 | LangGraph Agent、6 个工具、SSE 与会话持久化 | ✅ |
| Day 6 / TASK-012 ~ 014 | React 六个页面与前端联调 | ✅ |
| Day 7 / TASK-015 | Docker 五服务联调、DoD 验收与 README | ✅ |

已验证：

- Docker Compose 五个服务全部 `healthy`。
- 容器内 `pytest` 42 项通过；Nginx 代理登录、同步、健康检查通过。
- 重复同步后仍为 18 商品 / 945 订单，无重复记录。

后续规划：

- **真实模型冒烟**：配置 `LLM_API_KEY` 后跑一轮真实工具调用与 SSE 回答。
- **SP-API 生产联调**：使用真实卖家授权验证 LWA 刷新、限流与增量同步。
- **容器加固**：后端与 Celery 改为非 root 用户运行。
- **Mock 真实感**：订单按天做随机分布（保持 30 天合计不变），让趋势图更自然。
- **运维能力**：同步失败告警、任务重试面板与操作审计。

> 多店铺 / RBAC、广告分析、利润核算、自动下单与 RAG 知识库属于 MVP 之外，不在当前路线图内。

## 技术栈

| 类别 | 选型 |
|---|---|
| 后端 | Python 3.11+、FastAPI、Pydantic v2、SQLAlchemy 2.0、Alembic |
| Agent | LangGraph、LangChain Core、OpenAI 兼容接口 |
| 异步任务 | Celery、Redis |
| 数据库 | MySQL 8.0（测试使用 SQLite 内存库） |
| 前端 | React 18、TypeScript、Vite、Ant Design 5、ECharts、react-markdown |
| 部署 | Docker Compose、Nginx |
| 质量 | pytest、Vitest、TypeScript 严格模式 |

## 开发约定

- 主分支 `main` 保持可运行；功能开发走 `feat/*`，修复走 `fix/*`。
- 提交信息使用 Conventional Commits（`feat:` / `fix:` / `docs:` / `chore:`）。
- 金额一律 `Decimal` / `DECIMAL(12, 2)`，禁止 float 参与金额计算。
- 所有查询必须带可信 `store_id`；Agent 工具参数禁止出现 `store_id`。
- 新增计算逻辑必须补确定性测试；不允许跳过或伪造测试结果。
- 密钥一律放 `.env`，不入库；`.env.example` 只放占位符。
