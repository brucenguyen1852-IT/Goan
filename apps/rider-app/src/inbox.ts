import { create, pollDue, tr, useSession, type InboxItem, type InboxScreen } from "@goan/mobile";
import type { Href } from "expo-router";
import { Platform } from "react-native";
import { api } from "@/api";

export const useInbox = create<{ unread: number; opened: string[] }>(() => ({ unread: 0, opened: [] }));

let askedAt = 0;
let turn = 0;

export async function askUnread(force = false): Promise<void> {
  if (!useSession.getState().accessToken || (!force && !pollDue(askedAt, 60_000))) return;
  const mine = ++turn;
  askedAt = Date.now();
  try {
    const { unread } = await api.get<{ unread: number }>("/inbox/unread");
    if (mine === turn) useInbox.setState({ unread });
  } catch {
    if (mine === turn) askedAt = 0;
  }
}

export async function markSeen(): Promise<void> {
  turn++;
  await api.post("/inbox/seen");
  useInbox.setState({ unread: 0 });
}

useSession.subscribe(() => {
  if (useSession.getState().accessToken || !askedAt) return;
  askedAt = 0;
  turn++;
  useInbox.setState({ unread: 0, opened: [] });
});

export const SCREENS: Record<InboxScreen, { to: string; label: () => string }> = {
  search: { to: "/search", label: () => tr("Đặt tài xế") },
  promotions: { to: "/promotions", label: () => tr("Xem ưu đãi") },
  errand: { to: "/errand", label: () => tr("Đưa xe đi việc") },
  referral: { to: "/referral", label: () => tr("Giới thiệu bạn bè") },
  membership: { to: "/membership", label: () => tr("Xem gói hội viên") },
  hourly: { to: "/hourly", label: () => tr("Thuê theo giờ") },
  party: { to: "/party", label: () => tr("Xem gói tiệc") },
};

export function actionOf(item: InboxItem): { to: Href; label: string } | null {
  const found = item.screen ? SCREENS[item.screen] : null;
  if (!found) return null;
  return { to: found.to as Href, label: item.screen === "promotions" && item.promo_code && !item.code_over ? tr("Dùng mã này") : found.label() };
}

export async function copyText(text: string): Promise<boolean> {
  try {
    if (Platform.OS === "web") await navigator.clipboard.writeText(text);
    else (require("react-native") as { Clipboard: { setString: (t: string) => void } }).Clipboard.setString(text);
    return true;
  } catch {
    return false;
  }
}
