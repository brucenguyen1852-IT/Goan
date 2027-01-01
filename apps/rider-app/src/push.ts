import { retryLogouts, tr } from "@goan/mobile";
import Constants from "expo-constants";
import * as Notifications from "expo-notifications";
import { useRouter, type Href } from "expo-router";
import { useEffect } from "react";
import { Alert, Linking, Platform } from "react-native";
import { api } from "@/api";
import { askUnread } from "@/inbox";
import { CARD_SUPPORT, allowCards } from "@/tripCard";
import { useRider } from "@/store";

Notifications.setNotificationHandler({
  handleNotification: async (n) => {
    const data = n.request.content.data;
    const live = data?.type === "trip_live";
    return { shouldShowBanner: !live, shouldShowList: true, shouldPlaySound: !live && data?.quiet !== "1", shouldSetBadge: false };
  },
});

async function register(): Promise<void> {
  if (Platform.OS === "web") return;
  if (Platform.OS === "android") {
    await Notifications.setNotificationChannelAsync("trip", {
      name: tr("Chuyến đi"),
      importance: Notifications.AndroidImportance.MAX,
      sound: "default",
      vibrationPattern: [0, 300, 200, 300],
    });
    await Notifications.setNotificationChannelAsync("offers", { name: tr("Ưu đãi"), importance: Notifications.AndroidImportance.DEFAULT });
    await Notifications.setNotificationChannelAsync("trip-live", {
      name: tr("Theo dõi chuyến"),
      importance: Notifications.AndroidImportance.LOW,
      lockscreenVisibility: Notifications.AndroidNotificationVisibility.PUBLIC,
      showBadge: false,
    });
    await Notifications.setNotificationChannelAsync("quiet", { name: tr("Báo nhẹ ban đêm"), importance: Notifications.AndroidImportance.LOW });
  }
  let { status } = await Notifications.getPermissionsAsync();
  if (status !== "granted") status = (await Notifications.requestPermissionsAsync()).status;
  if (status !== "granted") return;
  let token: string;
  if (Platform.OS === "android" && Constants.executionEnvironment !== "storeClient") {
    token = (await Notifications.getDevicePushTokenAsync()).data as string;
  } else {
    const projectId = (Constants.expoConfig?.extra as { eas?: { projectId?: string } } | undefined)?.eas?.projectId;
    token = (await Notifications.getExpoPushTokenAsync(projectId ? { projectId } : undefined)).data;
  }
  await api.post("/notifications/devices", { token, platform: Platform.OS, card: CARD_SUPPORT });
}

export async function pushBlocked(): Promise<boolean> {
  if (Platform.OS === "web") return false;
  if ((await Notifications.getPermissionsAsync()).status !== "granted") return true;
  if (Platform.OS !== "android") return false;
  return (await Notifications.getNotificationChannelAsync("offers"))?.importance === Notifications.AndroidImportance.NONE;
}

const OFFER_SCREENS = new Map<string | undefined, Href>([["promotions", "/promotions"], ["referral", "/referral"], ["errand", "/errand"], ["home", "/(tabs)"]]);

const opened = new Set<string>();

export function usePushRegistration(ready: boolean, signedIn: boolean): void {
  const router = useRouter();
  useEffect(() => {
    if (!ready) return;
    retryLogouts();
    allowCards(signedIn);
    if (!signedIn && Platform.OS !== "web") Notifications.dismissAllNotificationsAsync().catch(() => undefined);
  }, [ready, signedIn]);
  useEffect(() => {
    if (!ready || !signedIn) return;
    register().catch(() => undefined);
    const open = (r: Notifications.NotificationResponse) => {
      if (opened.has(r.notification.request.identifier)) return;
      opened.add(r.notification.request.identifier);
      const data = r.notification.request.content.data as { type?: string; trip_id?: string; conversation_id?: string; url?: string; send?: string; screen?: string; code?: string; item?: string; party_id?: string };
      if (data?.type === "trip_offer") router.navigate("/(tabs)");
      else if (data?.type === "offer") {
        if (data.send) api.post(`/offers/${encodeURIComponent(data.send)}/opened`).catch(() => undefined);
        if (data.item) {
          router.push(`/inbox/${encodeURIComponent(data.item)}`);
          return;
        }
        if (data.screen === "errand") useRider.getState().newTrip();
        if (data.screen === "promotions" && data.code) useRider.getState().setDraft({ promoCode: data.code });
        router.navigate(OFFER_SCREENS.get(data.screen) ?? "/(tabs)");
      } else if (data?.type === "inspection_due") {
        useRider.getState().newTrip();
        useRider.getState().setDraft({ errandType: "inspection" });
        router.navigate("/errand");
      } else if (data?.type === "passenger_pin") {
        const { title, body } = r.notification.request.content;
        const url = data.url;
        Alert.alert(title ?? "GoAn", body ?? undefined, [
          ...(url?.startsWith("https://") ? [{ text: tr("Theo dõi chuyến"), onPress: () => { Linking.openURL(url).catch(() => undefined); } }] : []),
          { text: tr("Đóng"), style: "cancel" as const },
        ]);
      } else if (data?.party_id) router.push({ pathname: "/party", params: { id: data.party_id } });
      else if (data?.conversation_id) router.push(`/chat/${data.conversation_id}`);
      else if (data?.trip_id) router.navigate(`/trip/${data.trip_id}`);
    };
    const sub = Notifications.addNotificationResponseReceivedListener(open);
    const came = Notifications.addNotificationReceivedListener((n) => { if (n.request.content.data?.type === "offer") void askUnread(true); });
    if (Platform.OS !== "web") {
      Notifications.getLastNotificationResponseAsync().then((r) => {
        if (!r) return;
        open(r);
        Notifications.clearLastNotificationResponseAsync().catch(() => undefined);
      }).catch(() => undefined);
    }
    return () => { sub.remove(); came.remove(); };
  }, [ready, signedIn, router]);
}
