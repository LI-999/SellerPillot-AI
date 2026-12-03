# SellerPilot AI — 系统架构设计文档（ARCHITECTURE）

| 文档属性 | 内容 |
| :--- | :--- |
| **对应文档** | [docs/PRD.md](./docs/PRD.md) / [SPEC.md](./SPEC.md) |
| **架构风格** | 前后端分离 + 分层业务服务 + 适配器模式 + 异步任务队列 + ReAct 式受控 Tool Agent |
| **部署形态** | Docker Compose 多容器一键编排 |

---

## 1. 整体系统拓扑

```mermaid
flowchart TB
    User["浏览器 (React + Ant Design + ECharts)"] -->|"HTTP / Fetch SSE"| Nginx["Frontend Nginx (:3000 -> :80)"]
    Nginx -->|"/api/* (proxy_buffering off)"| API["FastAPI Backend (:8000)"]
    API -->|"同步业务查询 / 持久化"| MySQL[("MySQL 8.0 (:3306)")]
    API -->|"Token 缓存 / 派发任务"| Redis[("Redis 7 (:6379)")]
    API -->|"LangGraph Tool Calling"| LLM["External LLM API (OpenAI Compatible)"]
    Redis -->|"Celery Broker"| Worker["Celery Worker"]
    Worker -->|"Adapter"| Mock["MockAmazonAdapter (60天确定性数据)"]
    Worker -->|"Adapter + Tenacity 429重试"| SPAPI["SpApiAmazonAdapter (LWA + SP-API)"]
    Worker -->|"幂等 Upsert"| MySQL
```

---

## 2. 仓库标准目录结构

```text
SellerPillot-AI/
├── docs/
│   └── PRD.md
├── SPEC.md
├── ARCHITECTURE.md
├── TASKS.md
├── AGENTS.md
├── README.md
├── .env.example
├── .gitignore
├── docker-compose.yml
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── database.py
│   │   │   ├── security.py
│   │   │   ├── deps.py
│   │   │   └── exceptions.py
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── store.py
│   │   │   ├── product.py
│   │   │   ├── order.py
│   │   │   ├── inventory.py
│   │   │   ├── sync_job.py
│   │   │   ├── replenishment.py
│   │   │   └── agent.py
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   ├── common.py
│   │   │   ├── auth.py
│   │   │   ├── store.py
│   │   │   ├── sync.py
│   │   │   ├── analytics.py
│   │   │   ├── product.py
│   │   │   ├── inventory.py
│   │   │   ├── replenishment.py
│   │   │   └── agent.py
│   │   ├── adapters/
│   │   │   ├── __init__.py
│   │   │   ├── base.py
│   │   │   ├── mock_provider.py
│   │   │   └── sp_api_adapter.py
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   ├── upsert.py
│   │   │   ├── store_service.py
│   │   │   ├── sync_service.py
│   │   │   ├── analytics_service.py
│   │   │   ├── inventory_service.py
│   │   │   ├── replenishment_engine.py
│   │   │   ├── replenishment_service.py
│   │   │   └── agent_service.py
│   │   ├── agent/
│   │   │   ├── __init__.py
│   │   │   ├── state.py
│   │   │   ├── prompts.py
│   │   │   ├── tools.py
│   │   │   └── graph.py
│   │   ├── tasks/
│   │   │   ├── __init__.py
│   │   │   ├── celery_app.py
│   │   │   └── sync_tasks.py
│   │   └── api/
│   │       ├── __init__.py
│   │       └── v1/
│   │           ├── __init__.py
│   │           ├── health.py
│   │           ├── auth.py
│   │           ├── stores.py
│   │           ├── sync.py
│   │           ├── analytics.py
│   │           ├── products.py
│   │           ├── inventory.py
│   │           ├── replenishment.py
│   │           └── agent.py
│   ├── scripts/
│   │   └── seed_demo.py
│   └── tests/
│       ├── conftest.py
│       ├── test_replenishment_engine.py
│       ├── test_inventory_risk.py
│       ├── test_analytics_service.py
│       ├── test_sync_idempotency.py
│       ├── test_api_endpoints.py
│       └── test_agent_tools.py
└── frontend/
    ├── Dockerfile
    ├── nginx.conf
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    ├── index.html
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── types/
        │   └── api.ts
        ├── api/
        │   ├── client.ts
        │   ├── auth.ts
        │   ├── stores.ts
        │   ├── sync.ts
        │   ├── analytics.ts
        │   ├── products.ts
        │   ├── inventory.ts
        │   ├── replenishment.ts
        │   └── agent.ts
        ├── components/
        │   ├── AppLayout.tsx
        │   ├── RiskBadge.tsx
        │   └── StatusBadge.tsx
        └── pages/
            ├── LoginPage.tsx
            ├── OverviewPage.tsx
            ├── ProductsPage.tsx
            ├── InventoryPage.tsx
            ├── ReplenishmentPage.tsx
            └── AgentPage.tsx
```

---

## 3. 后端分层架构与调用规则

后端严格遵循单向依赖原则，严禁跨层越权调用：

```text
API Routers (app/api/v1/*)
    │  职责：解析 HTTP 参数、鉴权依赖注入 AuthContext(store_id)、返回 ApiResponse
    ▼
Services (app/services/*)
    │  职责：实现业务统计、风险判定、补货编排、会话持久化；强制以 store_id 过滤
    ├──▶ Pure Engines (app/services/replenishment_engine.py)  [零 DB 依赖，纯函数]
    ├──▶ Adapters (app/adapters/*)                            [外部平台数据获取与标准化]
    └──▶ Models (app/models/*)                                [SQLAlchemy 2.0 ORM]

Agent Layer (app/agent/*)
    │  职责：LangGraph StateGraph、Tool Pydantic 校验、从 RunnableConfig 提取 store_id
    └──▶ 只允许调用 Services 层方法，严禁直接编写 SQL 或导入 ORM Session 拼查询
```

