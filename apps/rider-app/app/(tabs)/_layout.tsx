import { Tabs, useRouter } from "expo-router";
import { FloatingTabBar, Illo, color, tr } from "@goan/mobile";

export default function TabsLayout() {
  const router = useRouter();
  return (
    <Tabs
      screenOptions={{ headerShown: false, sceneStyle: { backgroundColor: color.canvas } }}
      tabBar={(props) => (
        <FloatingTabBar
          {...(props as unknown as Parameters<typeof FloatingTabBar>[0])}
          icons={{ index: "home", trips: "clock", support: "message-circle", account: "user" }}
          action={{ label: tr("Đặt lái hộ"), render: <Illo name="steering" size={40} />, onPress: () => router.push("/search") }}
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
