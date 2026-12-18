import { useLocalSearchParams, useRouter } from "expo-router";
import { ChatView, tr } from "@goan/mobile";
import { api } from "@/api";

export default function Chat() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  return <ChatView api={api} id={id} peer={tr("tài xế")} onBack={() => (router.canGoBack() ? router.back() : router.replace("/"))} />;
}
