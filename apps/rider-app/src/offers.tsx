import { useFocusEffect } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Linking, Pressable, Text, View } from "react-native";
import { Appear, Button, Card, SheetCard, color, font, getLang, tap, tr, type, type HeardFrom, type OfferVia, type Offers } from "@goan/mobile";
import { api } from "@/api";
import { pushBlocked } from "@/push";

export function useOffers() {
  const [lang] = useState(getLang);
  const [offers, setOffers] = useState<Offers | null>(null);
  const load = useCallback(async () => setOffers(await api.get<Offers>(`/offers?lang=${lang}`)), [lang]);
  const save = useCallback(async (via: OfferVia, granted: boolean, source: "settings" | "home") => setOffers(await api.put<Offers>("/offers", { via, granted, source, lang })), [lang]);
  return { offers, load, save };
}

const sources = (): [HeardFrom, string][] => [
  ["facebook", "Facebook"], ["tiktok", "TikTok"], ["google", "Google"], ["zalo", "Zalo"],
  ["friend", tr("Bạn bè")], ["partner", tr("Quán, nhà hàng")], ["print", tr("Tờ rơi")], ["other", tr("Khác")],
];

export function AskCard() {
  const { offers, load, save } = useOffers();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [answered, setAnswered] = useState(false);
  const [thanks, setThanks] = useState<string | null>(null);
  useFocusEffect(useCallback(() => { if (!answered) load().catch(() => undefined); }, [load, answered]));
  useEffect(() => {
    if (!thanks) return;
    const t = setTimeout(() => setThanks(null), 5000);
    return () => clearTimeout(t);
  }, [thanks]);

  async function answer(job: () => Promise<string | null>) {
    setBusy(true);
    setError(null);
    try {
      setThanks(await job());
      setAnswered(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const heard = (source: HeardFrom | "skip") => answer(async () => {
    await api.post("/offers/source", { source });
    return source === "skip" ? null : tr("Cảm ơn bạn đã cho GoAn biết.");
  });
  const consent = (granted: boolean) => answer(async () => {
    await save("push", granted, "home");
    if (!granted) return null;
    return (await pushBlocked().catch(() => false))
      ? tr("Đã bật. Điện thoại đang tắt thông báo của GoAn, bạn mở lại trong phần cài đặt của máy thì mới nhận được.")
      : tr("Đã bật. Muốn tắt thì vào Tài khoản, mục Nhận ưu đãi.");
  });

  if (thanks) return <Card><Text accessibilityLiveRegion="polite" style={type.body}>{thanks}</Text></Card>;
  if (answered || !offers || !(offers.ask_source || offers.invite)) return null;
  const problem = error ? <Text accessibilityRole="alert" style={[type.caption, { color: color.danger }]}>{error}</Text> : null;
  return (
    <Appear>
      {offers.ask_source ? (
        <Card style={{ paddingTop: 6 }}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
            <Text accessibilityRole="header" style={[type.bodyStrong, { flex: 1 }]}>{tr("Bạn biết GoAn từ đâu?")}</Text>
            <Pressable accessibilityRole="button" disabled={busy} onPress={() => { tap(); void heard("skip"); }} style={{ minHeight: 44, minWidth: 44, alignItems: "flex-end", justifyContent: "center" }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 14, color: color.primaryDeep }}>{tr("Bỏ qua")}</Text>
            </Pressable>
          </View>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
            {sources().map(([key, label]) => (
              <Pressable key={key} accessibilityRole="button" disabled={busy} onPress={() => { tap(); void heard(key); }} style={({ pressed }) => ({ minHeight: 44, paddingHorizontal: 14, borderRadius: 22, justifyContent: "center", borderWidth: 1, borderColor: color.border, backgroundColor: pressed ? color.field : color.paper })}>
                <Text style={{ fontFamily: font.medium, fontSize: 14, color: color.text }}>{label}</Text>
              </Pressable>
            ))}
          </View>
          {problem}
        </Card>
      ) : (
        <Card>
          <Text accessibilityRole="header" style={type.bodyStrong}>{tr("Nhận ưu đãi từ GoAn?")}</Text>
          <Text style={type.caption}>{offers.wording.push}</Text>
          {problem}
          <View style={{ flexDirection: "row", gap: 8, marginTop: 4 }}>
            <View style={{ flex: 1 }}><Button variant="secondary" title={tr("Không")} disabled={busy} onPress={() => consent(false)} /></View>
            <View style={{ flex: 1 }}><Button variant="secondary" title={tr("Đồng ý")} disabled={busy} onPress={() => consent(true)} /></View>
          </View>
        </Card>
      )}
    </Appear>
  );
}

export function ReviewCard() {
  const { offers, load } = useOffers();
  useEffect(() => { load().catch(() => undefined); }, [load]);
  const url = offers?.review_url;
  if (!url?.startsWith("https://")) return null;
  return (
    <SheetCard>
      <Text style={type.bodyStrong}>{tr("Đánh giá GoAn trên Google")}</Text>
      <Text style={type.caption}>{tr("Vài dòng của bạn giúp người khác biết chuyến đi cùng GoAn thế nào.")}</Text>
      <Button variant="secondary" title={tr("Mở Google")} onPress={() => { Linking.openURL(url).catch(() => undefined); }} />
    </SheetCard>
  );
}
