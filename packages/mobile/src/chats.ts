import { useEffect } from "react";
import { AppState } from "react-native";
import type { Api } from "./api";
import { pollDue, useRealtime } from "./realtime";
import { useSession } from "./session";
import { create } from "./store";
import type { Conversation } from "./types";

export const useChats = create<{ list: Conversation[] }>(() => ({ list: [] }));
export const unreadOfTrip = (list: Conversation[], tripId?: string) => (tripId ? list.find((c) => c.trip_id === tripId)?.unread_count ?? 0 : 0);
export const unreadSupport = (list: Conversation[]) => list.reduce((n, c) => n + (c.kind === "support" ? c.unread_count : 0), 0);

let busy = false;
let again = false;
let syncedAt = 0;
export async function syncChats(api: Api): Promise<void> {
  if (!useSession.getState().accessToken) return;
  if (busy) { again = true; return; }
  busy = true;
  const began = Date.now();
  try {
    useChats.setState({ list: await api.get<Conversation[]>("/chat/conversations") });
    syncedAt = began;
  } catch { syncedAt = 0; } finally {
    busy = false;
    if (again) { again = false; syncChats(api); }
  }
}

export function ChatWatch({ api }: { api: Api }) {
  const signedIn = useSession((s) => !!s.accessToken);
  useRealtime((m) => { if (m.type === "chat.message") syncChats(api); });
  useEffect(() => {
    if (!signedIn) return useChats.setState({ list: [] });
    syncChats(api);
    const t = setInterval(() => { if (AppState.currentState === "active" && pollDue(syncedAt, 120_000)) syncChats(api); }, 20_000);
    const sub = AppState.addEventListener("change", (s) => { if (s === "active") syncChats(api); });
    return () => { clearInterval(t); sub.remove(); };
  }, [signedIn]);
  return null;
}
