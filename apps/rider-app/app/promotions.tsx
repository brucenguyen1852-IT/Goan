import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Text, View } from "react-native";
import { Button, Empty, Field, Icon, Note, Row, Screen, Section, VoucherCard, VoucherCenter, color, tr, type, type Promotion } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

export default function Promotions() {
  const router = useRouter();
  const { pick } = useLocalSearchParams<{ pick?: string }>();
  const picking = pick === "1";
  const { promoCode, newTrip, setDraft } = useRider();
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
    <Screen back title={picking ? tr("Chọn ưu đãi") : tr("Ưu đãi")}>
      {picking ? (
        <View style={{ flexDirection: "row", gap: 8, alignItems: "flex-end" }}>
          <View style={{ flex: 1 }}><Field label={tr("Nhập mã")} value={code} onChangeText={(t) => setCode(t.toUpperCase())} autoCapitalize="characters" placeholder={tr("Ví dụ: GOAN50")} /></View>
          <View style={{ width: 110 }}><Button title={tr("Áp dụng")} disabled={code.trim().length < 3} onPress={() => choose(code)} /></View>
        </View>
      ) : <VoucherCenter api={api} onUse={(c) => { newTrip(); choose(c); router.push("/search"); }} />}
      {!picking && promoCode ? <Note>{tr("Chuyến tới sẽ dùng mã {0}.", promoCode)}</Note> : null}
      {error ? <Note tone="danger">{error}</Note> : null}
      {items?.length ? <Text accessibilityRole="header" style={type.title}>{tr("Mã đang chạy")}</Text> : null}
      {items && !items.length ? <Empty illo="ticket" title={tr("Hiện chưa có mã nào đang chạy.")} /> : null}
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
      <Section><Row title={tr("Giới thiệu bạn bè")} icon={<Icon name="users" size={20} color={color.primaryDeep} />} right={<Icon name="chevron-right" size={18} color={color.muted} />} onPress={() => router.push("/referral")} last /></Section>
    </Screen>
  );
}
