export type DecimalValue = string | number;

export interface ApiResponse<T> {
  code: number;
  message: string;
  data: T;
}

export interface PaginatedData<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface LoginUser {
  username: string;
  store_id: number;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: LoginUser;
}

export type SyncMode = "mock" | "sp_api";

export interface MeResponse {
  username: string;
  store_id: number;
  store_name: string;
  sync_mode: SyncMode;
}

export interface Store {
  id: number;
  store_name: string;
  seller_id: string;
  marketplace_id: string;
  region: string;
  currency: string;
  sync_mode: SyncMode;
  has_sp_api_token: boolean;
  default_lead_time_days: number;
  default_safety_stock_days: number;
  last_synced_at: string | null;
  created_at: string;
  updated_at: string;
}

export type SyncJobType = "FULL" | "PRODUCTS" | "ORDERS" | "INVENTORY";
export type SyncJobStatus = "PENDING" | "RUNNING" | "SUCCESS" | "FAILED";

export interface SyncTriggerResponse {
  job_id: number;
  status: SyncJobStatus;
  sync_mode: SyncMode;
  job_type: SyncJobType;
  celery_task_id: string | null;
}

export interface SyncJob {
  id: number;
  store_id: number;
  sync_mode: SyncMode;
  job_type: SyncJobType;
  status: SyncJobStatus;
  celery_task_id: string | null;
  products_synced: number;
  orders_synced: number;
  inventory_synced: number;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface OverviewMetrics {
  total_sales: DecimalValue;
  total_orders: number;
  active_products_count: number;
  low_stock_count: number;
  currency: string;
  sync_mode: SyncMode;
  start_date: string;
  end_date: string;
}

export interface TrendPoint {
  date: string;
  sales_amount: DecimalValue;
  order_count: number;
}

export interface SalesTrend {
  start_date: string;
  end_date: string;
  currency: string;
  points: TrendPoint[];
}

export interface TopSku {
  sku: string;
  asin: string;
  title: string;
  units_sold: number;
  sales_amount: DecimalValue;
  sales_share_pct: DecimalValue;
}

export interface TopSkus {
  start_date: string;
  end_date: string;
  total_sales: DecimalValue;
  items: TopSku[];
}

export interface ProductItem {
  id: number;
  sku: string;
  asin: string;
  title: string;
  category: string | null;
  price: DecimalValue;
  status: string;
  units_sold: number;
  sales_amount: DecimalValue;
}

export type RiskLevel = "HIGH" | "MEDIUM" | "LOW" | "NO_RECENT_SALES" | "INSUFFICIENT_DATA";

export interface InventorySummary {
  total_skus: number;
  high_risk_count: number;
  medium_risk_count: number;
  low_risk_count: number;
  no_recent_sales_count: number;
  insufficient_data_count: number;
  total_fulfillable_qty: number;
  total_reserved_qty: number;
  total_inbound_qty: number;
}

export interface InventoryItem {
  sku: string;
  asin: string;
  title: string;
  fulfillable_qty: number | null;
  reserved_qty: number | null;
  inbound_qty: number | null;
  inbound_eligible_qty: number | null;
  sales_30d: number;
  daily_sales: DecimalValue;
  days_of_supply: number | null;
  risk_level: RiskLevel;
  snapshot_at: string | null;
}

export interface InventoryList extends PaginatedData<InventoryItem> {
  summary: InventorySummary;
}

export type PlanStatus = "PENDING" | "CONFIRMED" | "IGNORED";

export interface ReplenishmentPlan {
  id: number;
  store_id: number;
  sku: string;
  asin: string;
  title: string | null;
  lead_time_days: number;
  safety_stock_days: number;
  sales_30d: number;
  daily_sales: DecimalValue;
  fulfillable_qty: number;
  eligible_inbound_qty: number;
  target_stock: DecimalValue;
  recommended_qty: number;
  status: PlanStatus;
  calculation_snapshot: Record<string, unknown>;
  generated_at: string;
}

export interface ReplenishmentCalculateResult {
  generated_count: number;
  skipped_insufficient_data: number;
  skipped_no_recent_sales: number;
  lead_time_days: number;
  safety_stock_days: number;
  plans: ReplenishmentPlan[];
}

export interface ReplenishmentSummary {
  pending_count: number;
  confirmed_count: number;
  ignored_count: number;
  pending_recommended_qty: number;
  confirmed_recommended_qty: number;
}

export interface ReplenishmentPlanList extends PaginatedData<ReplenishmentPlan> {
  summary: ReplenishmentSummary;
}

export interface ToolCallSummary {
  tool: string;
  status: string;
  input: Record<string, unknown> | null;
  summary: string | null;
}

export interface ConversationMessage {
  role: "user" | "assistant";
  content: string;
  tool_calls: ToolCallSummary[];
  created_at: string;
}

export interface ConversationSummary {
  conversation_uuid: string;
  title: string;
  last_active_at: string;
  created_at: string;
}

export interface ConversationDetail {
  conversation_uuid: string;
  title: string;
  last_active_at: string;
  messages: ConversationMessage[];
}
