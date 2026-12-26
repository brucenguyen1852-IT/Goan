import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { BrandBanner, Button, H1, MenuRow, Note, P, Screen, Section, color, font, formatDate, formatVnd, tap, tr, type, type Promotion, type RiderOrder, type RiderStore } from "@goan/mobile";
import { api } from "@/api";

/** Mua thẻ quà tặng. Thẻ là voucher cá nhân nên gửi tặng bằng chức năng chuyển voucher sẵn có. */
export default function GiftCards() {
  const router = useRouter();
  const [store, setStore] = useState<RiderStore | null>(null);
  const [cards, setCards] = useState<Promotion[]>([]);
  const [amount, setAmount] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useFocusEffect(useCallback(() => {
    api.get<RiderStore>("/membership/store").then((s) => { setStore(s); setAmount((a) => a ?? s.gift_amounts[1] ?? s.gift_amounts[0] ?? null); }).catch((e: Error) => setError(e.message));
    api.get<Promotion[]>("/vouchers").then((l) => setCards(l.filter((p) => p.code.startsWith("QT")))).catch(() => undefined);
  }, []));

  async function buy() {
    setBusy(true);
    setError(null);
    try {
      const o = await api.post<RiderOrder>("/membership/orders", { kind: "gift_card", amount }, { idempotent: true });
      router.push(`/order/${o.id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen back footer={store ? <Button title={store.open ? tr("Mua thẻ {0}", formatVnd(amount ?? 0)) : tr("Sắp mở bán")} disabled={!store.open || !amount} loading={busy} onPress={buy} /> : undefined}>
      <H1>{tr("Thẻ quà tặng")}</H1>
      {error ? <Note tone="danger">{error}</Note> : null}
      {store ? (
        <>
          <BrandBanner style={{ minHeight: 168 }}>
            <Text style={{ fontFamily: font.medium, fontSize: 14, color: "rgba(255,255,255,0.8)" }}>{tr("Một chuyến về nhà an toàn")}</Text>
            <Text numberOfLines={1} adjustsFontSizeToFit style={{ fontFamily: font.bold, fontSize: 32, lineHeight: 40, color: color.onColor }}>{formatVnd(amount ?? 0)}</Text>
          </BrandBanner>
          <View accessibilityRole="radiogroup" accessibilityLabel={tr("Mệnh giá")} style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
            {store.gift_amounts.map((a) => {
              const on = a === amount;
              return (
                <Pressable key={a} accessibilityRole="radio" accessibilityState={{ checked: on }} onPress={() => { tap(); setAmount(a); }}
                  style={{ flexBasis: "46%", flexGrow: 1, height: 58, borderRadius: 16, borderWidth: 2, borderColor: on ? color.primary : color.line, backgroundColor: on ? color.primarySoft : color.paper, alignItems: "center", justifyContent: "center" }}>
                  <Text style={[type.title, on && { color: color.primaryDeep }]}>{formatVnd(a)}</Text>
                </Pressable>
              );
            })}
          </View>
          <P muted>{tr("Mỗi thẻ dùng một lần cho một chuyến có cước từ mệnh giá trở lên, hạn {0} ngày. Mua xong bạn tự dùng hoặc gửi tặng qua số điện thoại.", store.gift_valid_days)}</P>
          {cards.length ? (
            <Section title={tr("Thẻ của bạn")}>
              {cards.map((p, i) => <MenuRow key={p.code} icon="gift" title={formatVnd(p.amount_off ?? 0)} subtitle={`${p.code}${p.ends_at ? tr(" · hạn {0}", formatDate(p.ends_at)) : ""}`} onPress={() => router.push("/promotions")} last={i === cards.length - 1} />)}
            </Section>
          ) : null}
        </>
      ) : null}
    </Screen>
  );
}
