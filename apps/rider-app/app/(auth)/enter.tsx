import { useLocalSearchParams } from "expo-router";
import { AuthFlow } from "@goan/mobile";
import { api } from "@/api";

export default function Enter() {
  const { by } = useLocalSearchParams<{ by?: string }>();
  return <AuthFlow api={api} role="rider" start={by === "gmail" ? "gmail" : "phone"} />;
}
