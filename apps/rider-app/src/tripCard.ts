import { requireOptionalNativeModule } from "expo";
import * as Notifications from "expo-notifications";
import { useEffect } from "react";
import { Platform } from "react-native";
import { api } from "@/api";

type Card = Record<string, string>;
interface TripCardModule {
  end(tripId: string): Promise<void>;
  allow(on: boolean): Promise<void>;
  show?(card: Card, withToken: boolean): Promise<void>;
  addListener?(event: "onToken", listener: (e: { tripId: string; token: string }) => void): { remove(): void };
}

const CARD = requireOptionalNativeModule<TripCardModule>("TripCard");
export const CARD_SUPPORT = Platform.OS === "android" && CARD ? "live" : "replace";

export const allowCards = (on: boolean): void => { CARD?.allow(on).catch(() => undefined); };

const sync = (tripId: string, token?: string) => api.post<Card | null>(`/trips/${tripId}/live-activity`, token ? { token } : {});

if (Platform.OS === "ios") CARD?.addListener?.("onToken", (e) => { sync(e.tripId, e.token).catch(() => undefined); });

const refresh = (tripId: string) => sync(tripId).then((card) => (card ? CARD?.show?.(card, true) : CARD?.end(tripId))).catch(() => undefined);

export function syncCard(tripId: string | undefined): void {
  if (Platform.OS !== "ios" || !CARD?.show) return;
  if (tripId) void refresh(tripId);
  else CARD.allow(false).catch(() => undefined);
}

async function clear(tripId: string): Promise<void> {
  await CARD?.end(tripId);
  const shown = await Notifications.getPresentedNotificationsAsync();
  await Promise.all(shown.filter((n) => n.request.identifier.includes(`trip-${tripId}`)).map((n) => Notifications.dismissNotificationAsync(n.request.identifier)));
}

export function useTripCard(tripId: string, tracking: boolean, ended: boolean, stamp: string): void {
  useEffect(() => {
    if (Platform.OS === "web") return;
    if (ended) clear(tripId).catch(() => undefined);
    else if (tracking && Platform.OS === "ios" && CARD?.show) void refresh(tripId);
  }, [tripId, tracking, ended, stamp]);
}
