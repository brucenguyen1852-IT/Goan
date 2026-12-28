import { useRouter } from "expo-router";
import { WelcomeScreen, tr } from "@goan/mobile";

export default function Welcome() {
  const router = useRouter();
  const open = (mode: "signup" | "login") => router.push({ pathname: "/(auth)/enter", params: { mode } });
  return <WelcomeScreen title={tr("Đã uống thì để tài xế GoAn lái xe đưa bạn về")} onSignup={() => open("signup")} onLogin={() => open("login")} />;
}
