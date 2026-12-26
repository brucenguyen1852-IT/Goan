import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { Button, ChoiceList, Field, H1, Note, Screen, type Ticket, type TicketCategory, tr, lz } from "@goan/mobile";
import { api } from "@/api";

const CATS: { label: string; category: TicketCategory }[] = lz(() => ([
  { label: tr("Khiếu nại quyết định phạt hoặc khoá"), category: "fraud" },
  { label: tr("Khách huỷ hoặc không có mặt"), category: "rider_conduct" },
  { label: tr("Khách có hành vi không an toàn"), category: "safety" },
  { label: tr("Thu nhập, ví, rút tiền"), category: "payment" },
  { label: tr("Ký quỹ"), category: "payment" },
  { label: tr("Lỗi ứng dụng"), category: "app_issue" },
  { label: tr("Khác"), category: "other" },
]));

export default function TicketNew() {
  const { trip } = useLocalSearchParams<{ trip?: string }>();
  const router = useRouter();
  const [pick, setPick] = useState<number | null>(null);
  const [body, setBody] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    if (pick === null) return setError(tr("Chọn loại vấn đề."));
    if (body.trim().length < 10) return setError(tr("Mô tả ít nhất 10 ký tự để CSKH xử lý nhanh hơn."));
    setBusy(true);
    try {
      const c = CATS[pick]!;
      // Mức ưu tiên do backend quyết định (an toàn, tiền luôn được nâng lên) — app chỉ đề nghị.
      const t = await api.post<Ticket>("/support/tickets", { subject: c.label, category: c.category, priority: "normal", trip_id: trip ?? null, body: body.trim() }, { idempotent: true });
      if (t.conversation_id) router.replace(`/chat/${t.conversation_id}`);
      else router.back();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen back footer={<Button title={tr("Gửi khiếu nại")} loading={busy} onPress={submit} />}>
      <H1>{tr("Gửi khiếu nại")}</H1>
      <ChoiceList items={CATS.map((c) => c.label)} value={pick} onChange={setPick} />
      <Field label={tr("Chuyện gì đã xảy ra?")} value={body} onChangeText={setBody} multiline style={{ minHeight: 120, textAlignVertical: "top", paddingTop: 14 }} />
      {trip ? <Note>{tr("Yêu cầu được gắn với chuyến này để CSKH xem lộ trình GPS và tin nhắn.")}</Note> : null}
      {error ? <Note tone="danger">{error}</Note> : null}
    </Screen>
  );
}
