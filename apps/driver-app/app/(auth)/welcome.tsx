import { useRouter } from "expo-router";
import { WelcomeScreen, tr } from "@goan/mobile";
import { api } from "@/api";

export default function Welcome() {
  const router = useRouter();
  return <WelcomeScreen api={api} title={tr("Lái hộ gần nhà, nhận tiền rõ ràng từng chuyến")} badge={tr("Dành cho tài xế")} onStart={(by) => router.push({ pathname: "/(auth)/enter", params: { by } })} />;
}
