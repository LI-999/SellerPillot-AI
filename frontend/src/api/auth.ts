import { apiRequest } from "./client";
import type { LoginResponse, MeResponse } from "../types/api";

export function login(username: string, password: string): Promise<LoginResponse> {
  return apiRequest<LoginResponse>("/auth/login", {
    method: "POST",
    auth: false,
    body: JSON.stringify({ username, password })
  });
}

export function getMe(): Promise<MeResponse> {
  return apiRequest<MeResponse>("/auth/me");
}
