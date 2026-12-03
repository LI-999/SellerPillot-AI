# SellerPilot AI — 任务拆解清单（TASKS）

| 文档属性 | 内容 |
| :--- | :--- |
| **协作模式** | Architect（设计/拆解/验收） + Codex Worker（按任务独立实现） |
| **基准文档** | [docs/PRD.md](./docs/PRD.md) · [SPEC.md](./SPEC.md) · [ARCHITECTURE.md](./ARCHITECTURE.md) |
| **任务总览** | 共 15 个独立可执行任务（`TASK-001` ～ `TASK-015`），严格按依赖顺序推进 |

> **Worker 执行约定**：每次只认领一个 `TASK-XXX`，严格在“涉及文件”范围内修改代码，完成后必须运行该任务指定的“测试要求”命令并将输出贴回给 Architect 验收。

---

## 阶段一：Day 1 — 基础设施、数据库与鉴权骨架

### TASK-001：项目脚手架、核心配置与 Docker Compose 编排

* **任务目标**：初始化仓库基础工程配置、FastAPI 应用入口、环境变量加载、统一异常处理与 `docker-compose.yml` 五服务编排。
* **涉及文件**：
  * 新增：`.gitignore`、`.env.example`、`docker-compose.yml`
  * 新增：`backend/Dockerfile`、`backend/requirements.txt`、`backend/pyproject.toml`
  * 新增：`backend/app/__init__.py`、`backend/app/main.py`
  * 新增：`backend/app/core/__init__.py`、`backend/app/core/config.py`、`backend/app/core/exceptions.py`
  * 新增：`backend/app/schemas/__init__.py`、`backend/app/schemas/common.py`
  * 新增：`backend/app/api/__init__.py`、`backend/app/api/v1/__init__.py`、`backend/app/api/v1/health.py`
* **技术实现方案**：
  1. `config.py` 使用 `pydantic-settings` 定义 `Settings`，完整映射 `SPEC.md` 第 2 节全部环境变量，提供 `cors_origin_list` 属性解析逗号分隔来源。
  2. `exceptions.py` 定义 `AppError(code, message, status_code, detail)` 基类及常用子类（`AuthError`、`NotFoundError`、`ValidationAppError`），在 `main.py` 注册全局异常处理器返回统一 `{"code", "message", "detail"}` JSON。
  3. `common.py` 定义通用响应模型 `ApiResponse[T]` 与分页模型 `PaginatedData[T]`。
  4. `health.py` 实现 `GET /api/v1/health`，探测 MySQL（`SELECT 1`）与 Redis（`PING`）连通性（允许在无 DB 单元测试时通过依赖覆写）。
  5. `docker-compose.yml` 定义 `mysql`（MySQL 8.0 + `healthcheck`）、`redis`（Redis 7 + `healthcheck`）、`backend`（等待 `mysql` 与 `redis` healthy）、`celery-worker`（同后端镜像运行 `celery -A app.tasks.celery_app worker --loglevel=info`）、`frontend`（依赖 `backend`）。
* **前置依赖**：无
* **验收标准**：
  * `Settings` 可从 `.env` 或进程环境变量正确解析所有配置，缺失必填密钥时给出清晰报错。
  * `docker compose config` 校验通过，无语法或循环依赖错误。
  * FastAPI 应用可导入并响应 `/api/v1/health` 与 `/docs` OpenAPI 页面。
* **测试要求**：
  * 运行 `docker compose config` 返回退出码 0。
  * 使用 `pytest` 或 Python 脚本导入 `app.main:app` 并通过 `TestClient` 校验全局异常处理与响应结构。

---

### TASK-002：SQLAlchemy 2.0 八张核心表建模与 Alembic 迁移

* **任务目标**：实现 `SPEC.md` 第 3 节定义的全部 8 张核心业务表的 ORM 模型、唯一约束、索引与 Alembic 初始迁移脚本，并搭建测试基础设施。
* **涉及文件**：
  * 新增：`backend/app/core/database.py`
  * 新增：`backend/app/models/__init__.py`、`backend/app/models/base.py`（TimestampMixin）
  * 新增：`backend/app/models/store.py`、`backend/app/models/product.py`、`backend/app/models/order.py`、`backend/app/models/inventory.py`、`backend/app/models/sync_job.py`、`backend/app/models/replenishment.py`、`backend/app/models/agent.py`
  * 新增：`backend/alembic.ini`、`backend/alembic/env.py`、`backend/alembic/versions/0001_initial_schema.py`
  * 新增：`backend/tests/__init__.py`、`backend/tests/conftest.py`
