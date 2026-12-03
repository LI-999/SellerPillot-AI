# SellerPilot AI — 产品需求文档（PRD）

| 文档属性 | 内容 |
| :--- | :--- |
| **项目名称** | SellerPilot AI（Amazon 跨境电商智能运营与 FBA 补货 Agent） |
| **文档版本** | V1.1（工程冻结版） |
| **创建/修订日期** | 2026-12-03 |
| **项目定位** | 可运行、可演示、覆盖完整业务链路的单店铺优先 MVP（非完整 ERP） |
| **开发周期** | 5～7 天（个人全栈开发） |
| **文档用途** | 作为系统架构设计、数据库建模、API 契约、Agent 开发与项目验收的唯一基准 |

---

## 1. 产品概述

### 1.1 产品背景

Amazon 跨境电商卖家在日常运营中需要高频核对订单、商品销量与 FBA 库存，并基于销量趋势、现有库存和采购交期判断补货时机。传统依赖 Seller Central 后台与手工 Excel 的模式存在以下工程与业务痛点：

1. **数据割裂**：订单、商品目录、FBA 库存分散在不同报表与接口中，缺乏统一经营视图。
2. **手工统计低效**：SKU 日均销量、可售天数与周转指标需人工拼接计算，口径易出错。
3. **断货预警滞后**：缺少自动化阈值扫描，无法提前识别高风险断货 SKU。
4. **补货不可追溯**：依赖个人经验估算补货数量，缺少可解释的计算依据与历史状态记录。
5. **交互链路繁琐**：运营人员需要反复筛选报表，缺少自然语言即时查询与分析能力。

### 1.2 产品目标

SellerPilot AI 围绕“**数据接入 → 持久化 → 经营分析 → 风险识别 → 确定性补货 → Agent 赋能 → 可视化**”构建完整业务闭环：

* 通过统一 `AmazonAdapter` 抽象层支持 **Mock 仿真模式** 与 **Amazon SP-API 模式** 接入店铺数据。
* 提供口径统一的销售额、订单量、销售趋势与 SKU 排行分析。
* 基于可售天数模型自动识别断货风险并分级预警。
* 基于确定性数学公式计算 FBA 建议补货量并保留完整计算快照（不依赖大模型直接算数字）。
* 基于 LangGraph 构建受控运营 Agent，通过 SSE 流式返回自然语言分析、工具调用过程与报告。

### 1.3 MVP 产品边界

本项目聚焦单店铺优先 MVP，严格控制范围不向 ERP 扩展。

| 模块 | V1.0 MVP 范围（In-Scope） | 明确排除（Out-of-Scope） |
| :--- | :--- | :--- |
| **店铺管理** | 单店铺配置、演示账号鉴权、SP-API/Mock 模式切换 | 多租户复杂 RBAC 权限体系、组织架构 |
| **平台数据** | 订单、订单商品明细、商品目录、FBA 库存同步 | 广告数据（Ads API）、财务结算/回款、退货明细 |
| **经营分析** | 销售额、订单量、时间趋势、SKU 销量 Top 10 | 利润核算、广告 ACOS、复杂自定义 BI 报表 |
| **库存风险** | 库存概览、日均销量、可售天数、三级风险预警 | 多仓调拨、库龄仓储费精确测算 |
| **智能补货** | 参数配置、确定性补货计算、计算依据留存、状态流转 | 自动下采购单、自动向 Amazon 创建 FBA 货件 |
| **AI Agent** | 中文自然语言查询、6 个确定性业务工具、SSE 流式与工具状态 | 复杂 RAG 知识库、Multi-Agent 协作、自动调价 |

---

## 2. 用户角色与核心场景

### 2.1 用户角色

MVP 采用单一管理员/演示运营账号（通过环境变量配置 Demo 登录凭据），覆盖以下业务视角：

* **跨境电商运营**：查看每日销售额、订单趋势、商品销量排行与库存状态。
* **运营负责人**：排查高/中风险缺货 SKU，审核系统生成的补货建议及计算参数。
* **店铺管理者**：通过 AI 运营助手直接以自然语言获取经营指标与风险摘要报告。

### 2.2 核心使用场景

