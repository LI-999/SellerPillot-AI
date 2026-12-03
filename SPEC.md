# SellerPilot AI — 技术规格说明书（SPEC）

| 文档属性 | 内容 |
| :--- | :--- |
| **对应 PRD** | [docs/PRD.md](./docs/PRD.md)（V1.1 工程冻结版） |
| **文档版本** | V1.0 |
| **生效状态** | 已冻结（作为 Architect 验收与 Worker 实现的唯一契约） |

---

## 1. 作用域与设计约束

本规格书将 PRD 中的业务需求转化为**无歧义的技术实现契约**，覆盖配置环境变量、数据库 DDL 约束、核心业务算法、REST API 与 SSE 协议、Agent 工具规范及错误码体系。Worker 在实现任何模块时必须严格遵循本文件定义，不得擅自修改字段命名、计算公式、状态枚举或接口路径。

---

## 2. 环境配置规范（`.env`）

| 变量名 | 必填 | 默认值（开发/Mock） | 说明 |
| :--- | :---: | :--- | :--- |
| `APP_ENV` | 是 | `development` | 运行环境：`development` / `production` |
| `APP_PORT` | 否 | `8000` | FastAPI 服务监听端口 |
| `CORS_ORIGINS` | 是 | `http://localhost:5173,http://localhost:3000` | 允许跨域来源（逗号分隔） |
| `DATABASE_URL` | 是 | `mysql+pymysql://sellerpilot:sellerpilot@mysql:3306/sellerpilot?charset=utf8mb4` | SQLAlchemy 同步连接串 |
| `REDIS_URL` | 是 | `redis://redis:6379/0` | Redis 连接串（Token 缓存） |
| `CELERY_BROKER_URL` | 是 | `redis://redis:6379/1` | Celery Broker |
| `CELERY_RESULT_BACKEND` | 是 | `redis://redis:6379/2` | Celery Result Backend |
| `JWT_SECRET_KEY` | 是 | — | JWT HS256 签名密钥（至少 32 字符） |
| `JWT_EXPIRE_MINUTES` | 否 | `1440` | Token 有效期（默认 24 小时） |
| `ENCRYPTION_KEY` | 是 | — | Fernet 对称加密密钥（用于加密 SP-API Refresh Token） |
| `DEMO_USERNAME` | 是 | `demo@sellerpilot.ai` | 演示账号用户名 |
| `DEMO_PASSWORD` | 是 | `SellerPilot2026!` | 演示账号密码 |
| `LLM_PROVIDER` | 否 | `openai` | 模型兼容协议（OpenAI 兼容接口） |
| `LLM_BASE_URL` | 是 | `https://api.openai.com/v1` | LLM API Base URL |
| `LLM_API_KEY` | 是 | — | LLM API Key（不可写入日志或版本库） |
| `LLM_MODEL` | 是 | `gpt-4o-mini` | 支持 Tool Calling 的模型名称 |
| `SP_API_CLIENT_ID` | 否 | `""` | Amazon LWA Client ID（P1） |
| `SP_API_CLIENT_SECRET` | 否 | `""` | Amazon LWA Client Secret（P1） |
| `SP_API_REDIRECT_URI` | 否 | `""` | LWA OAuth 回调地址（P1） |
| `SP_API_SANDBOX` | 否 | `true` | 是否使用 SP-API Sandbox 端点 |

---

## 3. 数据库数据模型规格（MySQL 8.0）

### 3.1 通用约定

* 字符集：`utf8mb4` / `utf8mb4_unicode_ci`；引擎：`InnoDB`。
* 主键：`id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY`。
* 审计字段：所有表均包含 `created_at DATETIME NOT NULL` 与 `updated_at DATETIME NOT NULL`，统一存储 **UTC 时间**（应用层使用 `datetime.now(timezone.utc)` 写入）。
* 金额精度：所有金额统一使用 `DECIMAL(12, 2)`；禁止使用 `FLOAT` / `DOUBLE`。

### 3.2 表结构详述（8 张核心表）