* **技术实现方案**：
  1. `database.py` 创建 SQLAlchemy 2.0 `create_engine`（`pool_pre_ping=True`）、`sessionmaker` 与 `DeclarativeBase`。
  2. `TimestampMixin` 统一维护 UTC `created_at` 与 `updated_at`（使用 `datetime.now(timezone.utc)` 默认工厂）。
  3. 严格按 `SPEC.md` 第 3.2 节定义所有列名、类型（金额 `Numeric(12, 2)`、日均销量 `Numeric(10, 4)`、`JSON` 字段）、外键及 `UniqueConstraint` / `Index`。
  4. `alembic/env.py` 从 `app.core.config.settings.DATABASE_URL` 读取连接串并导入 `app.models` 下全部模型元数据。
  5. `tests/conftest.py` 提供基于 SQLite 内存库的 `db_session` fixture（启用外键 `PRAGMA foreign_keys=ON`）与 FastAPI `client` fixture。
* **前置依赖**：`TASK-001`
* **验收标准**：
  * 8 张表名称、字段、约束与 `SPEC.md` 100% 一致。
  * `alembic upgrade head` 可在空 MySQL 8 库上一次性执行成功，所有约束和索引创建无误。
  * `conftest.py` 能在本地无 MySQL 条件下通过 `Base.metadata.create_all` 成功建表。
* **测试要求**：
  * 在测试库执行 `Base.metadata.create_all` 与表名检查测试，确认 8 张表全部注册且唯一键名符合规格。
  * 若本地有 Docker MySQL，运行 `alembic upgrade head` 验证退出码 0。

---

### TASK-003：安全加密、Demo JWT 鉴权与店铺管理 API

* **任务目标**：实现密码/Token 鉴权、Fernet 敏感凭据加密、日志脱敏 Filter、店铺上下文依赖注入及 `/auth/*`、`/stores/current` 接口。
* **涉及文件**：
  * 新增：`backend/app/core/security.py`、`backend/app/core/deps.py`
  * 新增：`backend/app/schemas/auth.py`、`backend/app/schemas/store.py`
  * 新增：`backend/app/services/__init__.py`、`backend/app/services/store_service.py`
  * 新增：`backend/app/api/v1/auth.py`、`backend/app/api/v1/stores.py`
  * 修改：`backend/app/api/v1/__init__.py`、`backend/app/main.py`
* **技术实现方案**：
  1. `security.py` 实现：`create_access_token` / `decode_access_token`（PyJWT HS256）、`encrypt_secret` / `decrypt_secret`（`cryptography.fernet.Fernet`）、以及 `SensitiveDataFilter(logging.Filter)` 脱敏 `Bearer ...`、`api_key`、`refresh_token` 等字段。
  2. `store_service.py` 提供 `get_or_create_default_store(db)`（初始化默认 Demo 店铺：`SellerPilot US Demo`、`MOCK-SELLER-US-001`、`ATVPDKIKX0DER`、`sync_mode='mock'`），以及店铺查询与更新方法。
  3. `deps.py` 提供 `AuthContext(username: str, store_id: int)` 与 `get_current_context` 依赖：解析 Bearer Token，校验店铺是否存在，未携带或无效 Token 返回 HTTP `401`。
  4. `auth.py` 实现 `POST /api/v1/auth/login`（校验 `DEMO_USERNAME` / `DEMO_PASSWORD`，自动确保默认店铺存在后签发带 `store_id` 的 JWT）与 `GET /api/v1/auth/me`。
  5. `stores.py` 实现 `GET /api/v1/stores/current` 与 `PUT /api/v1/stores/current`；返回模型 `StoreRead` **绝不包含** `encrypted_refresh_token` 原文，仅返回 `has_sp_api_token: bool`。
* **前置依赖**：`TASK-002`
* **验收标准**：
  * 使用 Demo 凭据登录成功获取 JWT，错误密码返回 401。
  * 访问 `/stores/current` 未带 Token 返回 401，带 Token 返回脱敏店铺信息。
  * Fernet 加密后再解密与原文一致，日志输出不暴露明文 Token。
* **测试要求**：
  * 编写并运行单元测试验证：JWT 签发/过期校验、Fernet 加解密、日志脱敏正则/过滤、`POST /auth/login` 与 `GET/PUT /stores/current` 状态码与响应结构。

---

## 阶段二：Day 2 — Amazon Adapter、Mock 数据与异步幂等同步

### TASK-004：AmazonAdapter 抽象基类与 60 天确定性 MockProvider

* **任务目标**：定义标准化平台数据传输对象（DTO）、`BaseAmazonAdapter` 抽象接口，并实现覆盖全部业务/边界场景的 60 天确定性 Mock 数据生成器。
* **涉及文件**：
  * 新增：`backend/app/adapters/__init__.py`、`backend/app/adapters/base.py`、`backend/app/adapters/mock_provider.py`