1. **查看店铺经营总览**：登录系统后查看近 7 天 / 30 天 / 自定义时间段内的总销售额、总订单量、在售商品数、低库存预警数及趋势图。
2. **识别库存断货风险**：系统基于近 30 天有效销量计算可售天数，高亮展示高风险（≤ 7 天）和中风险（7～15 天）商品，明确区分“数据不足”与“无近期销量”。
3. **生成与确认补货计划**：设定采购周期与安全库存天数，触发补货计算，核对公式依据后将计划状态更新为“已确认”或“已忽略”。
4. **AI 自然语言辅助运营**：通过对话询问“最近 30 天销售额是多少？”、“哪些 SKU 库存不足？”、“生成一份库存风险与补货报告”，Agent 实时调用后端业务工具并流式输出分析结果。

---

## 3. 工程规范与统一业务口径（关键冻结项）

为避免前后端、定时任务与 Agent 工具之间出现统计不一致，所有业务服务必须严格遵守以下统一口径：

### 3.1 时间与币种口径

* **存储时间**：数据库所有时间戳字段统一以 **UTC（`DATETIME`）** 存储；接口层接受 ISO-8601 日期参数，按店铺默认时区（或明确声明的 UTC 偏移）进行起止边界对齐。
* **时间范围默认定义**：`近 7 天` 指含当日在内向前推 6 个自然日（共 7 个自然日）；`近 30 天` 指含当日在内向前推 29 个自然日（共 30 个自然日）。
* **金额精度与币种**：所有金额字段统一使用 `DECIMAL(12, 2)` 存储（禁止使用二进制浮点数 `FLOAT`）；MVP 单店铺默认采用对应站点的单一结算币种（Mock 默认 `USD`），统计汇总按店铺币种展示，不跨币种混算。

### 3.2 订单与销售统计口径

* **有效订单状态**：仅统计 `order_status` 为 `Shipped`、`Unshipped`、`PartiallyShipped` 的订单；**明确排除** `Canceled`、`Cancelled` 及全额退款取消订单。
* **订单销售额**：优先按有效订单关联的 `amazon_order_item` 行项目金额汇总（`SUM(item_price * quantity)` 或订单明细净金额），确保总览销售额与 SKU 销售排行之和口径完全一致。
* **订单量**：统计满足上述有效状态且下单时间在查询窗口内的去重订单主表记录数（`COUNT(DISTINCT amazon_order.id)`）。

### 3.3 数据隔离与安全边界

* **单店铺上下文绑定**：MVP 虽为单店铺优先，但业务层严禁无条件全表查询。所有 REST API 与 Agent 工具必须从当前登录态 JWT（或服务端上下文 `store_id`）注入店铺过滤条件。
* **Agent 零越权原则**：**禁止**将 `store_id` 暴露为 LLM 可自由填写的 Tool 参数；`store_id` 必须通过 LangGraph 运行时配置（`RunnableConfig`）由后端可信注入。

---

## 4. 功能需求详述

### 4.1 店铺管理与数据同步（`FR-SYNC`）

**目标**：建立与 Amazon 店铺的稳定数据连接，确保无真实卖家授权时可通过 Mock 数据完整跑通系统。

| 需求编号 | 功能名称 | 需求说明 | 优先级 |
| :--- | :--- | :--- | :--- |
| `FR-SYNC-01` | 店铺配置与模式切换 | 维护店铺名称、Marketplace ID、区域、同步模式（`mock` / `sp_api`）及默认补货参数 | P0 |
| `FR-SYNC-02` | Mock 数据生成器 | 提供至少覆盖 **60 天历史订单**、15+ 典型 SKU（涵盖高/中/低风险、滞销、在途抵扣、缺数据样本）的确定性模拟数据 | P0 |
| `FR-SYNC-03` | 商品目录同步 | 同步 SKU、ASIN、商品标题、状态、类目与参考售价 | P0 |
| `FR-SYNC-04` | 订单与明细同步 | 分页获取订单主表及关联订单商品明细 | P0 |
| `FR-SYNC-05` | FBA 库存同步 | 同步可售库存、预留库存、总在途库存及预计采购周期内到仓的在途库存 | P0 |
| `FR-SYNC-06` | 异步任务与同步日志 | 通过 Celery 异步执行同步任务，在 `sync_job` 中记录开始/结束时间、状态、拉取条数与错误详情 | P0 |
| `FR-SYNC-07` | 手动触发同步 | 前端可触发全量或增量同步，并轮询/查看任务执行状态 | P0 |
| `FR-SYNC-08` | SP-API LWA 授权与 Token 管理 | 支持 Amazon LWA OAuth 流程与授权回调；Refresh Token 使用对称加密持久化，Access Token 缓存在 Redis | P1 |

