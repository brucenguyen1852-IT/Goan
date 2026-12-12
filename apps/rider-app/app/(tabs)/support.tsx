import { Feather } from "@expo/vector-icons";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { View } from "react-native";
import { Empty, H1, Note, Row, Screen, formatDate, type Ticket } from "@goan/mobile";
import { api } from "@/api";

const STATUS: Record<string, string> = { new: "Đã nhận", assigned: "Đang xử lý", waiting_customer: "Chờ bạn phản hồi", escalated: "Đã chuyển cấp trên", resolved: "Đã giải quyết", closed: "Đã đóng" };

export default function Support() {
  const router = useRouter();
  const [tickets, setTickets] = useState<Ticket[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useFocusEffect(useCallback(() => {
    api.get<Ticket[]>("/support/tickets").then(setTickets).catch((e: Error) => setError(e.message));
  }, []));
  return (
    <Screen>
      <H1>Hỗ trợ</H1>
      <View>
        <Row title="Nhắn CSKH" subtitle="Mở 24/7, phản hồi trong khoảng 5 phút" icon={<Feather name="message-circle" size={20} />} onPress={() => router.push({ pathname: "/ticket-new", params: { chat: "1" } })} />
        <Row title="Gửi khiếu nại" subtitle="Cước, an toàn, hư hại xe, quên đồ" icon={<Feather name="flag" size={20} />} onPress={() => router.push("/ticket-new")} last />
      </View>
      <Note tone="danger">Khẩn cấp gọi 113 (công an) hoặc 115 (cấp cứu). Trong chuyến, dùng nút SOS để báo cùng lúc CSKH và người thân.</Note>
      {error ? <Note tone="danger">{error}</Note> : null}
      <View>
        {tickets?.map((t, i) => (
          <Row key={t.id} title={t.subject} subtitle={`${t.code}, ${formatDate(t.created_at)}. ${STATUS[t.status] ?? t.status}`} icon={<Feather name="file-text" size={20} />}
            onPress={t.conversation_id ? () => router.push(`/chat/${t.conversation_id}`) : undefined} last={i === tickets.length - 1} />
        ))}
        {tickets && !tickets.length ? <Empty title="Bạn chưa gửi yêu cầu hỗ trợ nào." /> : null}
      </View>
    </Screen>
  );
}
