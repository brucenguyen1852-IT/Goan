import { Tabs } from "expo-router";
import { color, font, tr, Icon, type IconName } from "@goan/mobile";

const icon = (name: IconName) => ({ color: c, focused }: { color: unknown; focused: boolean }) => <Icon name={name} size={23} brand={focused} color={c as string} />;

export default function TabsLayout() {
  return (
    <Tabs screenOptions={{ headerShown: false, tabBarActiveTintColor: color.text, tabBarInactiveTintColor: color.muted, tabBarLabelStyle: { fontFamily: font.medium, fontSize: 11.5, letterSpacing: 0.1 }, sceneStyle: { backgroundColor: color.canvas }, tabBarStyle: { backgroundColor: color.paper, borderTopColor: color.line, height: 82, paddingTop: 6 } }}>
      <Tabs.Screen name="index" options={{ title: tr("Trang chủ"), tabBarIcon: icon("home") }} />
      <Tabs.Screen name="trips" options={{ title: tr("Hoạt động"), tabBarIcon: icon("list") }} />
      <Tabs.Screen name="support" options={{ title: tr("Hỗ trợ"), tabBarIcon: icon("message-circle") }} />
      <Tabs.Screen name="account" options={{ title: tr("Tài khoản"), tabBarIcon: icon("user") }} />
    </Tabs>
  );
}
