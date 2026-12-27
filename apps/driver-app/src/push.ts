import { tr } from "@goan/mobile";
/**
 * Thông báo đẩy: đăng ký máy với GoAn sau khi đăng nhập, để vẫn nhận được tin khi app đang
 * đóng hoặc khoá màn hình (lời mời chuyến cho tài xế; tài xế đã nhận/huỷ cho khách).
 *
 * Không có cấu hình Firebase (bản build cũ) hoặc chạy trong Expo Go thì lấy token sẽ lỗi —
 * bỏ qua lặng lẽ: app vẫn chạy bình thường, chỉ thiếu thông báo khi đóng app.
 */
import Constants from "expo-constants";
import * as Notifications from "expo-notifications";
import { useRouter } from "expo-router";
import { useEffect } from "react";
import { Platform } from "react-native";
import { api } from "@/api";

Notifications.setNotificationHandler({
  handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: true, shouldSetBadge: false }),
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
  }
  let { status } = await Notifications.getPermissionsAsync();
  if (status !== "granted") status = (await Notifications.requestPermissionsAsync()).status;
  if (status !== "granted") return;
  // Android (app cài thật): token FCM gốc, máy chủ GoAn gửi thẳng qua Firebase.
  // iPhone / Expo Go: token Expo, máy chủ gửi qua dịch vụ push của Expo.
  let token: string;
  if (Platform.OS === "android" && Constants.executionEnvironment !== "storeClient") {
    token = (await Notifications.getDevicePushTokenAsync()).data as string;
  } else {
    const projectId = (Constants.expoConfig?.extra as { eas?: { projectId?: string } } | undefined)?.eas?.projectId;
    token = (await Notifications.getExpoPushTokenAsync(projectId ? { projectId } : undefined)).data;
  }
  await api.post("/notifications/devices", { token, platform: Platform.OS });
}

const opened = new Set<string>();

export function usePushRegistration(signedIn: boolean): void {
  const router = useRouter();
  useEffect(() => {
    if (!signedIn) return;
    register().catch(() => undefined);
    const open = (r: Notifications.NotificationResponse) => {
      if (opened.has(r.notification.request.identifier)) return;
      opened.add(r.notification.request.identifier);
      const data = r.notification.request.content.data as { type?: string; trip_id?: string; conversation_id?: string };
      if (data?.type === "trip_offer") router.navigate("/(tabs)");
      else if (data?.type === "selfie_check") router.navigate("/selfie");
      else if (data?.conversation_id) router.push(`/chat/${data.conversation_id}`);
      else if (data?.trip_id) router.navigate(`/trip/${data.trip_id}`);
    };
    const sub = Notifications.addNotificationResponseReceivedListener(open);
    // App đang tắt hẳn: lúc người dùng bấm thông báo thì chưa có ai lắng nghe, phải hỏi lại hệ điều hành.
    if (Platform.OS !== "web") {
      Notifications.getLastNotificationResponseAsync().then((r) => {
        if (!r) return;
        open(r);
        Notifications.clearLastNotificationResponseAsync().catch(() => undefined); // lần mở app sau không nhảy lại chỗ cũ
      }).catch(() => undefined);
    }
    return () => sub.remove();
  }, [signedIn, router]);
}
