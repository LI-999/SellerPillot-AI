import { apiRequest, buildQuery } from "./client";
import type { OverviewMetrics, SalesTrend, TopSkus } from "../types/api";

export interface AnalyticsQuery {
  days?: number;
  start_date?: string;
  end_date?: string;
}

function queryString(params: AnalyticsQuery): string {
  return buildQuery({ days: params.days, start_date: params.start_date, end_date: params.end_date });
}

export function getOverview(params: AnalyticsQuery): Promise<OverviewMetrics> {
  return apiRequest<OverviewMetrics>(`/analytics/overview${queryString(params)}`);
}

export function getSalesTrend(params: AnalyticsQuery): Promise<SalesTrend> {
  return apiRequest<SalesTrend>(`/analytics/trend${queryString(params)}`);
}

export function getTopSkus(params: AnalyticsQuery & { limit?: number }): Promise<TopSkus> {
  return apiRequest<TopSkus>(
    `/analytics/top-skus${buildQuery({
      days: params.days,
      start_date: params.start_date,
      end_date: params.end_date,
      limit: params.limit ?? 10
    })}`
  );
}
