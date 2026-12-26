import { tr } from "./i18n";
/**
 * Tầng gọi API cho app di động.
 *
 * - Mỗi app gọi đúng "audience" của mình: /api/v1/rider/... hoặc /api/v1/driver/... (backend
 *   tách đường dẫn theo đối tượng, token khách không gọi được API tài xế).
 * - Access token 15 phút. Gặp 401 thì làm mới MỘT lần rồi phát lại. Backend xoay vòng refresh
 *   token nên chỉ được có đúng một lần refresh chạy cùng lúc — biến `refreshing` giữ ràng buộc đó
 *   (cùng lý do như apps/customer-web/src/api/client.ts).
 * - Mọi lệnh tạo tiền hoặc bản ghi không hoàn tác được gửi kèm Idempotency-Key: mất sóng, bấm lại
 *   thì backend phát lại kết quả cũ thay vì tạo chuyến thứ hai.
 */
import { useSession } from "./session";
import type { Audience } from "./types";

// Trên trình duyệt gọi cùng origin (Metro chuyển tiếp /api sang backend, xem metro.config.js).
const WEB_ORIGIN = typeof window !== "undefined" && window.location?.origin?.startsWith("http") ? window.location.origin : null;
// Trên web LUÔN dùng cùng origin: gọi thẳng cổng 8000 sẽ bị trình duyệt chặn (backend chưa bật CORS).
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
    const res = await fetch(`${API_BASE}/api/v1/public/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    // Máy chủ đang bận hay đang khởi động lại không có nghĩa là phiên đã chết.
    if (res.status >= 500 || res.status === 429) return null;
    if (!res.ok) {
      await clear();
      return null;
    }
    const data = (await res.json()) as { access_token: string; refresh_token: string };
    await setTokens(data.access_token, data.refresh_token);
    return data.access_token;
  } catch {
    // Mất sóng đúng lúc làm mới token: giữ phiên lại. Xoá ở đây là đá tài xế ra màn đăng nhập giữa chuyến.
    return null;
  }
}

/**
 * Lấy access token mới khi một lời gọi ngoài `createApi` (tải ảnh qua XHR) bị 401. Dùng chung biến
 * `refreshing` để không bao giờ có hai lần refresh song song (token xoay vòng).
 */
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
    /* thân không phải JSON */
  }
  return new ApiError(res.status, message, code, details);
}

export function uuid(): string {
  // Đủ ngẫu nhiên cho Idempotency-Key và client_msg_id; không dùng cho bảo mật.
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

export function createApi(audience: Audience) {
  async function request<T>(path: string, init: RequestInit & { idempotent?: boolean | string } = {}, retry = true): Promise<T> {
    const { accessToken } = useSession.getState();
    const headers = new Headers(init.headers);
    headers.set("Content-Type", "application/json");
    if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
    if (init.idempotent) headers.set("Idempotency-Key", typeof init.idempotent === "string" ? init.idempotent : uuid());
    let res: Response;
    try {
      // Đăng nhập và tra QR đối tác là API công khai (/api/v1/public/...), còn lại theo audience.
      // Riêng đăng xuất máy khác cần phiên đang dùng nên nằm ở bề mặt của từng app.
      const scope = (path.startsWith("/auth/") && path !== "/auth/logout-others") || path.startsWith("/partners/") ? "public" : audience;
      res = await fetch(`${API_BASE}/api/v1/${scope}${path}`, { ...init, headers });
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
    post: <T>(path: string, body?: unknown, opts: { idempotent?: boolean | string } = {}) =>
      request<T>(path, { method: "POST", body: JSON.stringify(body ?? {}), idempotent: opts.idempotent }),
    del: <T>(path: string, body?: unknown) => request<T>(path, { method: "DELETE", body: JSON.stringify(body ?? {}) }),
    put: <T>(path: string, body?: unknown) => request<T>(path, { method: "PUT", body: JSON.stringify(body ?? {}) }),
  };
}

export type Api = ReturnType<typeof createApi>;

/** URL WebSocket — gọi lại mỗi lần nối để luôn dùng access token mới nhất. */
export function wsUrl(): string {
  const token = useSession.getState().accessToken ?? "";
  // Trên web, Metro chỉ chuyển tiếp HTTP; WebSocket nối thẳng tới backend (không vướng CORS).
  const base = process.env.EXPO_PUBLIC_WS_URL
    ?? (WEB_ORIGIN ? `ws://${window.location.hostname}:8000` : API_BASE.replace(/^http/, "ws"));
  return `${base}/ws?token=${encodeURIComponent(token)}`;
}
