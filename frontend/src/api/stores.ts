import { apiRequest } from "./client";
import type { Store } from "../types/api";

export function getCurrentStore(): Promise<Store> {
  return apiRequest<Store>("/stores/current");
}
