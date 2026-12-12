import { InterTight_400Regular, InterTight_500Medium, InterTight_600SemiBold, InterTight_700Bold, useFonts } from "@expo-google-fonts/inter-tight";
import * as Haptics from "expo-haptics";
import { Stack, useRouter, useSegments } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect } from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { useRealtime, useSession } from "@goan/mobile";
import "@/background"; // đăng ký task GPS nền trước khi hệ điều hành gọi lại
import { useShift, type Offer } from "@/shift";

SplashScreen.preventAutoHideAsync();

/** Sự kiện realtime toàn app: lời mời chuyến và yêu cầu selfie ngẫu nhiên. */
function RealtimeBridge() {
  const router = useRouter();
  useRealtime((m) => {
    if (m.type === "trip_offer") {
      useShift.getState().setOffer({ ...(m as unknown as Offer), received_at: Date.now() });
      Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning);
      router.navigate("/(tabs)");
    }
    if (m.type === "selfie_check_required") router.push("/selfie");
    if (m.type === "system_notice") router.navigate("/(tabs)/account");
  });
  return null;
}

export default function RootLayout() {
  const [fontsLoaded] = useFonts({ InterTight_400Regular, InterTight_500Medium, InterTight_600SemiBold, InterTight_700Bold });
  const ready = useSession((s) => s.ready);
  const signedIn = useSession((s) => !!s.accessToken);
  const segments = useSegments();
  const router = useRouter();
  useEffect(() => {
    useSession.getState().hydrate();
  }, []);
  useEffect(() => {
    if (fontsLoaded && ready) SplashScreen.hideAsync();
  }, [fontsLoaded, ready]);
  useEffect(() => {
    if (!fontsLoaded || !ready) return;
    const inAuth = segments[0] === "(auth)";
    if (!signedIn && !inAuth) router.replace("/(auth)/welcome");
    else if (signedIn && inAuth) router.replace("/(tabs)");
  }, [fontsLoaded, ready, signedIn, segments, router]);
  if (!fontsLoaded || !ready) return null;
  return (
    <SafeAreaProvider>
      <StatusBar style="dark" />
      {signedIn ? <RealtimeBridge /> : null}
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: "#fff" } }}>
        <Stack.Screen name="selfie" options={{ presentation: "fullScreenModal", gestureEnabled: false }} />
      </Stack>
    </SafeAreaProvider>
  );
}
