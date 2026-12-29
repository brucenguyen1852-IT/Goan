import { tr } from "./i18n";
import { useSession } from "./session";
import type { Audience } from "./types";

const READ_TIMEOUT = 20_000;
const WRITE_TIMEOUT = 60_000;

async function fetchWithin(url: string, init: RequestInit, ms: number): Promise<Response> {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), ms);
  try {
    return await fetch(url, { ...init, signal: stop.signal });
  } finally {
    clearTimeout(timer);
  }
}

const WEB_ORIGIN = typeof window !== "undefined" && window.location?.origin?.startsWith("http") ? window.location.origin : null;
export const API_BASE = (WEB_ORIGIN ?? process.env.EXPO_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(readonly status: number, message: string, readonly code?: string, readonly details?: unknown) {
    super(message);
  }
}

let refreshing: Promise<string | null> | null = null;

async function refresh(audience: Audience): Promise<string | null> {
  const { refreshToken, setTokens, clear } = useSession.getState();
  if (!refreshToken) return null;
  try {
    const res = await fetchWithin(`${API_BASE}/api/v1/public/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    }, READ_TIMEOUT);
    if (res.status >= 500 || res.status === 429) return null;
    if (!res.ok) {
      await clear();
      return null;
    }
    const data = (await res.json()) as { access_token: string; refresh_token: string };
    await setTokens(data.access_token, data.refresh_token);
    return data.access_token;
  } catch {
    return null;
  }
}

export async function freshToken(): Promise<string | null> {
  refreshing ??= refresh("driver").finally(() => { refreshing = null; });
  return refreshing;
}

async function toError(res: Response): Promise<ApiError> {
  let message = res.status >= 500 ? tr("Máy chủ đang bận. Thử lại sau ít phút.") : tr("Lỗi {0}", res.status);
  let code: string | undefined;
  let details: unknown;
  try {
    const body = await res.json();
    message = body?.error?.message ?? body?.detail?.[0]?.msg ?? message;
    code = body?.error?.code;
    details = body?.error?.details;
  } catch {
  }
  return new ApiError(res.status, message, code, details);
}

export function uuid(): string {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

export function createApi(audience: Audience) {
  async function request<T>(path: string, init: RequestInit & { idempotent?: boolean | string; timeoutMs?: number } = {}, retry = true): Promise<T> {
    const { accessToken } = useSession.getState();
    const headers = new Headers(init.headers);
    headers.set("Content-Type", "application/json");
    if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
    if (init.idempotent) headers.set("Idempotency-Key", typeof init.idempotent === "string" ? init.idempotent : uuid());
    let res: Response;
    try {
      const scope = (path.startsWith("/auth/") && path !== "/auth/logout-others") || path.startsWith("/partners/") ? "public" : audience;
      res = await fetchWithin(`${API_BASE}/api/v1/${scope}${path}`, { ...init, headers }, init.timeoutMs ?? (init.method && init.method !== "GET" ? WRITE_TIMEOUT : READ_TIMEOUT));
    } catch {
      throw new ApiError(0, tr("Không có kết nối mạng. Kiểm tra sóng rồi thử lại."));
    }
    if (res.status === 401 && retry && accessToken && !path.startsWith("/auth/")) {
      refreshing = refreshing ?? refresh(audience).finally(() => (refreshing = null));
      if (await refreshing) return request<T>(path, init, false);
      if (useSession.getState().refreshToken) throw new ApiError(0, tr("Không có kết nối mạng. Kiểm tra sóng rồi thử lại."));
      throw new ApiError(401, tr("Phiên đăng nhập đã hết hạn. Đăng nhập lại."));
    }
    if (!res.ok) throw await toError(res);
    if (res.status === 204) return undefined as T;
    return (await res.json()) as T;
  }
  return {
    get: <T>(path: string) => request<T>(path),
    post: <T>(path: string, body?: unknown, opts: { idempotent?: boolean | string; timeoutMs?: number } = {}) =>
      request<T>(path, { method: "POST", body: JSON.stringify(body ?? {}), idempotent: opts.idempotent, timeoutMs: opts.timeoutMs }),
    del: <T>(path: string, body?: unknown) => request<T>(path, { method: "DELETE", body: JSON.stringify(body ?? {}) }),
    put: <T>(path: string, body?: unknown) => request<T>(path, { method: "PUT", body: JSON.stringify(body ?? {}) }),
  };
}

export type Api = ReturnType<typeof createApi>;

export function wsUrl(): string {
  const token = useSession.getState().accessToken ?? "";
  const base = process.env.EXPO_PUBLIC_WS_URL
    ?? (WEB_ORIGIN ? `ws://${window.location.hostname}:8000` : API_BASE.replace(/^http/, "ws"));
  return `${base}/ws?token=${encodeURIComponent(token)}`;
}