#### 1) `amazon_store`
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `store_name` | `VARCHAR(128)` | `NOT NULL` | 店铺显示名称 |
| `seller_id` | `VARCHAR(64)` | `NOT NULL` | Amazon Seller ID（Mock 默认 `MOCK-SELLER-US-001`） |
| `marketplace_id` | `VARCHAR(32)` | `NOT NULL` | 站点 ID（US 默认 `ATVPDKIKX0DER`） |
| `region` | `VARCHAR(16)` | `NOT NULL` | 区域：`NA` / `EU` / `FE` |
| `currency` | `VARCHAR(8)` | `NOT NULL DEFAULT 'USD'` | 结算币种 |
| `sync_mode` | `VARCHAR(16)` | `NOT NULL DEFAULT 'mock'` | `mock` \| `sp_api` |
| `encrypted_refresh_token` | `TEXT` | `NULL` | Fernet 加密后的 LWA Refresh Token |
| `default_lead_time_days` | `INT` | `NOT NULL DEFAULT 15` | 默认采购周期（1～180） |
| `default_safety_stock_days` | `INT` | `NOT NULL DEFAULT 7` | 默认安全库存天数（0～90） |
| `last_synced_at` | `DATETIME` | `NULL` | 最近一次成功同步 UTC 时间 |
* **唯一约束**：`uq_store_seller_marketplace (seller_id, marketplace_id)`

#### 2) `amazon_product`
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `store_id` | `BIGINT UNSIGNED` | `NOT NULL, FK -> amazon_store.id` | 所属店铺 |
| `sku` | `VARCHAR(64)` | `NOT NULL` | 卖家 SKU |
| `asin` | `VARCHAR(32)` | `NOT NULL` | Amazon ASIN |
| `title` | `VARCHAR(512)` | `NOT NULL` | 商品标题 |
| `category` | `VARCHAR(128)` | `NULL` | 商品类目 |
| `price` | `DECIMAL(12, 2)` | `NOT NULL DEFAULT 0.00` | 参考售价 |
| `status` | `VARCHAR(32)` | `NOT NULL DEFAULT 'ACTIVE'` | `ACTIVE` \| `INACTIVE` |
* **约束与索引**：`uq_product_store_sku (store_id, sku)`、`idx_product_store_asin (store_id, asin)`

#### 3) `amazon_order`
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `store_id` | `BIGINT UNSIGNED` | `NOT NULL, FK -> amazon_store.id` | 所属店铺 |
| `amazon_order_id` | `VARCHAR(64)` | `NOT NULL` | Amazon 平台订单号 |
| `purchase_date` | `DATETIME` | `NOT NULL` | 下单时间（UTC） |
| `order_status` | `VARCHAR(32)` | `NOT NULL` | `Shipped` \| `Unshipped` \| `PartiallyShipped` \| `Canceled` |
| `order_total` | `DECIMAL(12, 2)` | `NOT NULL DEFAULT 0.00` | 订单总金额 |
| `currency` | `VARCHAR(8)` | `NOT NULL DEFAULT 'USD'` | 币种 |
* **约束与索引**：`uq_order_store_amazon_id (store_id, amazon_order_id)`、`idx_order_store_date_status (store_id, purchase_date, order_status)`

#### 4) `amazon_order_item`
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `store_id` | `BIGINT UNSIGNED` | `NOT NULL, FK -> amazon_store.id` | 所属店铺（冗余便于店铺级聚合） |
| `order_id` | `BIGINT UNSIGNED` | `NOT NULL, FK -> amazon_order.id` | 关联订单主表 |
| `amazon_order_item_id` | `VARCHAR(64)` | `NOT NULL` | 平台订单明细 ID |
| `sku` | `VARCHAR(64)` | `NOT NULL` | 商品 SKU |
| `asin` | `VARCHAR(32)` | `NOT NULL` | 商品 ASIN |
| `quantity` | `INT` | `NOT NULL` | 购买数量（`>= 0`） |
| `item_price` | `DECIMAL(12, 2)` | `NOT NULL` | **单价**（行小计 = `item_price * quantity`） |
* **约束与索引**：`uq_order_item_store_id (store_id, amazon_order_item_id)`、`idx_order_item_store_sku (store_id, sku)`、`idx_order_item_order_id (order_id)`

