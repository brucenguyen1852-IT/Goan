import { Redirect, Tabs, useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { ActivityIndicator, View } from "react-native";
import { AppTabBar, Button, H1, P, Screen, color, type DriverProfile, tr, unreadSupport, useChats, useSession } from "@goan/mobile";
import { api } from "@/api";
import { lastGate, saveGate, type Gate } from "@/gate";

export default function TabsLayout() {
  const [gate, setGate] = useState<Gate | "loading" | "failed">(() => lastGate() ?? "loading");
  const check = useCallback(() => {
    api.get<DriverProfile>("/drivers/me")
      .then((p) => { const next: Gate = !p.approval_status || p.approval_status === "approved" ? "ok" : "onboarding"; saveGate(next); setGate(next); })
      .catch(() => setGate((now) => (now === "loading" ? "failed" : now)));
  }, []);
  useFocusEffect(check);
  const unread = useChats((s) => unreadSupport(s.list));
  if (gate === "onboarding") return <Redirect href="/onboarding" />;
  if (gate === "loading") return <View style={{ flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: color.canvas }}><ActivityIndicator color={color.primary} /></View>;
  if (gate === "failed") return (
    <Screen footer={<><Button title={tr("Thử lại")} onPress={() => { setGate("loading"); check(); }} /><Button variant="secondary" title={tr("Đăng xuất")} onPress={() => useSession.getState().clear()} /></>}>
      <H1>{tr("Chưa kết nối được GoAn")}</H1>
      <P muted>{tr("Kiểm tra mạng rồi thử lại.")}</P>
    </Screen>
  );
  return (
    <Tabs screenOptions={{ headerShown: false, sceneStyle: { backgroundColor: color.canvas } }}
      tabBar={(props) => <AppTabBar {...(props as unknown as Parameters<typeof AppTabBar>[0])} maps={["index"]} badges={{ account: unread }} icons={{ index: "steering", earnings: "wallet", account: "user" }} />}>
      <Tabs.Screen name="index" options={{ title: tr("Ca làm") }} />
      <Tabs.Screen name="earnings" options={{ title: tr("Thu nhập") }} />
      <Tabs.Screen name="account" options={{ title: tr("Tài khoản") }} />
    </Tabs>
  );
}
