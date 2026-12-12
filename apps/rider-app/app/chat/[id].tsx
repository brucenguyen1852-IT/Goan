import { useLocalSearchParams } from "expo-router";
import { ChatView } from "@goan/mobile";
import { api } from "@/api";

export default function Chat() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ChatView api={api} id={id} />;
}
