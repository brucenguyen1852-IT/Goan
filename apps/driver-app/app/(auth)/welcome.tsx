import { useRouter } from "expo-router";
import { WelcomeScreen, tr } from "@goan/mobile";

export default function Welcome() {
  const router = useRouter();
  const open = (mode: "signup" | "login") => router.push({ pathname: "/(auth)/enter", params: { mode } });
  return <WelcomeScreen title={tr("Lái hộ gần nhà, nhận tiền rõ ràng từng chuyến")} badge={tr("Dành cho tài xế")} onSignup={() => open("signup")} onLogin={() => open("login")} />;
}
