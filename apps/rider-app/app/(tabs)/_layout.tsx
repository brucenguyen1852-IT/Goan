import { Tabs, useFocusEffect, useRouter } from "expo-router";
import { useCallback } from "react";
import { AppTabBar, color, tr, unreadSupport, useChats } from "@goan/mobile";
import { useRider } from "@/store";

export default function TabsLayout() {
  const router = useRouter();
  const unread = useChats((s) => unreadSupport(s.list));
  useFocusEffect(useCallback(() => useRider.getState().newTrip(), []));
  return (
    <Tabs
      screenOptions={{ headerShown: false, sceneStyle: { backgroundColor: color.canvas } }}
      tabBar={(props) => (
        <AppTabBar
          {...(props as unknown as Parameters<typeof AppTabBar>[0])}
          badges={{ support: unread }}
          icons={{ index: "home", trips: "clock", support: "message-circle", account: "user" }}
          action={{ label: tr("Đặt lái hộ"), icon: "steering", onPress: () => router.push("/search") }}
        />
      )}
    >
      <Tabs.Screen name="index" options={{ title: tr("Trang chủ") }} />
      <Tabs.Screen name="trips" options={{ title: tr("Hoạt động") }} />
      <Tabs.Screen name="support" options={{ title: tr("Hỗ trợ") }} />
      <Tabs.Screen name="account" options={{ title: tr("Tài khoản") }} />
    </Tabs>
  );
}