> **重要约定**：`item_price` 统一定义为**单件商品成交单价**，行项目销售额严格等于 `item_price * quantity`，全系统（Mock 生成器、SP-API 解析器、经营分析 SQL、测试断言）必须保持一致。

#### 5) `amazon_inventory`
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `store_id` | `BIGINT UNSIGNED` | `NOT NULL, FK -> amazon_store.id` | 所属店铺 |
| `sku` | `VARCHAR(64)` | `NOT NULL` | 商品 SKU |
| `asin` | `VARCHAR(32)` | `NOT NULL` | 商品 ASIN |
| `fulfillable_qty` | `INT` | `NOT NULL DEFAULT 0` | FBA 当前可售库存 |
| `reserved_qty` | `INT` | `NOT NULL DEFAULT 0` | FBA 预留库存 |
| `inbound_qty` | `INT` | `NOT NULL DEFAULT 0` | 总在途库存 |
| `inbound_eligible_qty` | `INT` | `NOT NULL DEFAULT 0` | 预计在采购周期内到仓、可用于补货抵扣的在途库存（`<= inbound_qty`） |
| `snapshot_at` | `DATETIME` | `NOT NULL` | 库存快照 UTC 时间 |
* **约束与索引**：`uq_inventory_store_sku (store_id, sku)`

#### 6) `sync_job`
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `store_id` | `BIGINT UNSIGNED` | `NOT NULL, FK -> amazon_store.id` | 所属店铺 |
| `sync_mode` | `VARCHAR(16)` | `NOT NULL` | `mock` \| `sp_api` |
| `job_type` | `VARCHAR(32)` | `NOT NULL DEFAULT 'FULL'` | `FULL` \| `PRODUCTS` \| `ORDERS` \| `INVENTORY` |
| `status` | `VARCHAR(16)` | `NOT NULL DEFAULT 'PENDING'` | `PENDING` \| `RUNNING` \| `SUCCESS` \| `FAILED` |
| `celery_task_id` | `VARCHAR(128)` | `NULL` | Celery 异步任务 ID |
| `products_synced` | `INT` | `NOT NULL DEFAULT 0` | 同步商品数 |
| `orders_synced` | `INT` | `NOT NULL DEFAULT 0` | 同步订单数 |
| `inventory_synced` | `INT` | `NOT NULL DEFAULT 0` | 同步库存条数 |
| `error_message` | `TEXT` | `NULL` | 脱敏后的异常详情 |
| `started_at` | `DATETIME` | `NULL` | 开始执行 UTC 时间 |
| `finished_at` | `DATETIME` | `NULL` | 完成/失败 UTC 时间 |
* **索引**：`idx_sync_job_store_created (store_id, created_at)`

#### 7) `replenishment_plan`
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `store_id` | `BIGINT UNSIGNED` | `NOT NULL, FK -> amazon_store.id` | 所属店铺 |
| `sku` | `VARCHAR(64)` | `NOT NULL` | 商品 SKU |
| `asin` | `VARCHAR(32)` | `NOT NULL` | 商品 ASIN |
| `lead_time_days` | `INT` | `NOT NULL` | 本次计算采购周期 |
| `safety_stock_days` | `INT` | `NOT NULL` | 本次计算安全库存天数 |
| `sales_30d` | `INT` | `NOT NULL` | 近 30 天有效销量 |
| `daily_sales` | `DECIMAL(10, 4)` | `NOT NULL` | 日均销量（`sales_30d / 30`） |
| `fulfillable_qty` | `INT` | `NOT NULL` | 计算时可售库存 |
| `eligible_inbound_qty` | `INT` | `NOT NULL` | 计算时可抵扣在途库存 |
| `target_stock` | `DECIMAL(12, 2)` | `NOT NULL` | 目标库存 |
| `recommended_qty` | `INT` | `NOT NULL` | 建议补货数量（向上取整整数） |
| `status` | `VARCHAR(16)` | `NOT NULL DEFAULT 'PENDING'` | `PENDING` \| `CONFIRMED` \| `IGNORED` |
| `calculation_snapshot` | `JSON` | `NOT NULL` | 公式步骤、输入值、中间值与备注 JSON |
| `generated_at` | `DATETIME` | `NOT NULL` | 生成时间（UTC） |
* **索引**：`idx_replenishment_store_status_sku (store_id, status, sku)`

