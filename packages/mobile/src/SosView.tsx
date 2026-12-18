import { tr } from "./i18n";
import { useState } from "react";
import { Linking, Share, Text } from "react-native";
import type { Api } from "./api";
import type { SosResult } from "./types";
import { color, font } from "./theme";
import { Button, H1, Note, P, Screen } from "./ui";

/**
 * SOS dùng chung cho app khách và app tài xế: báo thẳng về Console (người trực thấy ngay,
 * kèm vị trí), mở phiếu khẩn, và nhắn người liên hệ khẩn cấp kèm link theo dõi chuyến.
 */
export function SosView({ api, tripId, contact, locate, onSafe, role }: {
  api: Api; tripId: string; contact?: string | null; role: "rider" | "driver";
  locate: () => Promise<{ lat: number; lng: number } | null>; onSafe: () => void;
}) {
  const [sent, setSent] = useState<SosResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function alertTeam() {
    setBusy(true);
    setError(null);
    try {
      const pos = await locate().catch(() => null);
      const r = await api.post<SosResult>(`/trips/${tripId}/sos`, { ...(pos ?? {}), emergency_phone: contact || null });
      setSent(r);
      // Nhắn thêm từ chính máy mình: tin nhắn tổng đài có thể chậm hoặc chưa bật, tin từ số quen thì người nhà mở ngay.
      if (contact) {
        const where = pos ? tr(" Vị trí: https://maps.google.com/?q={0},{1}", pos.lat, pos.lng) : "";
        const track = r.share_url ? tr(" Theo dõi chuyến: {0}", r.share_url) : "";
        Linking.openURL(`sms:${contact}?body=${encodeURIComponent(tr("Mình vừa bấm SOS trong chuyến GoAn, gọi lại cho mình ngay.{0}{1}", where, track))}`).catch(() => undefined);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen back footer={<><Button title={sent ? tr("Đã báo GoAn") : tr("Báo GoAn ngay")} disabled={!!sent} loading={busy} onPress={alertTeam} /><Button variant="secondary" title={tr("Tôi an toàn")} onPress={onSafe} /></>}>
      <H1>{tr("Bạn cần trợ giúp khẩn cấp?")}</H1>
      <Text style={{ fontFamily: font.bold, fontSize: 22, color: color.danger }}>{tr("Nguy hiểm tức thời: gọi 113 (công an) hoặc 115 (cấp cứu)")}</Text>
      <Button variant="secondary" title={tr("Gọi 113")} onPress={() => Linking.openURL("tel:113")} />
      <P muted>
        {tr("Bấm \"Báo GoAn ngay\": người trực nhận cảnh báo kèm vị trí của bạn và gọi lại ngay.")}
        {role === "rider" ? (contact ? tr(" Máy bạn mở sẵn tin nhắn gửi người liên hệ khẩn cấp kèm vị trí và link theo dõi chuyến.") : tr(" Bạn chưa đặt người liên hệ khẩn cấp; thêm trong mục Xe và liên hệ.")) : tr(" GoAn cũng liên hệ khách để nắm tình hình.")}
      </P>
      {sent ? <Note>{tr("Đã báo GoAn. Người trực sẽ gọi lại cho bạn ngay.")}{sent.emergency_notified ? tr(" Đã nhắn người liên hệ khẩn cấp.") : ""}</Note> : null}
      {sent?.share_url ? <Button variant="secondary" title={tr("Gửi link theo dõi cho người khác")} onPress={() => Share.share({ message: tr("Mình đang cần hỗ trợ trong chuyến GoAn. Theo dõi vị trí: {0}", sent.share_url) })} /> : null}
      {error ? <Note tone="danger">{error}</Note> : null}
    </Screen>
  );
}