**工程约束与验收标准（AC）**：
* **幂等性**：重复执行同一时间窗口的同步任务，通过数据库唯一约束 + `Upsert` 更新，订单、明细、商品、库存表**零重复记录**。
* **容错与限流**：SP-API Client 必须实现 HTTP `429` / `5xx` 指数退避重试（例如 `tenacity`，最多重试 3～5 次）；接口异常写入 `sync_job.error_message` 并将状态置为 `FAILED`，不得静默吞错。
* **模式隔离**：`mock` 模式的数据必须在店铺配置或前端标识中明确显示“演示数据（Mock）”，严禁伪装为真实平台数据。

#### 数据同步执行流程

```mermaid
flowchart LR
    U["用户点击手动同步"] --> API["FastAPI 创建 sync_job (PENDING)"]
    API --> CEL["Celery Worker 异步消费任务"]
    CEL --> MODE{"检查 store.sync_mode"}
    MODE -- "sp_api" --> SP["SP-API Client (Token刷新 + 429退避重试)"]
    MODE -- "mock" --> MK["Mock Provider (确定性60天数据)"]
    SP --> DTO["统一标准化 DTO & Pydantic 校验"]
    MK --> DTO
    DTO --> DB["MySQL 幂等 Upsert (唯一键约束)"]
    DB --> END["更新 sync_job (SUCCESS / FAILED) 与同步计数"]
```

---

### 4.2 经营数据分析（`FR-ANA`）

**目标**：为运营提供直观、口径统一的店铺销售大盘与商品表现视图。

| 需求编号 | 功能名称 | 需求说明 | 优先级 |
| :--- | :--- | :--- | :--- |
| `FR-ANA-01` | 经营核心指标卡 | 展示所选时间范围内的总销售额、总订单量、在售商品数、低库存预警商品数 | P0 |
| `FR-ANA-02` | 销售趋势图 | 按天（`YYYY-MM-DD`）聚合展示销售额与订单量双轴/折线变化趋势（无订单日期补 0） | P0 |
| `FR-ANA-03` | SKU 销量排行 | 展示指定时间范围内销量 Top 10 SKU（含 ASIN、商品名称、销量、销售额、占比） | P0 |
| `FR-ANA-04` | 商品销售明细查询 | 支持按时间范围、SKU/ASIN/名称关键字分页查询商品销量与销售额 | P0 |
| `FR-ANA-05` | 时间筛选器 | 全局支持 `近 7 天`、`近 30 天`、`自定义日期范围` 切换 | P0 |

---

### 4.3 库存风险管理（`FR-INV`）

**目标**：结合当前可用库存与近期销售速度，提前发现潜在断货或滞销风险。

| 需求编号 | 功能名称 | 需求说明 | 优先级 |
| :--- | :--- | :--- | :--- |
| `FR-INV-01` | 库存概览与列表 | 展示各 SKU 的可售库存（`fulfillable_qty`）、预留库存（`reserved_qty`）、在途库存（`inbound_qty`）、30 天销量、日均销量与可售天数 | P0 |
| `FR-INV-02` | 日均销量与可售天数计算 | 自动计算 `daily_sales` 与 `days_of_supply` | P0 |
| `FR-INV-03` | 风险分级与预警标识 | 根据边界规则标记风险等级并支持按风险等级筛选 | P0 |
| `FR-INV-04` | SKU / ASIN 搜索 | 支持按 SKU、ASIN 精确或模糊搜索库存记录 | P0 |

**库存风险判定规则（穷尽边界定义）**：

1. **日均销量**：`daily_sales = recent_30d_valid_units / 30`（内部保留高精度计算，展示保留 2 位小数）。
2. **可售天数**：当 `daily_sales > 0` 且存在有效库存记录时，`days_of_supply = fulfillable_qty / daily_sales`（展示保留 1 位小数）。
3. **风险分级矩阵**（按顺序判定）：

