import { useLocalSearchParams } from "expo-router";
import { AuthFlow } from "@goan/mobile";
import { api } from "@/api";

export default function Enter() {
  const { mode } = useLocalSearchParams<{ mode?: string }>();
  return <AuthFlow api={api} role="driver" start={mode === "login" ? "login" : "signup"} />;
}
