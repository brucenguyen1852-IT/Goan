/**
 * Danh sách hội thoại và số tin chưa đọc, một bản cho cả app: huy hiệu trên thanh menu, nút nhắn tin
 * trong chuyến và danh sách yêu cầu hỗ trợ đều đọc từ đây.
 */
import { useEffect } from "react";
import { AppState } from "react-native";
import type { Api } from "./api";
import { useRealtime } from "./realtime";
import { useSession } from "./session";
import { create } from "./store";
import type { Conversation } from "./types";

export const useChats = create<{ list: Conversation[] }>(() => ({ list: [] }));
export const unreadOfTrip = (list: Conversation[], tripId?: string) => (tripId ? list.find((c) => c.trip_id === tripId)?.unread_count ?? 0 : 0);
export const unreadSupport = (list: Conversation[]) => list.reduce((n, c) => n + (c.kind === "support" ? c.unread_count : 0), 0);

let busy = false;
export async function syncChats(api: Api): Promise<void> {
  if (busy || !useSession.getState().accessToken) return;
  busy = true;
  try {
    useChats.setState({ list: await api.get<Conversation[]>("/chat/conversations") });
  } catch { /* mất mạng: giữ số cũ */ } finally {
    busy = false;
  }
}

/** Đặt một lần ở gốc app. */
export function ChatWatch({ api }: { api: Api }) {
  const signedIn = useSession((s) => !!s.accessToken);
  useRealtime((m) => { if (m.type === "chat.message") syncChats(api); });
  useEffect(() => {
    if (!signedIn) return useChats.setState({ list: [] });
    syncChats(api);
    const t = setInterval(() => { if (AppState.currentState === "active") syncChats(api); }, 20_000);
    const sub = AppState.addEventListener("change", (s) => { if (s === "active") syncChats(api); });
    return () => { clearInterval(t); sub.remove(); };
  }, [signedIn]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}
