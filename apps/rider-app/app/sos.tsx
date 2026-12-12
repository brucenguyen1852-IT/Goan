import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { Linking, Text } from "react-native";
import { Button, H1, Note, P, Screen, color, font, type Ticket } from "@goan/mobile";
import { api } from "@/api";

/** SOS: mở ticket khẩn (an toàn → urgent, SLA 2 phút ở backend) và báo người thân bằng SMS. */
export default function Sos() {
  const { trip, contact } = useLocalSearchParams<{ trip: string; contact?: string }>();
  const router = useRouter();
  const [sent, setSent] = useState<Ticket | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function alertTeam() {
    setBusy(true);
    try {
      const t = await api.post<Ticket>("/support/tickets", { subject: "SOS trong chuyến", category: "safety", priority: "urgent", trip_id: trip, body: "Khách bấm SOS trong chuyến." }, { idempotent: true });
      setSent(t);
      if (contact) Linking.openURL(`sms:${contact}?body=${encodeURIComponent("Mình vừa bấm SOS trong chuyến GoAn. Gọi lại cho mình ngay.")}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen footer={<><Button title={sent ? "Đã báo CSKH" : "Báo CSKH và người thân"} disabled={!!sent} loading={busy} onPress={alertTeam} /><Button variant="secondary" title="Tôi an toàn" onPress={() => router.back()} /></>}>
      <H1>Bạn cần trợ giúp khẩn cấp?</H1>
      <Text style={{ fontFamily: font.bold, fontSize: 22, color: color.danger }}>Gọi 113 (công an) hoặc 115 (cấp cứu)</Text>
      <Button variant="secondary" title="Gọi 113" onPress={() => Linking.openURL("tel:113")} />
      <P muted>CSKH GoAn nhận vị trí xe ngay, gọi lại cho bạn và liên hệ tài xế. {contact ? "Người liên hệ khẩn cấp nhận tin nhắn từ máy bạn." : "Bạn chưa đặt người liên hệ khẩn cấp; thêm trong mục Xe và liên hệ."}</P>
      {sent ? <Note>Đã mở yêu cầu khẩn {sent.code}. Nhân viên sẽ gọi lại trong 2 phút.</Note> : null}
      {error ? <Note tone="danger">{error}</Note> : null}
    </Screen>
  );
}
