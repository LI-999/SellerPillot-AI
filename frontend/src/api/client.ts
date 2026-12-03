import type { ApiResponse } from "../types/api";

const TOKEN_KEY = "sellerpilot_token";

export class ApiError extends Error {
  readonly code: number;
  readonly status: number;
  readonly detail: unknown;

  constructor(message: string, status: number, code = 5000, detail: unknown = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

export function getToken(): string | null {
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}

function redirectToLogin(): void {
  if (!window.location.pathname.endsWith("/login")) {
    window.location.assign("/login");
  }
}

interface RequestOptions extends RequestInit {
  auth?: boolean;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { auth = true, ...requestOptions } = options;
  const headers = new Headers(requestOptions.headers);
  if (requestOptions.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (auth) {
    const token = getToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }

  const response = await fetch(`/api/v1${path}`, { ...requestOptions, headers });
  if (response.status === 401) {
    clearToken();
    if (path !== "/auth/login") {
      redirectToLogin();
    }
  }

  const payload = (await response.json().catch(() => null)) as
    | (ApiResponse<T> & { detail?: unknown })
    | null;
  if (!response.ok || payload === null) {
    throw new ApiError(
      payload?.message || `请求失败 (${response.status})`,
      response.status,
      payload?.code ?? response.status * 10,
      payload?.detail
    );
  }
  return payload.data;
}

export function buildQuery(params: Record<string, string | number | undefined | null>): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  });
  const query = search.toString();
  return query ? `?${query}` : "";
}
