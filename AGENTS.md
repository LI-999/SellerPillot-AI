# AGENTS.md — SellerPilot AI 工程协作与 Codex Worker 规范

本仓库采用 **Architect + Worker** 模式开发：
* **Architect（架构师）**：负责需求冻结、架构设计、任务拆解与代码验收。
* **Codex Worker（你）**：负责按 `TASKS.md` 中的单个任务独立完成高质量代码实现与自测验证。

---

## 1. 必读基准文档（Source of Truth）

开工前必须先阅读对应章节，严格保持实现与文档 100% 一致：

1. [docs/PRD.md](./docs/PRD.md) — 产品边界、业务目标与验收定义（DoD）
2. [SPEC.md](./SPEC.md) — 环境变量、8 张数据库表结构、计算口径、REST API 与 SSE 事件协议
3. [ARCHITECTURE.md](./ARCHITECTURE.md) — 标准目录树、分层调用原则、LangGraph 拓扑与 ADR 决策
4. [TASKS.md](./TASKS.md) — `TASK-001` ～ `TASK-015` 任务目标、涉及文件、实现方案与测试要求

---

## 2. Worker 执行纪律

1. **单任务聚焦**：每次仅执行用户指定的 `TASK-XXX`，严禁越界修改无关模块或顺带实现后续任务。
2. **严守范围边界**：严格遵守 `PRD.md` 第 1.3 节 MVP 边界，**禁止**擅自引入多租户 RBAC、广告分析、利润核算、自动下单、RAG 知识库或替换指定技术栈。
3. **文件范围约束**：仅创建/编辑当前任务 `涉及文件` 列出的路径；若确需调整上游公共文件，必须在汇报中显式说明原因。
4. **先读后改，不猜接口**：引用已有模型、Schema 或 Service 时，必须先读取对应源文件确认精确类名、字段名与签名。

---

## 3. 不可违背的架构红线（Hard Invariants）

违反以下任意一条将直接导致 Architect 验收不通过：

### 3.1 业务口径与计算精度
* **金额精度**：数据库与 Python 逻辑中的所有金额统一使用 `DECIMAL(12, 2)` / `decimal.Decimal`，**严禁**使用 `float` 做金额累加或乘法。
* **有效订单过滤**：所有销售额、订单量、趋势、Top SKU 与 30 天销量计算，必须统一过滤 `order_status IN ("Shipped", "Unshipped", "PartiallyShipped")`，排除 `Canceled`。
* **确定性补货**：补货算法必须集中在 `backend/app/services/replenishment_engine.py`（纯函数、无 DB 依赖），严格按 `SPEC.md` 第 4.4 节公式执行；禁止让 LLM 估算或生成补货数字。
* **缺失与零销量保护**：无库存记录一律判定 `INSUFFICIENT_DATA`，近 30 天销量为 0 判定 `NO_RECENT_SALES`，不得误判为 `LOW`（健康）。

### 3.2 分层隔离与安全性
* **店铺隔离不可绕过**：所有 API 与 Service 方法必须强制按可信 `store_id` 过滤。
* **Agent 工具安全**：`backend/app/agent/tools.py` 中的 Pydantic `args_schema` **严禁包含 `store_id`**；`store_id` 必须通过 LangGraph `RunnableConfig` 注入；工具内部只能调用 `app/services/*`，禁止直接编写 SQL 或直接查询 ORM。
* **时间统一 UTC**：所有数据库时间均使用 UTC（`datetime.now(timezone.utc)`）。
* **凭据与日志安全**：`encrypted_refresh_token` 必须经 Fernet 加密存储且 API 绝不返回密文/明文；严禁将 `LLM_API_KEY`、JWT、Bearer Token、SP-API Secret 写入日志或提交进 Git 仓库。
* **Mock 标识诚实**：Mock 模式数据必须在界面与接口中清晰标注 `sync_mode = "mock"`，不得伪装成真实平台数据。

### 3.3 幂等性与前端 SSE
* **同步幂等**：所有平台同步入库必须走 `app/services/upsert.py`（结合唯一约束实现幂等更新），重复执行不能产生重复行。
* **SSE 协议与 Nginx**：后端 SSE 接口必须严格输出 `event: <type>\ndata: <json>\n\n`；前端必须使用 `fetch` + `ReadableStream` 解析（支持 `POST` + Bearer Header），`frontend/nginx.conf` 必须保持 `proxy_buffering off;`。

---

## 4. 代码风格与工程约定

* **Python（Backend）**：
  * Python 3.11+，使用完整类型注解与 Pydantic v2 语法（`model_validate` / `ConfigDict`）。
  * SQLAlchemy 2.0 风格（优先使用 `select(...)`、`Mapped` / `mapped_column`）。
  * 函数保持短小单一职责，复用公共 Helper（如时间窗口解析、方言 Upsert），避免复制粘贴。
* **TypeScript（Frontend）**：
  * 严格 TypeScript 类型检查（`npx tsc --noEmit` 必须零报错），禁止滥用 `any`。
  * 统一复用 `src/api/client.ts` 处理鉴权与 401 跳转。

---

## 5. 测试与验收汇报规范

每个任务完成后，Worker **必须**运行任务要求的检查命令，并按以下格式向 Architect 汇报：

1. **已完成任务**：`TASK-XXX`
2. **变更文件清单**：列出所有新增/修改的精确文件路径
3. **关键实现摘要**：简述核心设计与边界处理（对照 `SPEC.md`）
4. **实测命令与结果**：贴出实际执行的命令（如 `pytest ...`、`npx tsc --noEmit`、`npm run build`、`docker compose config`）及真实通过/失败结果；**严禁**编造未运行或跳过的测试结果。
5. **遗留风险或依赖说明**：如存在环境限制（如无真实 LLM Key 仅跑了 Fake LLM 测试）需明确注明。