### 3.1 关键设计模式

1. **方言感知幂等 Upsert（`app/services/upsert.py`）**：
   * 生产环境对 MySQL 8 使用 `sqlalchemy.dialects.mysql.insert(...).on_duplicate_key_update(...)`。
   * 测试环境支持 SQLite 内存库（`sqlalchemy.dialects.sqlite.insert(...).on_conflict_do_update(...)`），实现秒级离线 `pytest` 验证。
2. **上下文强隔离（`AuthContext`）**：
   * `deps.get_current_context` 解析 Bearer JWT 提取 `username` 与绑定的 `store_id`，校验店铺存在。
   * 所有 Service 函数第一参数均为 `db: Session` 和 `store_id: int`（或显式传入），确保任何查询都无法遗漏店铺过滤条件。
3. **纯函数与业务编排解耦**：
   * 确定性补货算法位于 `replenishment_engine.py`，输入输出均为标准 Python/Pydantic 数据结构，无数据库连接，保证单测 100% 确定性；`replenishment_service.py` 负责查询近 30 天销量、库存并调用引擎写库。

---

## 4. LangGraph Agent 架构

### 4.1 Graph 状态与拓扑

```mermaid
stateDiagram-v2
    [*] --> agent_node
    agent_node --> tools_node : AIMessage 包含 tool_calls
    tools_node --> agent_node : 返回 ToolMessage 结果
    agent_node --> [*] : 无 tool_calls，生成最终回复
```

* **`AgentState`**：包含 `messages: Annotated[list[BaseMessage], add_messages]`。
* **运行时上下文注入**：
  * 调用 `graph.astream_events({"messages": history_plus_user}, config={"configurable": {"store_id": store_id, "db_session_factory": SessionLocal}}, version="v2")`。
  * 每个 `@tool` 通过 `config: RunnableConfig` 读取可信 `store_id`，**Pydantic Input Schema 中绝对不包含 `store_id` 字段**。
* **流式事件映射（`agent_service.py`）**：
  * `on_tool_start` → 输出 SSE `tool_start`
  * `on_tool_end` → 输出 SSE `tool_end`（记录摘要用于持久化到 `messages_json.tool_calls`）
  * `on_chat_model_stream`（仅当 `chunk.content` 非空且属于最终回复节点或非纯 tool_call chunk 时）→ 输出 SSE `token`
  * 流正常结束后，将用户消息、工具调用摘要与助手最终回复追加写入 `agent_conversation.messages_json`，再发送 SSE `done`。

---

## 5. 前端架构与 SSE 对接设计

* **状态与路由**：React Router v6 管理 6 个页面路由；受保护路由校验本地 `localStorage` 中的 JWT，遇 HTTP `401` 自动跳转 `/login`。
* **布局结构**：`AppLayout` 采用 Ant Design `Layout`（左侧固定菜单 + 顶部店铺名称 / 同步模式徽标（Mock vs SP-API）/ 手动同步按钮与退出登录）。
* **SSE 流式读取（`frontend/src/api/agent.ts`）**：
  * 由于原生 `EventSource` 不支持 `POST` Body 及自定义 `Authorization: Bearer ...` Header，统一使用 `fetch()` + `response.body.getReader()` + `TextDecoder` 按 `\n\n` 解析 SSE 事件块。
  * 在 `frontend/nginx.conf` 中针对 `/api/` 反向代理显式设置：
    ```nginx
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_buffering off;
    proxy_cache off;
    proxy_read_timeout 300s;
    ```
    确保 Docker 容器部署后 SSE 逐字实时到达前端，不被 Nginx 缓冲截留。

---

## 6. 关键架构决策记录（ADR）

| 编号 | 决策内容 | 备选方案 | 选择理由 |
| :--- | :--- | :--- | :--- |
| **ADR-01** | 使用 MySQL `agent_conversation.messages_json` 存储对话历史，LangGraph 保持无外部数据库 Checkpointer | 引入第三方非官方 MySQL Checkpointer 或增加独立 Postgres 实例 | 避免第三方 MySQL Checkpointer 异步驱动踩坑及额外维护一套 Postgres 增加容器复杂度，完全满足 8 张表设计且刷新页面可回显历史。 |
| **ADR-02** | `replenishment_engine.py` 采用纯 Python `Decimal` 确定性公式，禁止 LLM 算补货量 | 让 Agent 根据上下文估算补货量 | 跨境补货涉及资金与断货风险，必须 100% 可复现、可单元测试、可追溯快照。 |
| **ADR-03** | 同步 Upsert 封装方言适配层（MySQL + SQLite） | 仅硬编码 `mysql.insert` | 允许在无 MySQL 容器时离线运行完整 `pytest` 单元测试与 API 集成测试，提升 Codex Worker 验证效率。 |
| **ADR-04** | Windows 宿主机下 Celery 与 MySQL/Redis 统一容器化运行 | 宿主机原生启动 Celery prefork | 规避 Celery 5.x 在 Windows 下的进程池兼容性问题，保证 Docker Compose 一致性。 |
| **ADR-05** | SP-API 与 Mock 通过 `BaseAmazonAdapter` 彻底解耦 | 将 Mock 逻辑散落在业务 Service 中 | 保证 P0 演示全链路与未来真实 SP-API 接入共享同一套幂等入库、分析、风控与 Agent 链路。 |
