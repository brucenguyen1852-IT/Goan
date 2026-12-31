import { useFocusEffect } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Alert, AppState, Linking, View } from "react-native";
import { Button, Icon, Note, P, Row, Screen, Section, Tag, tr, type PaymentMethods } from "@goan/mobile";
import { api } from "@/api";
import { PayChoices } from "@/pay";

export default function Payment() {
  const [m, setM] = useState<PaymentMethods["zalopay"] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => { api.get<PaymentMethods>("/payment-methods").then((r) => setM(r.zalopay)).catch((e: Error) => setError(e.message)); }, []);
  useFocusEffect(load);
  useEffect(() => {
    const sub = AppState.addEventListener("change", (s) => { if (s === "active") load(); });
    return () => sub.remove();
  }, [load]);

  async function run(job: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await job();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const link = () => run(async () => {
    const { deep_link } = await api.post<{ deep_link: string }>("/payment-methods/zalopay", {});
    await Linking.openURL(deep_link).catch(() => { throw new Error(tr("Không mở được ZaloPay. Cài app ZaloPay rồi thử lại.")); });
  });
  const unlink = () => Alert.alert(tr("Huỷ liên kết ZaloPay?"), tr("Bạn liên kết lại được bất cứ lúc nào."), [
    { text: tr("Giữ lại"), style: "cancel" },
    { text: tr("Huỷ liên kết"), style: "destructive", onPress: () => run(async () => { await api.del("/payment-methods/zalopay"); load(); }) },
  ]);

  const linked = m?.status === "linked";
  return (
    <Screen back title={tr("Thanh toán")}>
      {error ? <Note tone="danger">{error}</Note> : null}
      <Section>
        <PayChoices />
      </Section>
      {m?.available ? <Section title={tr("Ví điện tử")}>
        <Row title="ZaloPay" icon={<Icon name="device" size={26} />} last
          subtitle={linked ? tr("Đã liên kết {0}", m.masked_phone ?? "") : m.status === "pending" ? tr("Chờ bạn xác nhận trong app ZaloPay") : tr("Chưa liên kết")}
          right={linked ? <Tag>{tr("Đã liên kết")}</Tag> : undefined} />
        <View style={{ paddingBottom: 14 }}><Button variant={linked ? "secondary" : "primary"} loading={busy} title={linked ? tr("Huỷ liên kết") : tr("Liên kết ZaloPay")} onPress={linked ? unlink : link} /></View>
      </Section> : null}
      {linked ? <Note>{tr("Ví đã liên kết. Trả cước bằng ZaloPay chưa mở, chuyến hiện tại vẫn trả trực tiếp cho tài xế.")}</Note> : null}
      <P muted>{tr("Chỉ trả đúng số tiền hiện trên app. GoAn không bao giờ hỏi mật khẩu hay mã OTP.")}</P>
    </Screen>
  );
}