| 判定条件 | 风险等级枚举 | 前端标签 | 处理说明 |
| :--- | :--- | :--- | :--- |
| 无 `amazon_inventory` 记录或库存字段为 `NULL` | `INSUFFICIENT_DATA` | 数据不足 | 严禁误判为低风险或正常 |
| `daily_sales == 0` | `NO_RECENT_SALES` | 无近期销量 | 若同时 `fulfillable_qty == 0` 可附加“当前无库存”提示 |
| `days_of_supply <= 7` | `HIGH` | 高风险 | 存在近期断货风险，需立即评估补货 |
| `7 < days_of_supply <= 15` | `MEDIUM` | 中风险 | 需纳入近期补货计划关注 |
| `days_of_supply > 15` | `LOW` | 低风险 | 库存健康 |

---

### 4.4 FBA 智能补货（`FR-REP`）

**目标**：通过可解释的确定性算法计算建议补货量，辅助人工采购决策。

| 需求编号 | 功能名称 | 需求说明 | 优先级 |
| :--- | :--- | :--- | :--- |
| `FR-REP-01` | 补货参数配置 | 支持设置默认/单品级采购周期（`lead_time_days`，默认 15 天）与安全库存天数（`safety_stock_days`，默认 7 天） | P0 |
| `FR-REP-02` | 确定性补货计算引擎 | 根据销量、可售库存、符合条件的在途库存与参数批量/单品计算补货建议 | P0 |
| `FR-REP-03` | 补货计划列表与详情 | 展示建议补货 SKU 列表，弹窗/抽屉展示完整输入参数、公式中间值与最终计算结果 | P0 |
| `FR-REP-04` | 补货状态流转 | 支持 `PENDING`（待处理）→ `CONFIRMED`（已确认）/ `IGNORED`（已忽略）状态切换 | P0 |
| `FR-REP-05` | 补货汇总导出/报告 | 汇总当前待处理/已确认补货计划的总 SKU 数、总建议补货件数与高风险覆盖情况 | P0 |

**确定性补货计算规则与边界约束**：

* **计算公式**：
  $$\text{日均销量} = \frac{\text{最近 30 天有效销量}}{30}$$
  $$\text{目标库存} = \text{日均销量} \times (\text{采购周期天数} + \text{安全库存天数})$$
  $$\text{建议补货量} = \max\left(0,\ \left\lceil \text{目标库存} - \text{当前可售库存} - \text{符合条件的在途库存} \right\rceil\right)$$
* **在途库存抵扣规则**：仅当 `amazon_inventory` 中的在途库存预计在采购周期内到达 FBA 仓库（即使用 `inbound_eligible_qty`，在数据模型中显式记录；若无预计到达时间数据则保守按 0 抵扣并在快照中注明）才允许抵扣。
* **边界保护**：
  * `daily_sales <= 0` 时，不生成常规自动补货计划（或标记原因 `NO_RECENT_SALES` 且建议量为 0）。
  * 库存记录缺失（`INSUFFICIENT_DATA`）时，**跳过自动生成**并记录跳过原因，避免误补。
  * **计算可追溯**：每次计算生成的 `replenishment_plan` 必须持久化参数与中间结果快照（`daily_sales`、`target_stock`、`fulfillable_qty`、`eligible_inbound_qty`）。
  * **安全边界**：V1.0 不直接调用 Amazon 创建货件或自动采购下单接口。

#### 智能补货计算流程

```mermaid
flowchart LR
    A["读取 SKU 库存与有效在途数"] --> B["统计近30天有效销量"]
    B --> C{"数据完整且销量 > 0?"}
    C -- "否" --> SKIP["标记跳过原因, 不生成建议量"]
    C -- "是" --> D["计算日均销量 (销量 / 30)"]
    D --> E["读取 lead_time 与 safety_stock"]
    E --> F["计算目标库存 = 日均销量 * (采购周期 + 安全库存)"]
    F --> G["建议补货量 = max(0, ceil(目标库存 - 可售 - 符合条件在途))"]
    G --> H["写入 replenishment_plan (含完整计算快照)"]
```

---

### 4.5 AI 运营 Agent（`FR-AGT`）

**目标**：通过 LangGraph 将后端经营分析、库存预警与补货计算能力封装为可信、可观测的自然语言助手。

