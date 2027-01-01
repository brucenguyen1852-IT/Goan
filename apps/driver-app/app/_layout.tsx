import { Nunito_500Medium, Nunito_600SemiBold, Nunito_700Bold, Nunito_800ExtraBold, useFonts } from "@expo-google-fonts/nunito";
import { Montserrat_700Bold, Montserrat_800ExtraBold } from "@expo-google-fonts/montserrat";
import * as Haptics from "expo-haptics";
import { Stack, usePathname, useRouter, useSegments } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect } from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { CallHost, ChatWatch, pollDue, useRealtime, useSession, color, statusBarStyle, useDisplayKey, LogoIntro, CrashScreen } from "@goan/mobile";
import "@/background";
import "@/alert";
import { api } from "@/api";
import { seenOffer, useShift, type Offer } from "@/shift";
import { NextOffer } from "@/NextOffer";
import { usePushRegistration } from "@/push";

SplashScreen.preventAutoHideAsync();

const SAFE_ROUTE = /^\/(|trips|support|account|earnings|welcome|enter|onboarding|display)$/;

function RealtimeBridge() {
  const router = useRouter();
  useRealtime((m) => {
    if (m.type === "trip_offer") {
      const next = m as unknown as Offer;
      if (seenOffer(next) || useShift.getState().offer || useShift.getState().taking) return;
      useShift.getState().setOffer({ ...next, received_at: Date.now() });
      Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning);
      if (!next.after_current) router.navigate("/(tabs)");
    }
    if (m.type === "selfie_check_required") router.navigate("/selfie");
    if (m.type === "system_notice") {
      const kind = (m as { kind?: string }).kind;
      router.navigate(kind === "application" ? "/onboarding" : "/(tabs)/account");
    }
  });
  const signedIn = useSession((s) => !!s.accessToken);
  const busy = useShift((s) => !!s.offer || s.taking);
  useEffect(() => {
    if (!signedIn || busy) return;
    let alive = true;
    let last = 0;
    const ask = async () => {
      const began = Date.now();
      try {
        const list = await api.get<Omit<Offer, "received_at">[]>("/matching/offers?chain=true&hourly=true");
        last = began;
        const next = list.find((o) => !seenOffer(o));
        if (next && alive && !useShift.getState().offer && !useShift.getState().taking) {
          useShift.getState().setOffer({ ...next, received_at: Date.now() });
          if (!next.after_current) router.navigate("/(tabs)");
        }
      } catch {
        last = 0;
      }
    };
    ask();
    const t = setInterval(() => { if (pollDue(last, 15_000)) ask(); }, 3000);
    return () => { alive = false; clearInterval(t); };
  }, [signedIn, busy, router]);
  return null;
}

export function ErrorBoundary({ retry }: { error: Error; retry: () => Promise<void> }) {
  useEffect(() => {
    SplashScreen.hideAsync().catch(() => undefined);
  }, []);
  return <CrashScreen retry={retry} />;
}

export default function RootLayout() {
  const [fontsLoaded] = useFonts({ Nunito_500Medium, Nunito_600SemiBold, Nunito_700Bold, Nunito_800ExtraBold, Montserrat_700Bold, Montserrat_800ExtraBold });
  const ready = useSession((s) => s.ready);
  const signedIn = useSession((s) => !!s.accessToken);
  const segments = useSegments();
  const router = useRouter();
  usePushRegistration(ready && fontsLoaded, signedIn);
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
  const path = usePathname();
  const displayKey = useDisplayKey(SAFE_ROUTE.test(path));
  if (!fontsLoaded || !ready) return null;
  return (
    <SafeAreaProvider>
      <StatusBar style={path === "/welcome" ? "light" : statusBarStyle()} />
      {signedIn ? <RealtimeBridge /> : null}
      <Stack key={displayKey} screenOptions={{ headerShown: false, fullScreenGestureEnabled: false, contentStyle: { backgroundColor: color.paper } }}>
        <Stack.Screen name="trip/[id]" options={{ gestureEnabled: false }} />
        <Stack.Screen name="selfie" options={{ presentation: "fullScreenModal", gestureEnabled: false }} />
      </Stack>
      <ChatWatch api={api} />
      {signedIn ? <NextOffer /> : null}
      <CallHost api={api} />
      <LogoIntro />
    </SafeAreaProvider>
  );
}
