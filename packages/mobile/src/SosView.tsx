import { tr } from "./i18n";
import { useState } from "react";
import { Linking, Share, Text, View } from "react-native";
import type { Api } from "./api";
import type { SosResult } from "./types";
import { color, font } from "./theme";
import { Button, H1, Note, P, Screen } from "./ui";

const LOCATE_WAIT = 4000;
const SOS_WAIT = 12_000;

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
    const pos = await Promise.race([locate().catch(() => null), new Promise<null>((r) => setTimeout(() => r(null), LOCATE_WAIT))]);
    let r: SosResult | null = null;
    try {
      r = await api.post<SosResult>(`/trips/${tripId}/sos`, { ...(pos ?? {}), emergency_phone: contact || null }, { timeoutMs: SOS_WAIT });
      setSent(r);
    } catch (e) {
      setError(tr("Chưa báo được GoAn: {0} Đang nguy hiểm thì gọi 113 ngay.", (e as Error).message));
    } finally {
      setBusy(false);
    }
    if (contact) {
      const where = pos ? tr(" Vị trí: https://maps.google.com/?q={0},{1}", pos.lat, pos.lng) : "";
      const track = r?.share_url ? tr(" Theo dõi chuyến: {0}", r.share_url) : "";
      Linking.openURL(`sms:${contact}?body=${encodeURIComponent(tr("Mình vừa bấm SOS trong chuyến GoAn, gọi lại cho mình ngay.{0}{1}", where, track))}`).catch(() => undefined);
    }
  }

  return (
    <Screen back footer={<Button variant="alarm" title={sent ? tr("Đã báo GoAn") : tr("Báo GoAn ngay")} disabled={!!sent} loading={busy} onPress={alertTeam} />}>
      <H1>{tr("Bạn cần trợ giúp khẩn cấp?")}</H1>
      <Text style={{ fontFamily: font.bold, fontSize: 20, color: color.danger }}>{tr("Nguy hiểm tức thời: gọi 113 (công\u00a0an) hoặc 115 (cấp cứu)")}</Text>
      <View style={{ flexDirection: "row", gap: 12 }}>
        {["113", "115"].map((n) => <View key={n} style={{ flex: 1 }}><Button variant="secondary" title={tr("Gọi {0}", n)} onPress={() => Linking.openURL(`tel:${n}`)} /></View>)}
      </View>
      <P muted>
        {tr("Bấm \"Báo GoAn ngay\": người trực nhận cảnh báo kèm vị trí của bạn và gọi lại ngay.")}
        {role === "rider" ? (contact ? tr(" Máy bạn mở sẵn tin nhắn gửi người liên hệ khẩn cấp kèm vị trí và link theo dõi chuyến.") : tr(" Bạn chưa đặt người liên hệ khẩn cấp; thêm trong mục Xe và liên hệ.")) : tr(" GoAn cũng liên hệ khách để nắm tình hình.")}
      </P>
      {sent ? <Note>{tr("Đã báo GoAn. Người trực sẽ gọi lại cho bạn ngay.")}{sent.emergency_notified ? tr(" Đã nhắn người liên hệ khẩn cấp.") : ""}</Note> : null}
      {sent?.share_url ? <Button variant="secondary" title={tr("Gửi link theo dõi cho người khác")} onPress={() => Share.share({ message: tr("Mình đang cần hỗ trợ trong chuyến GoAn. Theo dõi vị trí: {0}", sent.share_url) })} /> : null}
      {error ? <Note tone="danger">{error}</Note> : null}
      <View style={{ marginTop: 12, marginBottom: 24 }}><Button variant="secondary" title={tr("Tôi an toàn")} onPress={onSafe} /></View>
    </Screen>
  );
}
