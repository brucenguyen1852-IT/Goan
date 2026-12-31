import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Linking, Text } from "react-native";
import { H1, Note, color, type, Row, Screen, Section, formatDate, type Ticket, tr, lz, Icon, useChats } from "@goan/mobile";
import { api } from "@/api";

const STATUS: Record<string, string> = lz(() => ({ new: tr("Đã nhận"), assigned: tr("Đang xử lý"), waiting_customer: tr("Chờ bạn phản hồi"), escalated: tr("Đã chuyển cấp trên"), resolved: tr("Đã giải quyết"), closed: tr("Đã đóng") }));

const call = (n: string) => { Linking.openURL(`tel:${n}`).catch(() => undefined); };

export default function Support() {
  const router = useRouter();
  const [tickets, setTickets] = useState<Ticket[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useFocusEffect(useCallback(() => {
    api.get<Ticket[]>("/support/tickets").then(setTickets).catch((e: Error) => setError(e.message));
  }, []));
  const next = <Icon name="chevron-right" size={18} color={color.muted} />;
  const chats = useChats((s) => s.list);
  return (
    <Screen tabs>
      <H1>{tr("Hỗ trợ")}</H1>
      <Section>
        <Row title={tr("Nhắn GoAn")} icon={<Icon name="message-circle" size={24} />} right={next} onPress={() => router.push("/chat/support")} />
        <Row title={tr("Gửi khiếu nại")} icon={<Icon name="file-text" size={24} />} right={next} onPress={() => router.push("/ticket-new")} last />
      </Section>
      <Section title={tr("Khẩn cấp")}>
        <Row title={tr("Công an")} icon={<Icon name="sos" size={24} />} right={<Text style={[type.title, { color: color.danger }]}>113</Text>} onPress={() => call("113")} />
        <Row title={tr("Cấp cứu")} icon={<Icon name="hospital" size={24} />} right={<Text style={[type.title, { color: color.danger }]}>115</Text>} onPress={() => call("115")} last />
      </Section>
      {error ? <Note tone="danger">{error}</Note> : null}
      {tickets?.length ? <Section title={tr("Yêu cầu của bạn")}>
        {tickets.map((t, i) => (
          <Row key={t.id} title={t.subject} subtitle={`${t.code}, ${formatDate(t.created_at)}. ${chats.find((c) => c.id === t.conversation_id)?.unread_count ? tr("Có tin mới") : STATUS[t.status] ?? t.status}`} icon={<Icon name="file-text" size={20} />}
            onPress={t.conversation_id ? () => router.push(`/chat/${t.conversation_id}`) : undefined} last={i === tickets.length - 1} />
        ))}
      </Section> : null}
    </Screen>
  );
}
