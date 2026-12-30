import { getSession, clearSession, setTokens, syncSession } from "@/auth/session";

const BASE = "/api/v1";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly details?: Record<string, unknown>,
  ) {
    super(message);
  }
}

const reach = (url: string, init: RequestInit) =>
  fetch(url, init).catch(() => {
    throw new Error("Không nối được tới máy chủ, kiểm tra mạng rồi thử lại");
  });

let refreshing: Promise<string | null> | null = null;

async function refreshAccessToken(used: string): Promise<string | null> {
  if (!navigator.locks) return refreshOnce(used);
  return await navigator.locks.request("goan-ops-refresh", () => refreshOnce(used));
}

async function refreshOnce(used: string): Promise<string | null> {
  const session = syncSession();
  if (!session) return null;
  if (session.accessToken !== used) return session.accessToken;
  const response = await reach(`${BASE}/ops/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: session.refreshToken }),
  });
  if (response.status >= 500 || response.status === 429) throw await parseError(response);
  if (!response.ok) {
    clearSession();
    return null;
  }
  const data = (await response.json()) as { access_token: string; refresh_token: string };
  setTokens(data.access_token, data.refresh_token);
  return data.access_token;
}

async function parseError(response: Response): Promise<ApiError> {
  let message = `Lỗi ${response.status}`;
  let details: Record<string, unknown> | undefined;
  try {
    const body = await response.json();
    message = body?.error?.message ?? body?.detail?.[0]?.msg ?? message;
    details = body?.error?.details;
  } catch {
  }
  return new ApiError(response.status, message, details);
}

async function send(path: string, init: RequestInit = {}, retry = true): Promise<Response> {
  const session = getSession();
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  if (session) headers.set("Authorization", `Bearer ${session.accessToken}`);

  const response = await reach(`${BASE}${path}`, { ...init, headers });

  if (response.status === 401 && retry && session && !/^\/ops\/auth\/(login|refresh|logout)/.test(path)) {
    refreshing = refreshing ?? refreshAccessToken(session.accessToken).finally(() => (refreshing = null));
    const token = await refreshing;
    if (token) return send(path, init, false);
    throw new ApiError(401, "Phiên làm việc đã hết hạn, đăng nhập lại");
  }
  if (!response.ok) throw await parseError(response);
  return response;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await send(path, init);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown, onceKey?: string) =>
    request<T>(path, { method: "POST", body: JSON.stringify(body ?? {}), headers: onceKey ? { "Idempotency-Key": onceKey } : undefined }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: JSON.stringify(body ?? {}) }),
  upload: <T>(path: string, body: FormData) => request<T>(path, { method: "POST", body }),
  blob: async (path: string) => (await send(path)).blob(),
  delete: <T>(path: string) => request<T>(path, { method: "DELETE" }),
};