* **技术实现方案**：
  1. `base.py` 使用 Pydantic 定义 `ProductDTO`、`OrderItemDTO`、`OrderDTO`、`InventoryDTO`，并定义抽象基类 `BaseAmazonAdapter`（包含 `fetch_products()`、`fetch_orders(since, until)`、`fetch_inventory()`）。
  2. `mock_provider.py` 实现 `MockAmazonAdapter(seed=20261203, reference_now=...)`：
     * 生成 **18 个典型 SKU**（`SPEC.md` 第 6 节）：
       * 4 个高风险 SKU（含 1～2 个带有 `inbound_eligible_qty > 0` 的样本，便于验证抵扣计算）
       * 4 个中风险 SKU（可售天数在 `(7, 15]`）
       * 5 个低风险健康 SKU（可售天数 `> 15`）
       * 2 个无近期销量 SKU（1 个有库存滞销，1 个库存为 0）
       * 2 个缺失库存记录 SKU（`fetch_inventory()` 故意不返回这 2 个 SKU，验证 `INSUFFICIENT_DATA`）
       * 1 个额外边界 SKU（带有部分 `Canceled` 订单，验证口径排除逻辑）
     * 生成 **连续 60 天订单流水**：每天均匀+波动生成多笔 `Shipped` / `Unshipped` / `PartiallyShipped` 订单及若干 `Canceled` 订单，确保 `order_total == sum(item.item_price * item.quantity)`，使用 `Decimal` 计算无精度误差。
* **前置依赖**：`TASK-001`
* **验收标准**：
  * 同一种子与 `reference_now` 下，多次调用 `MockAmazonAdapter` 输出完全确定且可重复。
  * 18 个 SKU 的销量、库存与预期风险等级分布精确符合 `SPEC.md` 第 6 节要求。
* **测试要求**：
  * 编写测试直接校验 `MockAmazonAdapter` 生成数据的确定性、商品数（18）、订单跨度（60 天）、存在 `Canceled` 订单及缺库存 SKU 数量（2）。

---

### TASK-005：SP-API Adapter 骨架（LWA OAuth 与 429 退避重试）

* **任务目标**：完成真实 Amazon SP-API 接入骨架，包括 LWA OAuth Token 刷新、Redis Access Token 缓存、HTTP 429/5xx 指数退避重试与数据标准化映射。
* **涉及文件**：
  * 新增：`backend/app/adapters/sp_api_adapter.py`
* **技术实现方案**：
  1. 实现 `SpApiAmazonAdapter(BaseAmazonAdapter)`，接收 `store` 配置（`seller_id`、`marketplace_id`、`region`、解密后的 `refresh_token`）与可选 `redis_client`、`http_client`（便于单元测试注入 Mock Transport）。
  2. 实现 `_get_access_token()`：优先读取 Redis 键 `spapi:lwa_token:{store_id}`；未命中则请求 Amazon LWA (`https://api.amazon.com/auth/o2/token`) 获取 `access_token` 并缓存 `expires_in - 60` 秒。
  3. 使用 `tenacity.retry` 封装 `_request_with_retry()`：针对 `429`、`502`、`503`、`504` 与网络超时进行指数退避重试（最多 4 次），非重试错误抛出结构化 `ExternalApiError`（不泄露密钥）。
  4. 实现 `fetch_products()`、`fetch_orders()`（支持 `NextToken` 分页循环）、`fetch_inventory()`（支持分页），将 SP-API JSON 结构转换为 `ProductDTO`、`OrderDTO`、`InventoryDTO`。
* **前置依赖**：`TASK-003`、`TASK-004`
* **验收标准**：
  * 在无真实卖家密钥时代码可正常导入、可实例化，且不会影响 Mock 模式启动。
  * 使用 `httpx.MockTransport` 可验证 LWA Token 缓存命中、过期刷新、分页拉取及 429 退避重试逻辑。
* **测试要求**：
  * 编写单元测试（基于 `httpx.MockTransport` + Fake Redis）：验证 429 连续两次后第三次成功返回；验证 Access Token 命中 Redis 缓存时不重复请求 LWA；验证 `NextToken` 分页合并。

---

### TASK-006：方言感知幂等 Upsert、SyncService、Celery 任务与同步 API

* **任务目标**：实现幂等入库工具、`SyncService`、Celery 异步同步任务、同步触发/查询接口以及 CLI 一键初始化脚本 `seed_demo.py`。
* **涉及文件**：
  * 新增：`backend/app/services/upsert.py`、`backend/app/services/sync_service.py`
  * 新增：`backend/app/tasks/__init__.py`、`backend/app/tasks/celery_app.py`、`backend/app/tasks/sync_tasks.py`
  * 新增：`backend/app/schemas/sync.py`、`backend/app/api/v1/sync.py`
  * 新增：`backend/scripts/__init__.py`、`backend/scripts/seed_demo.py`
  * 新增：`backend/tests/test_sync_idempotency.py`
  * 修改：`backend/app/api/v1/__init__.py`
