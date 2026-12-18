import { Redirect, Tabs, useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { color, font, type DriverProfile, tr, Icon, type IconName } from "@goan/mobile";
import { api } from "@/api";

const icon = (name: IconName) => ({ color: c }: { color: unknown }) => <Icon name={name} size={22} color={c as string} />;

export default function TabsLayout() {
  // Chưa kích hoạt (chưa làm thủ tục tại văn phòng, chưa nhập mã) thì chỉ thấy màn đăng ký.
  const [gate, setGate] = useState<"ok" | "onboarding" | "unknown">("unknown");
  useFocusEffect(useCallback(() => {
    api.get<DriverProfile>("/drivers/me").then((p) => setGate(!p.approval_status || p.approval_status === "approved" ? "ok" : "onboarding")).catch(() => setGate("ok"));
  }, []));
  if (gate === "onboarding") return <Redirect href="/onboarding" />;
  return (
    <Tabs screenOptions={{ headerShown: false, tabBarActiveTintColor: color.greenDeep, tabBarInactiveTintColor: color.muted, tabBarLabelStyle: { fontFamily: font.medium, fontSize: 12.5 }, sceneStyle: { backgroundColor: color.canvas }, tabBarStyle: { backgroundColor: color.paper, borderTopColor: color.line, height: 84, paddingTop: 6 } }}>
      <Tabs.Screen name="index" options={{ title: tr("Ca làm"), tabBarIcon: icon("power") }} />
      <Tabs.Screen name="earnings" options={{ title: tr("Thu nhập"), tabBarIcon: icon("credit-card") }} />
      <Tabs.Screen name="account" options={{ title: tr("Tài khoản"), tabBarIcon: icon("user") }} />
    </Tabs>
  );
}
