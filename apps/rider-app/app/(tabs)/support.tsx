import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Empty, H1, IlloCard, Note, Row, Screen, Section, formatDate, type Ticket, tr, lz, Icon, useChats } from "@goan/mobile";
import { api } from "@/api";

const STATUS: Record<string, string> = lz(() => ({ new: tr("Đã nhận"), assigned: tr("Đang xử lý"), waiting_customer: tr("Chờ bạn phản hồi"), escalated: tr("Đã chuyển cấp trên"), resolved: tr("Đã giải quyết"), closed: tr("Đã đóng") }));

export default function Support() {
  const router = useRouter();
  const [tickets, setTickets] = useState<Ticket[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useFocusEffect(useCallback(() => {
    api.get<Ticket[]>("/support/tickets").then(setTickets).catch((e: Error) => setError(e.message));
  }, []));
  const chats = useChats((s) => s.list);
  return (
    <Screen tabs>
      <H1>{tr("Hỗ trợ")}</H1>
      <IlloCard title={tr("Nhắn CSKH")} subtitle={tr("Nhắn GoAn, chúng tôi trả lời sớm nhất có thể")} illo="chat" onPress={() => router.push("/chat/support")} />
      <IlloCard title={tr("Gửi khiếu nại")} subtitle={tr("Cước, an toàn, hư hại xe, quên đồ")} illo="doc" onPress={() => router.push("/ticket-new")} />
      <Note tone="danger">{tr("Khẩn cấp gọi 113 (công an) hoặc 115 (cấp cứu). Trong chuyến, dùng nút SOS để báo cùng lúc CSKH và người thân.")}</Note>
      {error ? <Note tone="danger">{error}</Note> : null}
      <Section title={tr("Yêu cầu của bạn")}>
        {tickets?.map((t, i) => (
          <Row key={t.id} title={t.subject} subtitle={`${t.code}, ${formatDate(t.created_at)}. ${chats.find((c) => c.id === t.conversation_id)?.unread_count ? tr("Có tin mới") : STATUS[t.status] ?? t.status}`} icon={<Icon name="file-text" size={20} />}
            onPress={t.conversation_id ? () => router.push(`/chat/${t.conversation_id}`) : undefined} last={i === tickets.length - 1} />
        ))}
        {tickets && !tickets.length ? <Empty illo="chat" title={tr("Bạn chưa gửi yêu cầu hỗ trợ nào.")} /> : null}
      </Section>
    </Screen>
  );
}
