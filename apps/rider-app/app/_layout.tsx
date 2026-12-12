import { InterTight_400Regular, InterTight_500Medium, InterTight_600SemiBold, InterTight_700Bold, useFonts } from "@expo-google-fonts/inter-tight";
import { Stack, useRouter, useSegments } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect } from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { useSession } from "@goan/mobile";
import { useRider } from "@/store";

SplashScreen.preventAutoHideAsync();

/** Cổng đăng nhập: chưa có phiên thì luôn ở nhóm (auth), có phiên thì không quay lại đó. */
function useAuthGate(ready: boolean) {
  const signedIn = useSession((s) => !!s.accessToken);
  const segments = useSegments();
  const router = useRouter();
  useEffect(() => {
    if (!ready) return;
    const inAuth = segments[0] === "(auth)";
    if (!signedIn && !inAuth) router.replace("/(auth)/welcome");
    else if (signedIn && inAuth) router.replace("/(tabs)");
  }, [ready, signedIn, segments, router]);
}

export default function RootLayout() {
  const [fontsLoaded] = useFonts({ InterTight_400Regular, InterTight_500Medium, InterTight_600SemiBold, InterTight_700Bold });
  const sessionReady = useSession((s) => s.ready);
  const localLoaded = useRider((s) => s.loaded);
  useEffect(() => {
    useSession.getState().hydrate();
    useRider.getState().load();
  }, []);
  const ready = fontsLoaded && sessionReady && localLoaded;
  useEffect(() => {
    if (ready) SplashScreen.hideAsync();
  }, [ready]);
  useAuthGate(ready);
  if (!ready) return null;
  return (
    <SafeAreaProvider>
      <StatusBar style="dark" />
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: "#fff" } }}>
        <Stack.Screen name="scan/[id]" options={{ presentation: "fullScreenModal" }} />
      </Stack>
    </SafeAreaProvider>
  );
}