#### 8) `agent_conversation`
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `store_id` | `BIGINT UNSIGNED` | `NOT NULL, FK -> amazon_store.id` | 所属店铺 |
| `conversation_uuid` | `VARCHAR(64)` | `NOT NULL` | 会话唯一标识（UUID4） |
| `title` | `VARCHAR(255)` | `NOT NULL` | 会话标题（首条提问截断前 40 字符） |
| `messages_json` | `JSON` | `NOT NULL` | 消息数组：`[{"role": "user"\|"assistant", "content": "...", "tool_calls": [...], "created_at": "..."}]` |
| `last_active_at` | `DATETIME` | `NOT NULL` | 最后活跃 UTC 时间 |
* **约束与索引**：`uq_agent_conv_uuid (conversation_uuid)`、`idx_agent_conv_store_active (store_id, last_active_at)`

---

## 4. 核心业务计算规则（Deterministic Specs）

### 4.1 有效订单过滤规则

* 定义常量：`VALID_ORDER_STATUSES = ("Shipped", "Unshipped", "PartiallyShipped")`。
* **任何销售统计（总销售额、总订单量、每日趋势、SKU 排行、30 天销量）必须同时满足**：
  1. `amazon_order.store_id == current_store_id`
  2. `amazon_order.order_status IN VALID_ORDER_STATUSES`
  3. `amazon_order.purchase_date >= start_utc AND amazon_order.purchase_date < end_utc`

### 4.2 时间窗口计算规则

以 `reference_now = datetime.now(timezone.utc)` 为基准（支持测试注入 `as_of`）：
* `days = N`（如 7 或 30）时：
  * `end_date = reference_now.date()`（含当日）
  * `start_date = end_date - timedelta(days=N - 1)`
  * 查询区间：`[start_date 00:00:00 UTC, (end_date + 1 day) 00:00:00 UTC)`
* 自定义 `start_date`, `end_date` 时：
  * 校验 `start_date <= end_date` 且跨度不超过 365 天（否则返回 `400 INVALID_DATE_RANGE`）。
  * 趋势接口必须补齐区间内所有连续日期，无订单日期 `sales_amount = "0.00"`、`order_count = 0`。

### 4.3 库存可售天数与风险分级规则

针对店铺内每个 `amazon_product` 左连接 `amazon_inventory` 及近 30 天有效销量 `sales_30d`：

1. 若 `amazon_inventory` 记录不存在（`inventory is None`）：
   * `risk_level = "INSUFFICIENT_DATA"`
   * `days_of_supply = None`
   * `daily_sales = Decimal(sales_30d) / Decimal(30)`（若计算可参考）
2. 否则，计算 `daily_sales = Decimal(sales_30d) / Decimal(30)`：
   * 若 `sales_30d <= 0`（`daily_sales == 0`）：
     * `risk_level = "NO_RECENT_SALES"`
     * `days_of_supply = None`
   * 若 `daily_sales > 0`：
     * `days_of_supply = round(float(fulfillable_qty / daily_sales), 1)`
     * `days_of_supply <= 7.0` → `risk_level = "HIGH"`
     * `7.0 < days_of_supply <= 15.0` → `risk_level = "MEDIUM"`
     * `days_of_supply > 15.0` → `risk_level = "LOW"`

### 4.4 确定性补货计算引擎（`replenishment_engine.py`）

纯函数输入参数：`sku`, `asin`, `sales_30d`, `fulfillable_qty`（`Optional[int]`）, `inbound_eligible_qty`, `lead_time_days`, `safety_stock_days`。

* **参数校验**：`1 <= lead_time_days <= 180`，`0 <= safety_stock_days <= 90`。
* **跳过条件**：
  * `fulfillable_qty is None` → 不生成补货计划，返回 `skipped_reason = "INSUFFICIENT_DATA"`。
  * `sales_30d <= 0` → 不生成自动补货建议（或返回 `recommended_qty = 0, skipped_reason = "NO_RECENT_SALES"`，批量生成时跳过写入 `replenishment_plan`；若单品指定强制试算则返回 `recommended_qty = 0` 并附带原因）。
