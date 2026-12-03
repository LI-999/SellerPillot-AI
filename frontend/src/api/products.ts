import { apiRequest, buildQuery } from "./client";
import type { PaginatedData, ProductItem } from "../types/api";

export interface ProductQuery {
  keyword?: string;
  days?: number;
  page?: number;
  page_size?: number;
}

export function listProducts(params: ProductQuery): Promise<PaginatedData<ProductItem>> {
  return apiRequest<PaginatedData<ProductItem>>(
    `/products${buildQuery({
      keyword: params.keyword,
      days: params.days ?? 30,
      page: params.page ?? 1,
      page_size: params.page_size ?? 20
    })}`
  );
}