* **技术实现方案**：
  1. `upsert.py` 实现方言感知批量 Upsert（检测 `db.bind.dialect.name`：`mysql` 用 `mysql.insert(...).on_duplicate_key_update`，`sqlite` 用 `sqlite.insert(...).on_conflict_do_update`）。
  2. `sync_service.py` 实现 `create_sync_job`、`execute_sync_job(db, job_id)`、`list_sync_jobs(db, store_id, page, page_size)`：
     * 按 `store.sync_mode` 构造 `MockAmazonAdapter` 或 `SpApiAmazonAdapter`（解密 `encrypted_refresh_token`）。
     * 更新 `sync_job.status = 'RUNNING'` 与 `started_at`。
     * 在事务中按顺序幂等写入：`amazon_product` -> `amazon_order` -> 查出 `amazon_order_id -> order.id` 映射后写入 `amazon_order_item` -> `amazon_inventory`。
     * 成功后更新 `products_synced`、`orders_synced`、`inventory_synced`、`store.last_synced_at` 及 `status = 'SUCCESS'`；异常时回滚业务写入，记录脱敏 `error_message` 并将任务置为 `FAILED`。
  3. `celery_app.py` 与 `sync_tasks.py` 定义 `run_store_sync.delay(job_id)`。
  4. `sync.py` 实现 `POST /api/v1/sync/trigger`（创建 `sync_job` 并派发 Celery 任务；支持测试配置或异常回退日志）和 `GET /api/v1/sync/jobs`。
  5. `seed_demo.py` 提供幂等命令行入口：初始化默认 Demo 店铺并执行一次同步入库（供 `docker compose` 启动或人工演示使用）。
* **前置依赖**：`TASK-003`、`TASK-004`、`TASK-005`
* **验收标准**：
  * 对同一店铺连续执行两次 `execute_sync_job`，`amazon_product`、`amazon_order`、`amazon_order_item`、`amazon_inventory` 行数完全不变（零重复）。
  * Adapter 抛出异常时，`sync_job` 状态正确记录为 `FAILED` 并包含可读错误说明。
* **测试要求**：
  * 运行 `pytest tests/test_sync_idempotency.py` 验证：首次同步计数、二次重复同步零新增重复、异常任务状态标记为 `FAILED`、`POST /sync/trigger` 与 `GET /sync/jobs` 接口鉴权及返回。

---

## 阶段三：Day 3 — 经营数据分析与商品管理服务

### TASK-007：经营数据分析服务与商品列表 API

* **任务目标**：实现口径统一的经营总览、按天销售趋势（零值补齐）、Top 10 SKU 销量排行及商品销售明细分页接口。
* **涉及文件**：
  * 新增：`backend/app/schemas/analytics.py`、`backend/app/schemas/product.py`
  * 新增：`backend/app/services/analytics_service.py`
  * 新增：`backend/app/api/v1/analytics.py`、`backend/app/api/v1/products.py`
  * 新增：`backend/tests/test_analytics_service.py`
  * 修改：`backend/app/api/v1/__init__.py`
* **技术实现方案**：
  1. 严格遵循 `SPEC.md` 第 4.1 & 4.2 节口径：`VALID_ORDER_STATUSES = ("Shipped", "Unshipped", "PartiallyShipped")`，金额汇总 `SUM(item_price * quantity)`，时间窗口支持 `days`（默认 30）或 `start_date`/`end_date`（校验 `start_date <= end_date` 且跨度 `<= 365` 天），支持可选 `as_of` 基准时间便于确定性测试。
  2. `get_sales_overview` 返回：`total_sales`（Decimal 字符串/2位小数）、`total_orders`、`active_products_count`、`low_stock_count`（与 `inventory_service` 或公共风控口径一致，统计 `HIGH` + `MEDIUM` 数量，避免循环依赖可由共用小模块或直接统计）、`currency`、`sync_mode`。
  3. `get_sales_trend` 按 UTC 日期聚合有效订单销售额与去重订单数，并在 Python 层补全起止日期内的每一天（无数据日期填 `"0.00"` 与 `0`）。
  4. `get_top_selling_skus` 统计窗口内有效订单商品销量 Top N，计算单品 `sales_share_pct`（占总销售额百分比）。
  5. `list_products_with_sales` 关联店铺全部 `amazon_product` 与窗口内有效销量/销售额，支持 `keyword`（SKU/ASIN/Title 模糊匹配）与分页。
* **前置依赖**：`TASK-006`
* **验收标准**：
  * `Canceled` 状态订单绝对不计入 `total_sales`、`total_orders`、趋势与 SKU 排行。
  * 趋势列表长度严格等于查询天数，空日自动补 0。
  * 所有查询强制限定 `store_id`，跨店铺数据完全隔离。