| 需求编号 | 功能名称 | 需求说明 | 优先级 |
| :--- | :--- | :--- | :--- |
| `FR-AGT-01` | 中文自然语言多轮对话 | 支持同一会话内的上下文指代（如“刚才那个缺货最严重的商品建议补多少？”） | P0 |
| `FR-AGT-02` | 业务工具精确调度 | Agent 通过 Function Calling / Tool Calling 路由到 6 个确定性 Python 业务工具 | P0 |
| `FR-AGT-03` | SSE 流式输出 | `POST /api/v1/agent/chat` 通过 `text/event-stream` 实时推送思考进度、工具状态与回复文本 | P0 |
| `FR-AGT-04` | 工具调用状态可视化 | 前端对话气泡上方展示当前调用的工具名称、参数摘要与执行状态（执行中 / 已完成 / 失败） | P1 |
| `FR-AGT-05` | 综合分析报告生成 | 支持一键或自然语言生成结构化 Markdown 库存风险与补货分析报告 | P0 |

**Agent 工具清单与参数契约（6 个核心工具）**：

| 工具名称 | 功能描述 | LLM 可传参数（Pydantic 校验） | 服务端注入参数 |
| :--- | :--- | :--- | :--- |
| `get_sales_summary` | 查询指定时间范围店铺销售汇总 | `days: int = 30` 或 `start_date`, `end_date` | `store_id` |
| `get_top_selling_skus` | 查询销量排行 Top N 商品 | `days: int = 30`, `limit: int = 10` (1~20) | `store_id` |
| `get_inventory_summary` | 查询店铺库存总体概览与各风险等级分布 | 无（或可选 `keyword`） | `store_id` |
| `get_low_stock_products` | 查询高/中风险低库存商品列表 | `risk_level: Literal["HIGH", "MEDIUM", "ALL"] = "ALL"`, `limit: int = 20` | `store_id` |
| `calculate_replenishment` | 计算指定 SKU 或全店需补货商品的建议量 | `sku: Optional[str]`, `lead_time_days: Optional[int]`, `safety_stock_days: Optional[int]` | `store_id` |
| `generate_replenishment_report` | 汇总销售、风险与补货数据生成结构化报告数据 | `days: int = 30`, `lead_time_days: Optional[int]`, `safety_stock_days: Optional[int]` | `store_id` |

**Agent 工程防护原则**：
1. **禁止直连数据库**：Agent 节点与 Tool 函数不得直接拼接 SQL，必须调用后端 `Service` 层方法（复用 REST API 同一套逻辑和口径）。
2. **禁止编造业务数值**：System Prompt 明确约束：若工具返回为空或“数据不足”，必须如实告知用户，严禁估算或捏造销售额、库存数量、补货件数。
3. **上下文与会话持久化方案（MVP 稳健实现）**：
   * 使用 MySQL `agent_conversation` 表保存会话元数据及消息历史（或结合 Redis Checkpointer），避免使用不成熟的第三方 MySQL Checkpointer 驱动带来的异步序列化兼容性风险。

#### Agent 执行与 SSE 推送流程

```mermaid
flowchart TD
    U["用户发送自然语言问题 (POST /agent/chat)"] --> CTX["服务端注入 store_id 与会话历史"]
    CTX --> LG["LangGraph StateGraph (Agent Node)"]
    LG --> DEC{"LLM 判断是否调用工具"}
    DEC -- "需要工具" --> EV1["SSE 推送 event: tool_start"]
    EV1 --> EXEC["执行 Pydantic 校验后的业务 Service"]
    EXEC --> EV2["SSE 推送 event: tool_end (脱敏摘要)"]
    EV2 --> LG
    DEC -- "直接回复/汇总" --> TOK["SSE 流式推送 event: token"]
    TOK --> SAVE["保存本轮消息至 agent_conversation"]
    SAVE --> DONE["SSE 推送 event: done"]
```

---

## 5. 系统架构与接口契约设计

### 5.1 技术栈选型

| 层级 | 技术选型 | 选型说明 |
| :--- | :--- | :--- |
| **前端框架** | React 18 + TypeScript + Vite | 构建速度快，类型安全 |
| **UI 与图表** | Ant Design 5 + ECharts | 契合运营后台表单、表格与双轴趋势图 |
| **后端 API** | Python 3.11 + FastAPI + Pydantic v2 | 原生异步、强类型校验与 OpenAPI 文档 |
| **ORM 与迁移** | SQLAlchemy 2.0 + Alembic | 支持严格事务与可复现表结构迁移 |
| **Agent 编排** | LangGraph + LangChain Core | 支持有状态工具调用循环与 `astream_events` |
| **异步任务** | Celery + Redis | 解耦耗时的平台数据拉取与重试 |
| **数据库** | MySQL 8.0 | 存储核心业务表与唯一幂等约束 |
| **容器部署** | Docker + Docker Compose | 一键拉起全栈服务（含健康检查依赖顺序） |

