import { useEffect, useRef } from "react";
import { RealtimeClient, type RealtimeMessage } from "@goan/realtime-client";
import { wsUrl } from "./api";
import { useSession } from "./session";

/**
 * Một kết nối WebSocket cho cả app, sống theo phiên đăng nhập. Màn hình nào cần sự kiện thì
 * đăng ký handler; client dùng chung lo việc nối lại lùi dần và xếp hàng khi mất mạng.
 */
let client: RealtimeClient | null = null;
const listeners = new Set<(m: RealtimeMessage) => void>();

export function ensureRealtime(): RealtimeClient {
  if (!client) {
    client = new RealtimeClient({
      url: wsUrl,
      onEvent: (m) => listeners.forEach((fn) => fn(m)),
    });
    client.connect();
  }
  return client;
}

export function closeRealtime(): void {
  client?.close();
  client = null;
}

export function sendRealtime(message: RealtimeMessage): void {
  ensureRealtime().send(message);
}

export function useRealtime(handler: (m: RealtimeMessage) => void): void {
  const ref = useRef(handler);
  ref.current = handler;
  const signedIn = useSession((s) => !!s.accessToken);
  useEffect(() => {
    if (!signedIn) return;
    ensureRealtime();
    const fn = (m: RealtimeMessage) => ref.current(m);
    listeners.add(fn);
    return () => {
      listeners.delete(fn);
    };
  }, [signedIn]);
}
