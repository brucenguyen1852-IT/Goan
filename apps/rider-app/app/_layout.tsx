import { Nunito_500Medium, Nunito_600SemiBold, Nunito_700Bold, Nunito_800ExtraBold, useFonts } from "@expo-google-fonts/nunito";
import { Montserrat_700Bold, Montserrat_800ExtraBold } from "@expo-google-fonts/montserrat";
import { Stack, usePathname, useRouter, useSegments } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect } from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { CallHost, ChatWatch, useSession, color, statusBarStyle, useDisplayKey, useSky, LogoIntro } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";
import { usePushRegistration } from "@/push";

SplashScreen.preventAutoHideAsync();

/** Màn chính, nơi dựng lại giao diện (đổi sáng/tối, ngôn ngữ) không làm mất việc đang dở. */
const SAFE_ROUTE = /^\/(|trips|support|account|earnings|welcome|phone|otp|onboarding|display)$/;


/** Cổng đăng nhập: chưa có phiên thì luôn ở nhóm (auth), có phiên thì không quay lại đó. */
function useAuthGate(ready: boolean) {
  const signedIn = useSession((s) => !!s.accessToken);
  const segments = useSegments();
  const router = useRouter();
  usePushRegistration(signedIn && ready);
  useEffect(() => {
    if (!ready) return;
    const inAuth = segments[0] === "(auth)";
    if (!signedIn && !inAuth) router.replace("/(auth)/welcome");
    else if (signedIn && inAuth) router.replace("/(tabs)");
  }, [ready, signedIn, segments, router]);
}

export default function RootLayout() {
  const [fontsLoaded] = useFonts({ Nunito_500Medium, Nunito_600SemiBold, Nunito_700Bold, Nunito_800ExtraBold, Montserrat_700Bold, Montserrat_800ExtraBold });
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
  const path = usePathname();
  const sky = useSky();
  const displayKey = useDisplayKey(SAFE_ROUTE.test(path));
  if (!ready) return null;
  return (
    <SafeAreaProvider>
      {/* Trang chủ theo màu trời, màn quét nền navy: không theo chế độ sáng/tối của app. */}
      <StatusBar style={path === "/" ? (sky.deep ? "light" : "dark") : path.startsWith("/scan") ? "light" : statusBarStyle()} />
      <Stack key={displayKey} screenOptions={{ headerShown: false, contentStyle: { backgroundColor: color.paper } }}>
        <Stack.Screen name="scan/[id]" options={{ presentation: "fullScreenModal" }} />
      </Stack>
      <ChatWatch api={api} />
      <CallHost api={api} />
      <LogoIntro />
    </SafeAreaProvider>
  );
}