### 5.2 前端页面规划（6 个核心页面）

1. **登录页（`/login`）**：提供演示账号一键填充与标准 JWT 登录入口，展示当前处于 Demo/Mock 模式说明。
2. **经营总览（`/`）**：顶部 4 张核心 KPI 卡片（总销售额、总订单量、商品数、低库存预警数）、时间筛选器、销售额/订单量趋势 ECharts 折线图、SKU 销量 Top 10 柱状图/排行表、快捷“手动同步数据”入口与同步状态徽标。
3. **商品管理（`/products`）**：商品列表（SKU、ASIN、标题、状态、单价、近 30 天销量/销售额），支持关键字搜索与排序。
4. **库存管理（`/inventory`）**：按 SKU 展示可售、预留、在途（含采购周期内可抵扣在途）、日均销量、可售天数与风险等级标签，支持按风险等级过滤与 SKU/ASIN 搜索。
5. **智能补货（`/replenishment`）**：顶部参数设置区（采购周期、安全库存天数）与“重新计算补货”按钮；补货建议列表支持查看“计算依据详情弹窗”（展示完整公式代入值）以及状态操作（确认 / 忽略）。
6. **AI 运营助手（`/agent`）**：左侧会话列表 + 右侧流式对话区；支持预设快捷提问标签、实时展示工具调用过程卡片（调用中/完成）及结构化 Markdown 报告渲染。

### 5.3 核心 API 与 SSE 协议摘要

* **认证与店铺**：
  * `POST /api/v1/auth/login` — 演示账号登录获取 JWT
  * `GET /api/v1/stores/current` — 获取当前店铺配置及数据模式（`mock` / `sp_api`）
  * `PUT /api/v1/stores/current` — 更新店铺默认采购周期、安全库存天数与模式配置
* **数据同步**：
  * `POST /api/v1/sync/trigger` — 触发 Celery 异步同步任务，返回 `job_id`
  * `GET /api/v1/sync/jobs` — 分页查看历史同步任务状态与异常信息
* **经营分析与商品**：
  * `GET /api/v1/analytics/overview?days=30` (或 `start_date`, `end_date`) — 经营指标卡
  * `GET /api/v1/analytics/trend?days=30` — 每日销售趋势序列
  * `GET /api/v1/analytics/top-skus?days=30&limit=10` — SKU Top 排行
  * `GET /api/v1/products` — 分页查询商品目录及关联销量
* **库存与补货**：
  * `GET /api/v1/inventory` — 库存列表与风险状态（支持 `risk_level`, `keyword` 筛选）
  * `POST /api/v1/replenishment/calculate` — 按传入或默认参数执行补货计算并持久化计划
  * `GET /api/v1/replenishment/plans` — 补货计划列表（含 `calculation_snapshot`）
  * `PATCH /api/v1/replenishment/plans/{plan_id}/status` — 更新状态（`CONFIRMED` / `IGNORED`）
* **AI Agent（SSE 协议）**：
  * `POST /api/v1/agent/chat`（前端使用 `fetch` + `ReadableStream` 解析，避免原生 `EventSource` 不支持 `POST` 和 `Authorization` Header 的限制）
  * 标准 SSE 事件帧：
    * `event: meta` — `{"conversation_id": "..."}`
    * `event: tool_start` — `{"tool": "get_low_stock_products", "input": {...}}`
    * `event: tool_end` — `{"tool": "get_low_stock_products", "status": "success", "summary": "共查出 4 个高风险 SKU"}`
    * `event: token` — `{"content": "..."}`
    * `event: done` — `{"conversation_id": "..."}`
    * `event: error` — `{"message": "..."}`
  * `GET /api/v1/agent/conversations` / `GET /api/v1/agent/conversations/{id}` — 获取历史会话列表与消息回显。

---

## 6. 数据库设计（8 张核心表）

