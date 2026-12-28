import { useLocalSearchParams } from "expo-router";
import { AuthFlow } from "@goan/mobile";
import { api } from "@/api";

export default function Enter() {
  const { mode, by } = useLocalSearchParams<{ mode?: string; by?: string }>();
  return <AuthFlow api={api} role="driver" mode={mode === "login" ? "login" : "signup"} start={by === "gmail" ? "gmail" : "phone"} />;
}
