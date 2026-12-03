import { apiRequest, buildQuery } from "./client";
import type {
  PlanStatus,
  ReplenishmentCalculateResult,
  ReplenishmentPlan,
  ReplenishmentPlanList
} from "../types/api";

export interface ReplenishmentCalculateRequest {
  sku?: string;
  lead_time_days?: number;
  safety_stock_days?: number;
}

export interface ReplenishmentPlanQuery {
  status?: PlanStatus;
  keyword?: string;
  page?: number;
  page_size?: number;
}

export function calculateReplenishment(
  payload: ReplenishmentCalculateRequest
): Promise<ReplenishmentCalculateResult> {
  return apiRequest<ReplenishmentCalculateResult>("/replenishment/calculate", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function listReplenishmentPlans(
  params: ReplenishmentPlanQuery
): Promise<ReplenishmentPlanList> {
  return apiRequest<ReplenishmentPlanList>(
    `/replenishment/plans${buildQuery({
      status: params.status,
      keyword: params.keyword,
      page: params.page ?? 1,
      page_size: params.page_size ?? 20
    })}`
  );
}

export function updatePlanStatus(
  planId: number,
  status: Exclude<PlanStatus, "PENDING">
): Promise<ReplenishmentPlan> {
  return apiRequest<ReplenishmentPlan>(`/replenishment/plans/${planId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status })
  });
}
