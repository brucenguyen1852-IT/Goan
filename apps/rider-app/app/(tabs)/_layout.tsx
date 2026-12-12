import { Feather } from "@expo/vector-icons";
import { Tabs } from "expo-router";
import { color, font } from "@goan/mobile";

const icon = (name: keyof typeof Feather.glyphMap) => ({ color: c }: { color: string }) => <Feather name={name} size={22} color={c} />;

export default function TabsLayout() {
  return (
    <Tabs screenOptions={{ headerShown: false, tabBarActiveTintColor: color.ink, tabBarInactiveTintColor: color.disabled, tabBarLabelStyle: { fontFamily: font.medium, fontSize: 12.5 }, tabBarStyle: { borderTopColor: color.line, height: 84, paddingTop: 6 } }}>
      <Tabs.Screen name="index" options={{ title: "Đặt xe", tabBarIcon: icon("home") }} />
      <Tabs.Screen name="trips" options={{ title: "Chuyến đi", tabBarIcon: icon("list") }} />
      <Tabs.Screen name="support" options={{ title: "Hỗ trợ", tabBarIcon: icon("help-circle") }} />
      <Tabs.Screen name="account" options={{ title: "Tài khoản", tabBarIcon: icon("user") }} />
    </Tabs>
  );
}
