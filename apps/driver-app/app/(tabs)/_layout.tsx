import { Redirect, Tabs, useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { AppTabBar, color, type DriverProfile, tr, unreadSupport, useChats } from "@goan/mobile";
import { api } from "@/api";

export default function TabsLayout() {
  // Chưa kích hoạt (chưa làm thủ tục tại văn phòng, chưa nhập mã) thì chỉ thấy màn đăng ký.
  const [gate, setGate] = useState<"ok" | "onboarding" | "unknown">("unknown");
  useFocusEffect(useCallback(() => {
    api.get<DriverProfile>("/drivers/me").then((p) => setGate(!p.approval_status || p.approval_status === "approved" ? "ok" : "onboarding")).catch(() => setGate("ok"));
  }, []));
  const unread = useChats((s) => unreadSupport(s.list));
  if (gate === "onboarding") return <Redirect href="/onboarding" />;
  return (
    <Tabs screenOptions={{ headerShown: false, sceneStyle: { backgroundColor: color.canvas } }}
      tabBar={(props) => <AppTabBar {...(props as unknown as Parameters<typeof AppTabBar>[0])} maps={["index"]} badges={{ account: unread }} icons={{ index: "steering", earnings: "wallet", account: "user" }} />}>
      <Tabs.Screen name="index" options={{ title: tr("Ca làm") }} />
      <Tabs.Screen name="earnings" options={{ title: tr("Thu nhập") }} />
      <Tabs.Screen name="account" options={{ title: tr("Tài khoản") }} />
    </Tabs>
  );
}
