import { Nunito_500Medium, Nunito_600SemiBold, Nunito_700Bold, Nunito_800ExtraBold, useFonts } from "@expo-google-fonts/nunito";
import { Montserrat_700Bold, Montserrat_800ExtraBold } from "@expo-google-fonts/montserrat";
import { Stack, type Href, useGlobalSearchParams, usePathname, useRouter, useSegments } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect, useRef } from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { CallHost, ChatWatch, useSession, color, statusBarStyle, useDisplayKey, useSky, LogoIntro, CrashScreen } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";
import { usePushRegistration } from "@/push";

SplashScreen.preventAutoHideAsync();

const SAFE_ROUTE = /^\/(|trips|support|account|earnings|welcome|enter|onboarding|display)$/;

function useAuthGate(ready: boolean) {
  const signedIn = useSession((s) => !!s.accessToken);
  const segments = useSegments();
  const router = useRouter();
  usePushRegistration(ready, signedIn);
  const path = usePathname();
  const { code } = useGlobalSearchParams<{ code?: string }>();
  const after = useRef<string | null>(null);
  useEffect(() => {
    if (!ready) return;
    const inAuth = segments[0] === "(auth)";
    if (!signedIn && !inAuth) {
      if (path.startsWith("/partner/")) after.current = path;
      else if (path === "/party-code" && code) after.current = `/party-code?code=${encodeURIComponent(code)}`;
      router.replace("/(auth)/welcome");
    } else if (signedIn && inAuth) {
      router.replace("/(tabs)");
      if (after.current) router.push(after.current as Href);
      after.current = null;
    }
  }, [ready, signedIn, segments, router, path, code]);
}

export function ErrorBoundary({ retry }: { error: Error; retry: () => Promise<void> }) {
  useEffect(() => {
    SplashScreen.hideAsync().catch(() => undefined);
  }, []);
  return <CrashScreen retry={retry} />;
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
      <StatusBar style={path === "/" ? (sky.deep ? "light" : "dark") : path.startsWith("/scan") || path === "/welcome" ? "light" : statusBarStyle()} />
      <Stack key={displayKey} screenOptions={{ headerShown: false, fullScreenGestureEnabled: false, contentStyle: { backgroundColor: color.paper } }}>
        <Stack.Screen name="scan/[id]" options={{ presentation: "fullScreenModal" }} />
      </Stack>
      <ChatWatch api={api} />
      <CallHost api={api} />
      <LogoIntro />
    </SafeAreaProvider>
  );
}
