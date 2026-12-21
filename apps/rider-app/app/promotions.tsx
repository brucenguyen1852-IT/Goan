import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { Button, Empty, Field, H1, Note, P, Screen, VoucherCenter, color, font, formatDate, formatVnd, promoHeadline, type, type Promotion, tr, Icon } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

const headline = promoHeadline;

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
    api.get<Promotion[]>("/promotions").then(setItems).catch((e: Error) => setError(e.message));
  }, []));

  function choose(c: string) {
    setDraft({ promoCode: c.trim().toUpperCase() });
    if (picking) router.canGoBack() ? router.back() : router.replace("/quote");
  }

  return (
    <Screen back>
      <H1>{tr("Ưu đãi")}</H1>
      <View style={{ flexDirection: "row", gap: 8, alignItems: "flex-end" }}>
        <View style={{ flex: 1 }}><Field label={tr("Nhập mã")} value={code} onChangeText={(t) => setCode(t.toUpperCase())} autoCapitalize="characters" placeholder={tr("Ví dụ: GOAN50")} /></View>
        <View style={{ width: 110 }}><Button title={tr("Áp dụng")} disabled={code.trim().length < 3} onPress={() => choose(code)} /></View>
      </View>
      {!picking && promoCode ? <Note>{tr("Đang chọn mã")} {promoCode} {tr("cho chuyến tới.")}</Note> : null}
      {error ? <Note tone="danger">{error}</Note> : null}
      {items && !items.length ? <Empty title={tr("Hiện chưa có ưu đãi nào. Giới thiệu bạn bè để nhận voucher.")} /> : null}
      {items?.map((p) => {
        const selected = promoCode === p.code;
        return (
          <Pressable key={p.code} accessibilityRole="button" disabled={!p.usable} onPress={() => choose(p.code)}
            style={{ borderRadius: 14, borderWidth: selected ? 2 : 1, borderColor: selected ? color.green : color.line, padding: 14, gap: 6, opacity: p.usable ? 1 : 0.55, flexDirection: "row" }}>
            <View style={{ width: 6, borderRadius: 3, backgroundColor: p.kind === "reward" ? color.green : color.ink, marginRight: 8 }} />
            <View style={{ flex: 1, gap: 3 }}>
              <Text style={{ fontFamily: font.bold, fontSize: 17, color: color.ink }}>{headline(p)}</Text>
              <Text style={type.bodyStrong}>{p.title}</Text>
              {p.description ? <Text style={type.caption}>{p.description}</Text> : null}
              <Text style={type.caption}>
                {tr("Mã")} <Text style={{ fontFamily: font.semibold, color: color.ink }}>{p.code}</Text>
                {Number(p.min_fare) > 0 ? tr(". Chuyến từ {0}", formatVnd(p.min_fare)) : ""}
                {p.min_distance_km ? tr(". Từ {0} km", Number(p.min_distance_km).toLocaleString("vi-VN")) : ""}
                {p.ends_at ? tr(". Hạn {0}", formatDate(p.ends_at)) : ""}
              </Text>
              {p.conditions_note ? <Text style={type.caption}>{p.conditions_note}</Text> : null}
              {!p.usable && p.reason ? <Text style={[type.caption, { color: color.danger }]}>{p.reason}</Text> : null}
            </View>
            {selected ? <Icon name="check-circle" size={22} color={color.green} /> : null}
          </Pressable>
        );
      })}
      {!picking ? <VoucherCenter api={api} onUse={(c) => { choose(c); router.push("/search"); }} /> : null}
      <Pressable accessibilityRole="button" onPress={() => router.push("/referral")} style={{ backgroundColor: color.greenSoft, borderRadius: 14, padding: 16, flexDirection: "row", gap: 12, alignItems: "center" }}>
        <Icon name="users" size={22} color={color.greenDeep} />
        <View style={{ flex: 1 }}>
          <Text style={[type.bodyStrong, { color: color.greenDeep }]}>{tr("Giới thiệu bạn bè")}</Text>
          <P muted>{tr("Bạn bè được giảm chuyến đầu, bạn nhận voucher khi họ đi xong.")}</P>
        </View>
        <Icon name="chevron-right" size={20} color={color.greenDeep} />
      </Pressable>
    </Screen>
  );
}
