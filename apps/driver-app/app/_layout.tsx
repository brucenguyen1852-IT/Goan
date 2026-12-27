import { Nunito_500Medium, Nunito_600SemiBold, Nunito_700Bold, Nunito_800ExtraBold, useFonts } from "@expo-google-fonts/nunito";
import { Montserrat_700Bold, Montserrat_800ExtraBold } from "@expo-google-fonts/montserrat";
import * as Haptics from "expo-haptics";
import { Stack, usePathname, useRouter, useSegments } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect } from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { CallHost, ChatWatch, useRealtime, useSession, color, statusBarStyle, useDisplayKey, LogoIntro, CrashScreen } from "@goan/mobile";
import "@/background"; // đăng ký task GPS nền trước khi hệ điều hành gọi lại
import "@/alert";
import { api } from "@/api";
import { declinedOffers, useShift, type Offer } from "@/shift";
import { usePushRegistration } from "@/push";

SplashScreen.preventAutoHideAsync();

/** Màn chính, nơi dựng lại giao diện (đổi sáng/tối, ngôn ngữ) không làm mất việc đang dở. */
const SAFE_ROUTE = /^\/(|trips|support|account|earnings|welcome|phone|email|otp|onboarding|display)$/;


/** Sự kiện realtime toàn app: lời mời chuyến và yêu cầu selfie ngẫu nhiên. */
function RealtimeBridge() {
  const router = useRouter();
  useRealtime((m) => {
    if (m.type === "trip_offer") {
      const next = m as unknown as Offer;
      // Đã bỏ qua, hoặc đang xem lời mời khác: không chen ngang. Lời mời còn hạn sẽ hiện sau, qua vòng hỏi bên dưới.
      if (declinedOffers.has(next.trip_id) || useShift.getState().offer) return;
      useShift.getState().setOffer({ ...next, received_at: Date.now() });
      Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning);
      router.navigate("/(tabs)");
    }
    if (m.type === "selfie_check_required") router.navigate("/selfie");
    if (m.type === "system_notice") {
      const kind = (m as { kind?: string }).kind;
      router.navigate(kind === "video_call" || kind === "application" ? "/onboarding" : "/(tabs)/account");
    }
  });
  // Dự phòng khi WebSocket không tới được (mạng chặn, trình duyệt chặn cổng khác): hỏi lời mời qua HTTP mỗi 3 giây.
  const signedIn = useSession((s) => !!s.accessToken);
  useEffect(() => {
    if (!signedIn) return;
    const t = setInterval(async () => {
      if (useShift.getState().offer) return;
      try {
        const list = await api.get<Omit<Offer, "received_at">[]>("/matching/offers");
        const next = list.find((o) => !declinedOffers.has(o.trip_id));
        if (next && !useShift.getState().offer) {
          useShift.getState().setOffer({ ...next, received_at: Date.now() });
          router.navigate("/(tabs)");
        }
      } catch {
        /* chưa online hoặc mất mạng: lần sau hỏi lại */
      }
    }, 3000);
    return () => clearInterval(t);
  }, [signedIn, router]);
  return null;
}

/** expo-router dùng hàm này thay cho màn hình bị lỗi. */
export function ErrorBoundary({ retry }: { error: Error; retry: () => Promise<void> }) {
  useEffect(() => {
    SplashScreen.hideAsync().catch(() => undefined); // lỗi ngay lúc mở app thì màn chờ vẫn đang che
  }, []);
  return <CrashScreen retry={retry} />;
}

export default function RootLayout() {
  const [fontsLoaded] = useFonts({ Nunito_500Medium, Nunito_600SemiBold, Nunito_700Bold, Nunito_800ExtraBold, Montserrat_700Bold, Montserrat_800ExtraBold });
  const ready = useSession((s) => s.ready);
  const signedIn = useSession((s) => !!s.accessToken);
  const segments = useSegments();
  const router = useRouter();
  usePushRegistration(signedIn && ready && fontsLoaded);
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
  const displayKey = useDisplayKey(SAFE_ROUTE.test(usePathname()));
  if (!fontsLoaded || !ready) return null;
  return (
    <SafeAreaProvider>
      <StatusBar style={statusBarStyle()} />
      {signedIn ? <RealtimeBridge /> : null}
      <Stack key={displayKey} screenOptions={{ headerShown: false, contentStyle: { backgroundColor: color.paper } }}>
        <Stack.Screen name="selfie" options={{ presentation: "fullScreenModal", gestureEnabled: false }} />
      </Stack>
      <ChatWatch api={api} />
      <CallHost api={api} />
      <LogoIntro />
    </SafeAreaProvider>
  );
}
