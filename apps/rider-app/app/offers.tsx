import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { AppState, Linking, Pressable, Switch, View } from "react-native";
import { Button, Card, H1, Icon, Note, P, Row, Screen, Section, color, tap, tr, type OfferVia } from "@goan/mobile";
import { useOffers } from "@/offers";
import { pushBlocked } from "@/push";

export default function OfferSettings() {
  const router = useRouter();
  const { offers, load, save } = useOffers();
  const [saving, setSaving] = useState<{ via: OfferVia; on: boolean } | null>(null);
  const [blocked, setBlocked] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useFocusEffect(useCallback(() => {
    const check = () => { pushBlocked().then(setBlocked).catch(() => undefined); };
    load().then(() => setError(null)).catch((e: Error) => setError(e.message));
    check();
    const sub = AppState.addEventListener("change", (s) => { if (s === "active") check(); });
    return () => sub.remove();
  }, [load]));

  async function change(via: OfferVia, on: boolean) {
    tap();
    setSaving({ via, on });
    setError(null);
    try {
      await save(via, on, "settings");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(null);
    }
  }

  function choice(via: OfferVia, title: string, icon: "bell" | "mail", last?: boolean) {
    if (!offers) return null;
    const on = saving?.via === via ? saving.on : offers[via];
    const off = !!saving || (via === "email" && !offers.email_ready);
    return (
      <Pressable accessible accessibilityRole="switch" accessibilityLabel={`${title}. ${offers.wording[via]}`} accessibilityState={{ checked: on, disabled: off }} aria-checked={on} disabled={off} onPress={() => change(via, !on)}>
        <Row title={title} subtitle={offers.wording[via]} icon={<Icon name={icon} size={24} />} last={last}
          right={<View pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants" aria-hidden><Switch value={on} disabled={off && !saving} trackColor={{ false: color.border, true: color.positive }} thumbColor="#FFFFFF" ios_backgroundColor={color.border} /></View>} />
      </Pressable>
    );
  }

  return (
    <Screen back>
      <H1>{tr("Nhận ưu đãi")}</H1>
      <P muted>{tr("Tắt cả hai thì thông báo chuyến đi và mã đăng nhập vẫn tới như thường.")}</P>
      {error ? <Note tone="danger">{error}</Note> : null}
      {offers ? (
        <Section>
          {choice("push", tr("Thông báo trên máy"), "bell")}
          {choice("email", tr("Email"), "mail", true)}
        </Section>
      ) : null}
      {offers && blocked ? (
        <Card>
          <P>{tr("Điện thoại đang tắt thông báo của GoAn, nên có bật ở đây bạn cũng chưa nhận được.")}</P>
          <Button variant="secondary" title={tr("Mở Cài đặt")} onPress={() => { Linking.openSettings().catch(() => undefined); }} />
        </Card>
      ) : null}
      {offers && !offers.email_ready ? (
        <Card>
          <P>{tr("Email chỉ gửi tới Gmail đã liên kết. Tài khoản của bạn chưa liên kết Gmail nào.")}</P>
          <Button variant="secondary" title={tr("Liên kết Gmail")} onPress={() => router.push("/security")} />
        </Card>
      ) : null}
    </Screen>
  );
}