* **测试要求**：
  * 运行 `pytest tests/test_analytics_service.py` 验证：取消订单排除逻辑、日期范围校验报错、趋势补零、Top N 排序与占比、总销售额与全量 SKU 销售额之和一致性。

---

## 阶段四：Day 4 — 库存风险识别与 FBA 智能补货引擎

### TASK-008：库存可售天数计算与三级风险预警 API

* **任务目标**：实现基于近 30 天有效销量的库存风险计算、摘要汇总及支持搜索筛选的库存列表接口。
* **涉及文件**：
  * 新增：`backend/app/schemas/inventory.py`
  * 新增：`backend/app/services/inventory_service.py`
  * 新增：`backend/app/api/v1/inventory.py`
  * 新增：`backend/tests/test_inventory_risk.py`
  * 修改：`backend/app/api/v1/__init__.py`
* **技术实现方案**：
  1. 定义 `RiskLevel` 枚举：`HIGH`、`MEDIUM`、`LOW`、`NO_RECENT_SALES`、`INSUFFICIENT_DATA`。
  2. 抽取纯风险判定函数 `classify_inventory_risk(fulfillable_qty: Optional[int], sales_30d: int)`，严格实现 `SPEC.md` 第 4.3 节顺序边界：
     * `fulfillable_qty is None` → `INSUFFICIENT_DATA`, `days_of_supply = None`
     * `sales_30d <= 0` → `NO_RECENT_SALES`, `days_of_supply = None`
     * `days_of_supply <= 7.0` → `HIGH`
     * `7.0 < days_of_supply <= 15.0` → `MEDIUM`
     * `days_of_supply > 15.0` → `LOW`
  3. `inventory_service.py` 提供 `get_inventory_summary(db, store_id)`（各风险等级 SKU 计数及总可售/总在途件数）与 `list_inventory(db, store_id, risk_level, keyword, page, page_size)`（左连接 `amazon_product` 与 `amazon_inventory` 并聚合近 30 天有效销量）。
  4. `analytics_service.py` 的 `low_stock_count` 统一复用 `inventory_service` 统计 `HIGH + MEDIUM` 数量，保证首页与库存页数字 100% 一致。
* **前置依赖**：`TASK-007`
* **验收标准**：
  * 边界值 `days_of_supply == 7.0` 归为 `HIGH`，`7.1` 归为 `MEDIUM`，`15.0` 归为 `MEDIUM`，`15.1` 归为 `LOW`。
  * 缺失库存记录的 SKU 归为 `INSUFFICIENT_DATA`，绝不误判为 `LOW`。
  * 首页 `low_stock_count` 与库存汇总 `high_risk_count + medium_risk_count` 数值完全相等。
* **测试要求**：
  * 运行 `pytest tests/test_inventory_risk.py` 覆盖全部 5 种风险状态及 `7.0` / `15.0` 精确边界测试。

---

### TASK-009：确定性 FBA 补货计算引擎与补货计划管理 API

* **任务目标**：实现零数据库依赖的纯确定性补货引擎 `replenishment_engine.py`、补货计划持久化与状态流转服务及 REST 接口。
* **涉及文件**：
  * 新增：`backend/app/services/replenishment_engine.py`
  * 新增：`backend/app/services/replenishment_service.py`
  * 新增：`backend/app/schemas/replenishment.py`
  * 新增：`backend/app/api/v1/replenishment.py`
  * 新增：`backend/tests/test_replenishment_engine.py`
  * 修改：`backend/app/api/v1/__init__.py`
* **技术实现方案**：
  1. `replenishment_engine.py` 实现纯函数 `calculate_sku_replenishment(...) -> ReplenishmentCalculationResult`：
     * 参数校验：`1 <= lead_time_days <= 180`、`0 <= safety_stock_days <= 90`。
     * 使用 `Decimal` 与 `math.ceil` 严格实现 `SPEC.md` 第 4.4 节公式与 `calculation_snapshot` JSON 输出。
     * 处理边界：`fulfillable_qty is None`（返回跳过原因 `INSUFFICIENT_DATA`）、`sales_30d <= 0`（返回 `recommended_qty=0` 与 `NO_RECENT_SALES`）、库存充足（`max(0, ...)` 返回 `0`）。
  2. `replenishment_service.py` 实现：
     * `calculate_and_save_plans(db, store_id, sku=None, lead_time_days=None, safety_stock_days=None)`：未传参数时读取店铺默认 `default_lead_time_days` / `default_safety_stock_days`；对同 `(store_id, sku)` 已有 `PENDING` 记录采用更新替换策略（保留历史 `CONFIRMED` / `IGNORED` 记录）；跳过缺库存及批量下无销量商品并记录汇总统计。
     * `list_plans`（含汇总统计：待处理数、已确认数、总建议补货件数）与 `update_plan_status`（校验 `store_id` 归属并更新为 `CONFIRMED` / `IGNORED`）。