* **计算步骤（使用 `Decimal` 防浮点误差）**：
  1. `daily_sales = (Decimal(sales_30d) / Decimal(30)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)`
  2. `exact_daily = Decimal(sales_30d) / Decimal(30)`
  3. `target_stock = (exact_daily * Decimal(lead_time_days + safety_stock_days)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`
  4. `raw_need = target_stock - Decimal(fulfillable_qty) - Decimal(inbound_eligible_qty)`
  5. `recommended_qty = max(0, math.ceil(raw_need))`
* **`calculation_snapshot` 标准结构**：
  ```json
  {
    "formula": "max(0, ceil(daily_sales * (lead_time_days + safety_stock_days) - fulfillable_qty - eligible_inbound_qty))",
    "inputs": {
      "sales_30d": 300,
      "lead_time_days": 15,
      "safety_stock_days": 7,
      "fulfillable_qty": 80,
      "eligible_inbound_qty": 50
    },
    "intermediates": {
      "daily_sales": "10.0000",
      "coverage_days": 22,
      "target_stock": "220.00",
      "raw_gap": "90.00"
    },
    "recommended_qty": 90,
    "note": "仅抵扣预计在采购周期内到仓的在途库存"
  }
  ```

> **幂等/刷新策略**：当再次触发全店或指定 SKU 补货计算时，针对同一 `(store_id, sku)` 下现有的 `PENDING` 状态计划，更新其计算结果或将旧 `PENDING` 标记替代，避免列表中堆积重复的待处理建议；已 `CONFIRMED` / `IGNORED` 的历史计划保留审计记录。

---

## 5. REST API 与 SSE 协议规格

### 5.1 统一响应封装

成功响应（除 SSE 与 health 外）：
```json
{
  "code": 0,
  "message": "ok",
  "data": {}
}
```

错误响应（HTTP 状态码 400 / 401 / 403 / 404 / 422 / 500）：
```json
{
  "code": 4001,
  "message": "错误描述信息",
  "detail": null
}
```

### 5.2 端点清单（Prefix: `/api/v1`）

| 模块 | 方法与路径 | 鉴权 | 核心请求/查询参数 | 核心返回字段 |
| :--- | :--- | :---: | :--- | :--- |
| Health | `GET /health` | 否 | 无 | `{"status": "ok", "db": "ok", "redis": "ok"}` |
| Auth | `POST /auth/login` | 否 | `{"username", "password"}` | `{"access_token", "token_type": "bearer", "expires_in", "user": {"username", "store_id"}}` |
| Auth | `GET /auth/me` | 是 | Header Bearer JWT | `{"username", "store_id", "store_name", "sync_mode"}` |
| Store | `GET /stores/current` | 是 | 无 | 店铺详情（脱敏，绝不返回 `encrypted_refresh_token` 原文，仅返回 `has_sp_api_token: bool`） |
| Store | `PUT /stores/current` | 是 | `store_name`, `sync_mode`, `default_lead_time_days`, `default_safety_stock_days` | 更新后的 `StoreRead` |
| Sync | `POST /sync/trigger` | 是 | `{"job_type": "FULL"}` | `{"job_id", "status": "PENDING"}` |
| Sync | `GET /sync/jobs` | 是 | `page=1`, `page_size=20` | 分页 `SyncJobRead` 列表 |
| Analytics | `GET /analytics/overview` | 是 | `days=30` 或 `start_date`, `end_date` | `total_sales`, `total_orders`, `active_products_count`, `low_stock_count`, `currency`, `sync_mode` |
| Analytics | `GET /analytics/trend` | 是 | `days=30` 或 `start_date`, `end_date` | `points: [{"date": "YYYY-MM-DD", "sales_amount": "123.45", "order_count": 5}]` |
| Analytics | `GET /analytics/top-skus` | 是 | `days=30`, `limit=10` | `items: [{"sku", "asin", "title", "units_sold", "sales_amount", "sales_share_pct"}]` |
| Products | `GET /products` | 是 | `keyword`, `days=30`, `page=1`, `page_size=20` | 商品基本信息 + 统计窗口内销量/销售额 |
| Inventory | `GET /inventory` | 是 | `risk_level`, `keyword`, `page=1`, `page_size=20` | 库存摘要 + 分页库存与风险详情 |
| Replenish | `POST /replenishment/calculate` | 是 | `{"sku": null, "lead_time_days": 15, "safety_stock_days": 7}` | 生成/更新的计划数量与列表 |
| Replenish | `GET /replenishment/plans` | 是 | `status`, `keyword`, `page=1`, `page_size=20` | 补货计划分页列表（含 `calculation_snapshot`）+ 汇总统计 |
| Replenish | `PATCH /replenishment/plans/{plan_id}/status` | 是 | `{"status": "CONFIRMED" \| "IGNORED"}` | 更新后的计划对象 |
| Agent | `POST /agent/chat` | 是 | `{"conversation_id": "可选", "message": "自然语言问题"}` | `text/event-stream` SSE 流 |
| Agent | `GET /agent/conversations` | 是 | `limit=20` | 会话摘要列表 |
| Agent | `GET /agent/conversations/{conversation_uuid}` | 是 | 路径参数 | 含完整 `messages` 的会话详情 |

