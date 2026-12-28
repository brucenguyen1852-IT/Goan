import { useRouter } from "expo-router";
import { WelcomeScreen, tr } from "@goan/mobile";
import { api } from "@/api";

export default function Welcome() {
  const router = useRouter();
  return <WelcomeScreen api={api} title={tr("Đã uống thì để tài xế GoAn lái xe đưa bạn về")} signUp={tr("Đăng ký")} onStart={(mode, by) => router.push({ pathname: "/(auth)/enter", params: { mode, by } })} />;
}