* **前置依赖**：`TASK-008`
* **验收标准**：
  * 用 PRD 示例数据（`sales_30d=300, fulfillable_qty=80, eligible_inbound_qty=50, lead_time_days=15, safety_stock_days=7`）调用引擎，精确返回 `daily_sales=10`, `target_stock=220`, `recommended_qty=90`。
  * `calculation_snapshot` JSON 完整保留公式、输入与中间结果。
* **测试要求**：
  * 运行 `pytest tests/test_replenishment_engine.py` 验证：PRD 经典算例、小数向上取整算例、库存溢出返回 0、零销量跳过、缺库存跳过、参数越界报错以及状态切换权限校验。

---

## 阶段五：Day 5 — LangGraph AI 运营 Agent 与 SSE 流式接口

### TASK-010：LangGraph Agent、6 个业务工具与防幻觉提示词

* **任务目标**：基于 LangGraph 构建 ReAct 风格运营 Agent，封装 6 个强校验只读/计算业务工具并实现服务端 `store_id` 不可伪造注入。
* **涉及文件**：
  * 新增：`backend/app/agent/__init__.py`、`backend/app/agent/state.py`、`backend/app/agent/prompts.py`、`backend/app/agent/tools.py`、`backend/app/agent/graph.py`
  * 新增：`backend/tests/test_agent_tools.py`
* **技术实现方案**：
  1. `prompts.py` 定义中文运营助手 `SYSTEM_PROMPT`，强制规则：必须通过工具查询真实数据、禁止估算或编造任何销售额/库存/补货数值、若工具返回数据不足或无销量需明确说明、汇报补货建议时附上计算依据摘要。
  2. `tools.py` 使用 `@tool(args_schema=...)` 定义 `SPEC.md`/PRD 规定的 6 个工具：`get_sales_summary`、`get_top_selling_skus`、`get_inventory_summary`、`get_low_stock_products`、`calculate_replenishment`、`generate_replenishment_report`。
     * 每个工具的 Pydantic `args_schema` **不包含 `store_id`**；工具内部通过 `config: RunnableConfig` 获取 `store_id` 与 `db_session_factory`（每次工具调用独立打开/关闭 Session），并调用对应 `Service` 层函数返回紧凑 JSON 字符串。
     * 注意：`calculate_replenishment` 工具在 Agent 内调用时支持只读试算或调用补货计算服务，不得直接向外部平台提交任何操作。
  3. `graph.py` 构建 `StateGraph(AgentState)`：包含 `agent` 节点（`ChatOpenAI(base_url=..., api_key=..., model=..., streaming=True).bind_tools(TOOLS)`）与 `ToolNode(TOOLS)`，添加条件边 `tools_condition`。支持通过工厂函数注入自定义/Fake LLM 以便离线测试。
* **前置依赖**：`TASK-007`、`TASK-008`、`TASK-009`
* **验收标准**：
  * 6 个工具的 JSON Schema 中均不存在 `store_id` 字段。
  * 所有工具只调用 `services/*`，不出现原生 SQL 或直接 `db.query(Model)`。
  * 传入 `RunnableConfig(configurable={"store_id": store_id})` 后，所有 6 个工具均能基于真实/测试库返回准确 JSON 数据。
* **测试要求**：
  * 运行 `pytest tests/test_agent_tools.py`（无需外部真实 LLM Key）：逐一验证 6 个工具在正常参数、非法参数（Pydantic 校验）、无数据/缺库存边界及 `store_id` 隔离下的返回值，并使用 Mock/Fake ChatModel 验证 Graph 循环流转。

---

### TASK-011：Agent 会话持久化服务与 SSE 流式接口

* **任务目标**：实现对话会话管理、`POST /api/v1/agent/chat` SSE 流式响应桥接及后端全接口集成测试。
* **涉及文件**：
  * 新增：`backend/app/schemas/agent.py`
  * 新增：`backend/app/services/agent_service.py`
  * 新增：`backend/app/api/v1/agent.py`
  * 新增：`backend/tests/test_api_endpoints.py`
  * 修改：`backend/app/api/v1/__init__.py`
