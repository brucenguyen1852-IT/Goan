import { useLocalSearchParams, useRouter } from "expo-router";
import { ChatView } from "@goan/mobile";
import { api } from "@/api";

export default function Chat() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  return <ChatView api={api} id={id} role="rider" onBack={() => (router.canGoBack() ? router.back() : router.replace("/"))} />;
}
