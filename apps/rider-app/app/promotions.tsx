import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Text, View } from "react-native";
import { Button, Card, Empty, Field, H1, Icon, Note, Row, Screen, Section, VoucherCard, VoucherCenter, color, tr, type, type Promotion } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

/** Ưu đãi: mã đang chạy và voucher riêng. `?pick=1` khi mở từ màn đặt xe — chọn xong quay lại. */
export default function Promotions() {
  const router = useRouter();
  const { pick } = useLocalSearchParams<{ pick?: string }>();
  const picking = pick === "1";
  const { promoCode, setDraft } = useRider();
  const [items, setItems] = useState<Promotion[] | null>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);

  useFocusEffect(useCallback(() => {
    api.get<Promotion[]>("/promotions").then((l) => setItems([...l].sort((a, b) => Number(b.usable) - Number(a.usable)))).catch((e: Error) => setError(e.message));
  }, []));

  function choose(c: string) {
    setDraft({ promoCode: c.trim().toUpperCase() });
    if (picking) router.canGoBack() ? router.back() : router.replace("/quote");
  }

  return (
    <Screen back>
      <H1>{picking ? tr("Chọn ưu đãi") : tr("Ưu đãi")}</H1>
      {picking ? (
        <View style={{ flexDirection: "row", gap: 8, alignItems: "flex-end" }}>
          <View style={{ flex: 1 }}><Field label={tr("Nhập mã")} value={code} onChangeText={(t) => setCode(t.toUpperCase())} autoCapitalize="characters" placeholder={tr("Ví dụ: GOAN50")} /></View>
          <View style={{ width: 110 }}><Button title={tr("Áp dụng")} disabled={code.trim().length < 3} onPress={() => choose(code)} /></View>
        </View>
      ) : <VoucherCenter api={api} onUse={(c) => { choose(c); router.push("/search"); }} />}
      {!picking && promoCode ? <Note>{tr("Chuyến tới sẽ dùng mã {0}.", promoCode)}</Note> : null}
      {error ? <Note tone="danger">{error}</Note> : null}
      <Text accessibilityRole="header" style={type.title}>{tr("Mã đang chạy")}</Text>
      {items && !items.length ? <Card><Empty illo="ticket" title={tr("Hiện chưa có ưu đãi nào. Giới thiệu bạn bè để nhận voucher.")} /></Card> : null}
      {items?.map((p) => {
        const selected = promoCode === p.code;
        return (
          <VoucherCard key={p.code} p={p} note={p.usable ? null : p.reason}>
            {p.usable ? (
              <View style={{ marginTop: 6 }}>
                {selected ? <Button variant="secondary" title={tr("Đang dùng, chạm để bỏ")} onPress={() => setDraft({ promoCode: null })} />
                  : <Button variant="secondary" title={tr("Dùng mã này")} onPress={() => choose(p.code)} />}
              </View>
            ) : null}
          </VoucherCard>
        );
      })}
      <Section><Row title={tr("Giới thiệu bạn bè")} subtitle={tr("Bạn bè được giảm chuyến đầu, bạn nhận voucher khi họ đi xong.")} icon={<Icon name="users" size={20} color={color.primaryDeep} />} right={<Icon name="chevron-right" size={18} color={color.muted} />} onPress={() => router.push("/referral")} last /></Section>
    </Screen>
  );
}