所有业务表均使用 `BIGINT` 主键、`created_at` / `updated_at`（UTC）审计字段，并强制建立店铺外键与幂等唯一约束。

| 序号 | 表名 | 用途 | 关键字段与精度要求 | 关键唯一约束 / 索引 |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `amazon_store` | Amazon 店铺配置 | `store_name`, `seller_id`, `marketplace_id`, `region`, `currency` (`USD`), `sync_mode` (`mock`/`sp_api`), `encrypted_refresh_token`, `default_lead_time_days` (`INT`, 默认 15), `default_safety_stock_days` (`INT`, 默认 7) | `UNIQUE (seller_id, marketplace_id)` |
| 2 | `amazon_product` | 商品主数据 | `store_id`, `sku`, `asin`, `title`, `category`, `price` (`DECIMAL(12,2)`), `status` (`ACTIVE`/`INACTIVE`) | `UNIQUE (store_id, sku)`, `INDEX (store_id, asin)` |
| 3 | `amazon_order` | 订单主表 | `store_id`, `amazon_order_id`, `purchase_date` (`DATETIME`), `order_status`, `order_total` (`DECIMAL(12,2)`), `currency` | `UNIQUE (store_id, amazon_order_id)`, `INDEX (store_id, purchase_date, order_status)` |
| 4 | `amazon_order_item` | 订单商品明细 | `order_id` (`FK`), `store_id`, `amazon_order_item_id`, `sku`, `asin`, `quantity` (`INT`), `item_price` (`DECIMAL(12,2)`) | `UNIQUE (store_id, amazon_order_item_id)`, `INDEX (store_id, sku)` |
| 5 | `amazon_inventory` | FBA 库存快照 | `store_id`, `sku`, `asin`, `fulfillable_qty` (`INT`), `reserved_qty` (`INT`), `inbound_qty` (`INT`), `inbound_eligible_qty` (`INT`, 采购周期内可抵扣在途), `snapshot_at` (`DATETIME`) | `UNIQUE (store_id, sku)` |
| 6 | `sync_job` | 数据同步任务记录 | `store_id`, `sync_mode`, `job_type` (`FULL`/`ORDERS`/`INVENTORY`/`PRODUCTS`), `status` (`PENDING`/`RUNNING`/`SUCCESS`/`FAILED`), `records_synced` (`INT`), `error_message` (`TEXT`), `started_at`, `finished_at` | `INDEX (store_id, created_at)` |
| 7 | `replenishment_plan` | 智能补货计划 | `store_id`, `sku`, `asin`, `lead_time_days`, `safety_stock_days`, `sales_30d`, `daily_sales` (`DECIMAL(10,4)`), `fulfillable_qty`, `eligible_inbound_qty`, `target_stock` (`DECIMAL(12,2)`), `recommended_qty` (`INT`), `status` (`PENDING`/`CONFIRMED`/`IGNORED`), `calculation_snapshot` (`JSON`), `generated_at` | `INDEX (store_id, status, sku)` |
| 8 | `agent_conversation` | Agent 对话会话 | `store_id`, `conversation_uuid`, `title`, `messages_json` (`JSON`, 存储标准化用户/助手/工具调用记录), `last_active_at` | `UNIQUE (conversation_uuid)`, `INDEX (store_id, last_active_at)` |

> **工程说明**：将 `messages_json` 保存在 `agent_conversation` 表中（或搭配 Redis 缓存），使 8 张表即可完成“页面刷新恢复历史对话 + 多轮上下文组装”，同时满足 PRD 第 5 章对 8 张核心表的边界约束。

---

## 7. 非功能性需求（`NFR`）

