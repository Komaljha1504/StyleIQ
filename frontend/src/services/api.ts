import type { ApiErrorBody } from "../types/api";

const BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "") + "/api/v1";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: Record<string, unknown> = {},
  ) {
    super(message);
  }
}

type Unauthorized = () => void;
let onUnauthorized: Unauthorized | null = null;
export function setUnauthorizedHandler(handler: Unauthorized | null) {
  onUnauthorized = handler;
}

export function mediaUrl(path: string | null | undefined): string | undefined {
  if (!path) return undefined;
  return (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "") + path;
}

async function request<T>(method: string, path: string, body?: unknown, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  // Custom header required by the API for cookie-authenticated writes (CSRF defence).
  if (method !== "GET") headers["X-StyleIQ-Client"] = "web";
  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  let response: Response;
  try {
    response = await fetch(BASE + path, { method, headers, body: payload, credentials: "include", ...init });
  } catch {
    throw new ApiError(0, "network_error", "Can't reach StyleIQ. Check your connection and try again.");
  }
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) {
    const err = (data as ApiErrorBody | null)?.error;
    if (response.status === 401 && onUnauthorized && !path.startsWith("/auth/login")) onUnauthorized();
    throw new ApiError(response.status, err?.code ?? "http_error", err?.message ?? response.statusText, err?.details);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body),
  patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, body),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, body),
  delete: <T>(path: string, body?: unknown) => request<T>("DELETE", path, body),
};

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const errors = error.details?.errors as { msg: string; loc: string[] }[] | undefined;
    if (errors?.length) return errors.map((e) => e.msg.replace(/^Value error, /, "")).join(". ");
    return error.message;
  }
  return error instanceof Error ? error.message : "Something went wrong";
}
