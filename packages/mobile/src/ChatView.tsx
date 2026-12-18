import { Icon } from "./Icon";
import { tr } from "./i18n";
import { useCallback, useEffect, useRef, useState } from "react";
import { FlatList, KeyboardAvoidingView, Platform, Pressable, Text, TextInput, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import type { Api } from "./api";
import { useRealtime } from "./realtime";
import { color, font, type } from "./theme";
import { formatTime } from "./format";
import { s } from "./ui";
import { uuid } from "./api";
import type { Conversation, Message, User } from "./types";

/** Chat chuyến (khách ↔ tài xế) và chat CSKH, dùng chung cho hai app. Gửi kèm client_msg_id để khử trùng. */
export function ChatView({ api, id, peer, onBack }: { api: Api; id: string; peer: string; onBack: () => void }) {
  const [title, setTitle] = useState(tr("Tin nhắn"));
  const [msgs, setMsgs] = useState<Message[]>([]);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [me, setMe] = useState<string | null>(null);
  const list = useRef<FlatList<Message>>(null);

  const load = useCallback(async () => {
    const data = await api.get<Message[]>(`/chat/conversations/${id}/messages`);
    setMsgs(data);
    const last = data[data.length - 1];
    if (last) api.post(`/chat/conversations/${id}/read`, { message_id: last.id }).catch(() => undefined);
  }, [id]);

  useEffect(() => {
    load().catch((e: Error) => setError(e.message));
    api.get<User>("/users/me").then((u) => setMe(u.id)).catch(() => undefined);
    api.get<Conversation[]>("/chat/conversations")
      .then((cs) => { const c = cs.find((x) => x.id === id); setTitle(c?.kind === "trip" ? tr("Nhắn {0}", peer) : "CSKH GoAn"); })
      .catch(() => undefined);
    // Dự phòng khi kết nối realtime không tới được: tải lại tin mỗi 4 giây.
    const t = setInterval(() => load().catch(() => undefined), 4000);
    return () => clearInterval(t);
  }, [load]);

  useRealtime((m) => {
    if (m.type === "chat.message" && m.conversation_id === id) load();
  });

  async function send() {
    const body = text.trim();
    if (!body) return;
    setText("");
    try {
      await api.post(`/chat/conversations/${id}/messages`, { body, client_msg_id: uuid() });
      await load();
    } catch (e) {
      setText(body);
      setError((e as Error).message);
    }
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.paper }} edges={["top", "bottom"]}>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: 8, minHeight: 52, borderBottomWidth: 1, borderBottomColor: color.line }}>
        <Pressable accessibilityRole="button" accessibilityLabel={tr("Quay lại")} onPress={onBack} style={{ width: 44, height: 44, alignItems: "center", justifyContent: "center" }}>
          <Icon name="arrow-left" size={22} color={color.ink} />
        </Pressable>
        <Text accessibilityRole="header" style={type.title}>{title}</Text>
      </View>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <FlatList
          ref={list}
          data={msgs}
          keyExtractor={(m) => m.id}
          contentContainerStyle={{ padding: 14, gap: 8 }}
          onContentSizeChange={() => list.current?.scrollToEnd({ animated: false })}
          renderItem={({ item }) => {
            if (item.kind === "system") return <Text style={[type.caption, { textAlign: "center" }]}>{item.body}</Text>;
            const mine = !!me && item.sender_user_id === me;
            return (
              <View style={{ alignSelf: mine ? "flex-end" : "flex-start", maxWidth: "80%", backgroundColor: mine ? color.ink : color.field, borderRadius: 18, paddingHorizontal: 14, paddingVertical: 10 }}>
                {item.sender_staff_id ? <Text style={{ fontFamily: font.semibold, fontSize: 13, color: color.text }}>CSKH GoAn</Text> : null}
                <Text style={{ fontFamily: font.regular, fontSize: 16, color: mine ? color.paper : color.ink }}>{item.body}</Text>
                <Text style={{ fontSize: 12, opacity: 0.6, color: mine ? color.paper : color.ink }}>{formatTime(item.created_at)}</Text>
              </View>
            );
          }}
        />
        {error ? <Text accessibilityRole="alert" style={[type.caption, { color: color.danger, paddingHorizontal: 16 }]}>{error}</Text> : null}
        <View style={{ flexDirection: "row", gap: 8, padding: 10, borderTopWidth: 1, borderTopColor: color.line }}>
          <TextInput accessibilityLabel={tr("Tin nhắn")} placeholder={tr("Nhập tin nhắn")} value={text} onChangeText={setText} style={[s.input, { flex: 1, height: 48, borderRadius: 24 }]} onSubmitEditing={send} returnKeyType="send" />
          <Pressable accessibilityRole="button" onPress={send} style={{ minWidth: 72, height: 48, borderRadius: 24, backgroundColor: color.ink, alignItems: "center", justifyContent: "center" }}>
            <Text style={{ color: color.onInk, fontFamily: font.semibold, fontSize: 16 }}>{tr("Gửi")}</Text>
          </Pressable>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