| 类别 | 需求编号 | 具体工程指标 |
| :--- | :--- | :--- |
| **性能** | `NFR-PERF-01` | 常规分析与列表查询接口 P95 响应时间 < 500ms（单店万级订单规模内，依赖复合索引 `(store_id, purchase_date, order_status)`）；SSE 首字节响应 < 2s（取决于上游 LLM 延迟）。 |
| **安全与脱敏** | `NFR-SEC-01` | `encrypted_refresh_token` 使用 `cryptography.fernet` 加密存储；所有日志拦截并脱敏 Token、API Key；JWT Secret 与加密密钥通过环境变量注入，严禁硬编码进仓库。 |
| **可靠性与幂等** | `NFR-REL-01` | 数据同步与入库采用事务 + `ON DUPLICATE KEY UPDATE` 幂等策略；SP-API 网络请求配备超时控制（connect 5s / read 30s）与指数退避重试。 |
| **可部署性** | `NFR-OPS-01` | 根目录提供 `docker-compose.yml` 与 `.env.example`，执行 `docker compose up -d --build` 后自动完成 DB 健康检查、Alembic 迁移、Mock 初始化（可选 CLI/自动初始化）与前后端启动。 |
| **可测试性** | `NFR-TEST-01` | 核心补货公式、库存风险分级、销售统计口径、数据同步幂等性必须具备可离线运行的 `pytest` 单元测试。 |

---

## 8. 工程实施排期与完成定义（DoD）

### 8.1 7 天敏捷开发排期（严格按 P0 优先）

| 阶段 | 核心交付物 | 风险控制策略 |
| :--- | :--- | :--- |
| **Day 1** | 仓库脚手架、Docker Compose（MySQL 8 / Redis / Backend / Celery / Frontend）、8 张表 ORM 模型与 Alembic 初始迁移、Demo 登录与健康检查 API | Windows 开发环境下，Celery 与 DB 全部跑在 Docker Linux 容器中避免兼容问题 |
| **Day 2** | `AmazonAdapter` 抽象接口、`MockProvider`（生成 60 天连续订单与典型 SKU）、SP-API LWA/客户端骨架（含 429 重试）、Celery 异步同步任务与幂等入库 | 确保 Mock 数据能直接覆盖高/中/低风险、滞销、在途抵扣与缺数据 6 类场景 |
| **Day 3** | 经营分析 Service（总览、趋势、Top 10 SKU）与商品列表 API，完成口径单元测试 | 所有查询强制注入当前 `store_id`，确认总额与明细汇总口径一致 |
| **Day 4** | 库存风险扫描 Service、确定性补货计算引擎、`replenishment_plan` CRUD 与状态流转 API + `pytest` 核心单测 | 补货计算写成纯函数，REST API 与 Agent Tool 共享调用 |
| **Day 5** | LangGraph Agent（6 个 Pydantic 工具 + 防幻觉 System Prompt）、`POST /agent/chat` SSE 流式协议、会话历史持久化 | 优先跑通稳定 Tool Calling 与标准 SSE 帧格式，先用 curl/脚本验证流式输出 |
| **Day 6** | React 前端 6 个页面（Ant Design 布局 + ECharts 图表 + 补货计算弹窗 + `fetch` SSE 流式对话与工具状态卡片） | 登录页极简实现；商品/库存复用表格规范；重兵打磨总览、补货、AI 助手 3 个核心页面 |
| **Day 7** | 全链路 Docker 容器化联调、边界测试、清理敏感配置、编写完善 `README.md`（架构图、一键启动步骤、演示账号、示例提问） | 留足半天处理跨域、Decimal JSON 序列化、时区与 SSE 断流问题 |

### 8.2 MVP 最终验收清单（Definition of Done）

* [ ] `docker compose up -d --build` 可一键拉起 `frontend`、`backend`、`celery-worker`、`mysql`、`redis` 五个服务且均处于健康状态。
* [ ] 系统在无任何 Amazon 真实卖家授权时，可通过 Mock 模式初始化并同步 15+ SKU 与 60 天订单数据，重复点击同步无重复记录。
* [ ] 经营总览页能正确切换近 7 天 / 30 天 / 自定义范围，且有效订单口径（排除已取消订单）前后一致。
* [ ] 库存管理页能准确区分高风险（≤ 7 天）、中风险（7～15 天）、低风险（> 15 天）、无近期销量与数据不足。
* [ ] 智能补货页能依据采购周期、安全库存和符合条件的在途库存计算出精确补货建议，支持查看计算依据并切换状态。
* [ ] AI 运营助手可通过 SSE 流式响应中文提问，正确调用业务工具、展示工具调用状态，不直接查库、不编造数据。
* [ ] SP-API 真实模式具备 LWA Token 加密保存与 429 重试骨架，且界面清晰区分 Mock 模式与 SP-API 模式。
* [ ] `pytest` 核心单元测试全部通过；`README.md` 包含架构图、环境变量说明、启动命令、演示账号及示例 Prompt。