* **技术实现方案**：
  1. `agent_service.py`：
     * 加载或创建 `agent_conversation`（校验 `store_id` 归属，防止跨店读取会话 UUID）。
     * 将 `messages_json` 历史最近 N 轮（如 10 轮）转换为 LangChain `HumanMessage` / `AIMessage`，追加当前用户消息后调用 `graph.astream_events(..., version="v2")`。
     * 按 `SPEC.md` 第 5.3 节协议输出标准 SSE 事件帧：`meta` → `tool_start` / `tool_end` → `token` → 落库 `messages_json` → `done`；捕获 LLM/网络异常发送 `error` 事件（不暴露敏感密钥）。
  2. `agent.py` 实现 `POST /api/v1/agent/chat`（`StreamingResponse(..., media_type="text/event-stream")` 并附带 `X-Accel-Buffering: no`）、`GET /api/v1/agent/conversations`、`GET /api/v1/agent/conversations/{conversation_uuid}`。
  3. `test_api_endpoints.py` 串联测试完整端到端后端流程：登录 → 同步 Mock 数据 → 查总览 → 查库存 → 计算补货并确认 → 模拟 SSE 对话并校验历史会话持久化。
* **前置依赖**：`TASK-010`
* **验收标准**：
  * `POST /api/v1/agent/chat` 返回 `Content-Type: text/event-stream` 且事件格式严格符合 `event: <type>\ndata: <json>\n\n`。
  * 对话完成后 `GET /api/v1/agent/conversations/{uuid}` 能回显完整用户问题、助手回复及调用过的工具摘要。
* **测试要求**：
  * 运行 `pytest`（全量后端测试套件），所有单元测试与集成测试 100% 通过。

---

## 阶段六：Day 6 — React 前端工程与六大业务页面

### TASK-012：前端工程初始化、API 客户端、全局布局与登录页

* **任务目标**：搭建 React + TypeScript + Vite + Ant Design 5 前端工程、Docker/Nginx 部署配置、JWT 请求拦截器、应用导航框架及登录页。
* **涉及文件**：
  * 新增：`frontend/package.json`、`frontend/tsconfig.json`、`frontend/vite.config.ts`、`frontend/index.html`
  * 新增：`frontend/Dockerfile`、`frontend/nginx.conf`
  * 新增：`frontend/src/main.tsx`、`frontend/src/App.tsx`、`frontend/src/types/api.ts`
  * 新增：`frontend/src/api/client.ts`、`frontend/src/api/auth.ts`、`frontend/src/api/stores.ts`、`frontend/src/api/sync.ts`
  * 新增：`frontend/src/components/AppLayout.tsx`、`frontend/src/pages/LoginPage.tsx`
* **技术实现方案**：
  1. `vite.config.ts` 配置开发期 `/api` 代理至 `http://localhost:8000`；`nginx.conf` 配置 SPA `try_files` 回退与 `/api/` 反向代理（显式配置 `proxy_buffering off;` 保障 SSE 流式输出）。
  2. `client.ts` 封装请求客户端，自动附加 `Authorization: Bearer <token>`，遇到 HTTP `401` 清理本地存储并跳转 `/login`。
  3. `AppLayout.tsx` 提供左侧导航菜单（经营总览、商品管理、库存管理、智能补货、AI 运营助手）、顶部店铺名称与模式标签（明确区分 `演示数据 (Mock)` 与 `SP-API`）、“手动同步数据”按钮（触发同步并轮询 `sync/jobs` 状态反馈）及退出登录。
  4. `LoginPage.tsx` 提供表单登录与“一键填充演示账号”按钮，调用 `POST /api/v1/auth/login`。
* **前置依赖**：`TASK-003`、`TASK-006`
* **验收标准**：
  * `npm run build` 无 TypeScript 编译或 Vite 打包错误。
  * Docker 构建 `frontend` 镜像成功，`nginx.conf` 包含 `proxy_buffering off`。
* **测试要求**：
  * 运行 `cd frontend && npm ci && npm run build` 退出码为 0；运行 `npx tsc --noEmit` 无类型错误。

---

### TASK-013：经营总览、商品管理与库存管理页面

* **任务目标**：实现经营总览（KPI 卡 + ECharts 趋势图 + Top 10 SKU 排行）、商品管理页与库存风险管理页。
* **涉及文件**：
  * 新增：`frontend/src/api/analytics.ts`、`frontend/src/api/products.ts`、`frontend/src/api/inventory.ts`
  * 新增：`frontend/src/components/RiskBadge.tsx`
  * 新增：`frontend/src/pages/OverviewPage.tsx`、`frontend/src/pages/ProductsPage.tsx`、`frontend/src/pages/InventoryPage.tsx`
  * 修改：`frontend/src/App.tsx`