### 5.3 SSE 流式事件协议（`POST /api/v1/agent/chat`）

响应头：`Content-Type: text/event-stream; charset=utf-8`、`Cache-Control: no-cache`、`X-Accel-Buffering: no`。

每帧格式严格为 `event: <type>\ndata: <json>\n\n`：

| 事件类型 | `data` JSON 示例 | 触发时机 |
| :--- | :--- | :--- |
| `meta` | `{"conversation_id": "uuid"}` | 会话初始化或加载完成后立即发送 |
| `tool_start` | `{"run_id": "...", "tool": "get_low_stock_products", "input": {"risk_level": "HIGH"}}` | LangGraph `on_tool_start` |
| `tool_end` | `{"run_id": "...", "tool": "get_low_stock_products", "status": "success", "summary": "返回 5 条记录"}` | LangGraph `on_tool_end` |
| `token` | `{"content": "当前共有"}` | LLM 生成流式文本片段 |
| `done` | `{"conversation_id": "uuid"}` | 回复结束并持久化至 MySQL 后发送 |
| `error` | `{"message": "模型服务暂时不可用，请稍后重试"}` | 异常兜底（不泄露堆栈或密钥） |

---

## 6. Mock 数据设计规格（`MockAmazonAdapter`）

为保证演示开箱即用且所有测试场景可验证，Mock 数据生成器必须具备**确定性**（固定随机种子 `random.Random(20261203)`）并包含 **18 个典型 SKU** 与 **连续 60 天订单流水**：

1. **高风险断货 SKU（4 个）**：如近 30 天日均 10～20 件，当前 `fulfillable_qty` 仅够售 2～6 天（部分含可抵扣在途库存，验证公式抵扣逻辑）。
2. **中风险预警 SKU（4 个）**：可售天数严格落在 `(7, 15]` 区间。
3. **健康低风险 SKU（5 个）**：可售天数 `> 15` 天。
4. **无近期销量 SKU（2 个）**：近 30 天有效销量为 0，其中 1 个有库存（滞销），1 个库存为 0。
5. **数据不足 SKU（2 个）**：存在 `amazon_product` 记录，但故意不生成 `amazon_inventory` 记录，验证 `INSUFFICIENT_DATA` 逻辑。
6. **边界订单样本（1 个 SKU 混合或跨订单状态）**：近 30 天内必须包含部分 `Canceled` 订单，确保系统测试能验证“排除取消订单”口径。

---

## 7. 安全与异常规格

* **Fernet 加密**：`security.py` 提供 `encrypt_secret(plain: str) -> str` 与 `decrypt_secret(cipher: str) -> str`；若未配置合法 Fernet Key，应用启动即抛配置错误（或开发环境提供明确的生成指引）。
* **日志脱敏**：自定义 Logging Filter 对 `Authorization`、`Bearer `、`api_key`、`refresh_token`、`client_secret` 等关键字自动掩码。
* **SP-API 429 重试**：`SpApiAmazonAdapter` 使用 `tenacity` 对 `429`、`502`、`503`、`504` 进行指数退避（`wait_exponential(multiplier=1, min=2, max=16)`，最多 4 次），并在 Redis 缓存 Access Token（TTL 为 `expires_in - 60` 秒）。
