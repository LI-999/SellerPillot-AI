import { apiRequest, buildQuery } from "./client";
import type { InventoryList, RiskLevel } from "../types/api";

export interface InventoryQuery {
  risk_level?: RiskLevel;
  keyword?: string;
  page?: number;
  page_size?: number;
}

export function listInventory(params: InventoryQuery): Promise<InventoryList> {
  return apiRequest<InventoryList>(
    `/inventory${buildQuery({
      risk_level: params.risk_level,
      keyword: params.keyword,
      page: params.page ?? 1,
      page_size: params.page_size ?? 20
    })}`
  );
}