* **技术实现方案**：
  1. `OverviewPage.tsx`：支持 `近 7 天`、`近 30 天`、`自定义日期范围` 筛选器；展示 4 张 KPI 卡片（总销售额、总订单量、在售商品数、低库存预警数）；使用 ECharts 渲染销售额/订单量双轴趋势折线图与 SKU 销量 Top 10 横向柱状图/榜单表格；顶部标注统计口径说明（仅统计有效订单）。
  2. `ProductsPage.tsx`：商品列表表格，展示 SKU、ASIN、商品标题、状态、单价、近 30 天销量与销售额，支持关键字搜索与分页。
  3. `InventoryPage.tsx`：顶部风险分布汇总条（高/中/低风险、无近期销量、数据不足计数），支持按风险等级过滤与 SKU/ASIN 搜索，使用 `RiskBadge` 清晰标识五种库存状态。
* **前置依赖**：`TASK-007`、`TASK-008`、`TASK-012`
* **验收标准**：
  * 三个页面路由可正常切换，加载状态与空状态均有友好提示。
  * 更改时间范围筛选器能同步刷新总览 KPI、趋势图和 Top 10 排行。
* **测试要求**：
  * 运行 `cd frontend && npx tsc --noEmit && npm run build` 通过；对照后端联调验证所有图表与表格渲染无控制台报错。

---

### TASK-014：智能补货页面与 AI 运营助手 SSE 页面

* **任务目标**：实现智能补货参数调整/计算/依据详情/状态流转页面，以及支持工具状态卡片与流式 Markdown 渲染的 AI 运营助手页面。
* **涉及文件**：
  * 新增：`frontend/src/api/replenishment.ts`、`frontend/src/api/agent.ts`
  * 新增：`frontend/src/components/StatusBadge.tsx`
  * 新增：`frontend/src/pages/ReplenishmentPage.tsx`、`frontend/src/pages/AgentPage.tsx`
  * 修改：`frontend/src/App.tsx`
* **技术实现方案**：
  1. `ReplenishmentPage.tsx`：顶部参数配置栏（采购周期 `lead_time_days`、安全库存天数 `safety_stock_days` + “执行补货计算”按钮）；汇总统计区；补货建议表格支持“查看计算依据”弹窗（结构化展示 `calculation_snapshot` 中的公式、输入值与中间结果）以及“确认”/“忽略”状态操作按钮。
  2. `agent.ts` 使用浏览器原生 `fetch` + `ReadableStream` 解析 SSE 帧（处理跨 chunk 分片缓冲、正确识别 `event:` 与 `data:`）。
  3. `AgentPage.tsx`：左侧历史会话列表（新建对话 + 点击切换历史回显）；右侧对话区内置快捷示例提问（如“最近 30 天销售额是多少？”、“哪些 SKU 库存不足？”、“帮我生成一份库存风险与补货报告”）；消息流实时展示正在调用/已完成的工具状态 Tag 与 Markdown 渲染的助手回复。
* **前置依赖**：`TASK-009`、`TASK-011`、`TASK-012`
* **验收标准**：
  * 点击“查看计算依据”可清晰核对日均销量、目标库存、可售与符合条件在途库存的抵扣过程。
  * 发送 AI 提问时，界面先实时出现工具调用状态卡片，随后流式逐字输出回复，刷新页面后可从历史会话恢复。
* **测试要求**：
  * 运行 `cd frontend && npx tsc --noEmit && npm run build` 通过；验证 SSE 解析器对分片事件与异常事件处理的单元测试或联调验证。

---

## 阶段七：Day 7 — 全链路验收与交付文档

### TASK-015：全链路 Docker 联调、自动化验收与 `README.md` 完善

* **任务目标**：验证 `docker compose up -d --build` 一键启动全栈服务、完成 Mock 演示初始化与全链路冒烟测试，并编写 GitHub 级 `README.md`。
* **涉及文件**：
  * 新增：`README.md`
  * 可选修改：`docker-compose.yml`（按实际联调修复健康检查或环境变量细节）
* **技术实现方案**：
  1. 检查所有容器启动顺序：确保首次启动执行 `alembic upgrade head` 与 `python -m scripts.seed_demo` 后，前端打开即可看到完整的 60 天模拟数据。
  2. 编写 `README.md`：包含项目简介、核心能力、系统架构图（Mermaid）、技术栈清单、一键启动步骤（含 `.env` 配置指南与 Fernet/JWT 生成命令）、演示账号、SP-API 切换说明及 AI 助手示例提问清单。
* **前置依赖**：`TASK-001` ～ `TASK-014`
* **验收标准**：
  * 全量后端 `pytest` 通过；前端 `tsc` + `npm run build` 通过；Docker Compose 5 个服务全部 `Up (healthy)`。
  * 逐条核对 `docs/PRD.md` 第 8.2 节 DoD 验收清单 100% 满足。
* **测试要求**：
  * 运行：`docker compose up -d --build`
  * 运行：`docker compose exec backend pytest`
  * 运行烟雾检查：`curl http://localhost:8000/api/v1/health` 与浏览器访问 `http://localhost:3000` 完成登录、同步、总览、库存、补货、AI 对话完整演示。
