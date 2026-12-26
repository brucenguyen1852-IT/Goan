import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Text, View } from "react-native";
import { BrandBanner, Button, H1, Icon, KV, Note, P, Screen, Section, color, font, formatDate, formatVnd, tr, type, type RiderOrder, type RiderStore } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

/** Gói hội viên trả trước theo tháng: giảm giá một số chuyến. */
export default function Membership() {
  const router = useRouter();
  const setDraft = useRider((s) => s.setDraft);
  const [store, setStore] = useState<RiderStore | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useFocusEffect(useCallback(() => {
    api.get<RiderStore>("/membership/store").then(setStore).catch((e: Error) => setError(e.message));
  }, []));

  async function buy() {
    setBusy(true);
    setError(null);
    try {
      const o = await api.post<RiderOrder>("/membership/orders", { kind: "membership" }, { idempotent: true });
      router.push(`/order/${o.id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const plan = store?.plan;
  const mine = store?.membership;
  const usable = !!mine && mine.trips_left > 0;
  return (
    <Screen back footer={!store ? undefined : mine
      ? <Button title={usable ? tr("Dùng cho chuyến tới") : tr("Bạn đã dùng hết lượt")} disabled={!usable} onPress={() => { setDraft({ promoCode: mine.code }); router.push("/search"); }} />
      : <Button title={store.open ? tr("Mua gói {0}", formatVnd(store.plan.price)) : tr("Sắp mở bán")} disabled={!store.open} loading={busy} onPress={buy} />}>
      <H1>{tr("Hội viên GoAn")}</H1>
      {error ? <Note tone="danger">{error}</Note> : null}
      {plan ? (
        <>
          <BrandBanner>
            <Text style={{ fontFamily: font.bold, fontSize: 26, lineHeight: 32, color: color.onColor }}>{tr("Giảm {0}% mỗi chuyến", plan.percent)}</Text>
            <Text style={{ fontFamily: font.medium, fontSize: 14, color: "rgba(255,255,255,0.8)" }}>{tr("{0} cho {1} ngày", formatVnd(plan.price), plan.days)}</Text>
          </BrandBanner>
          {mine ? (
            <Section title={tr("Gói của bạn")}>
              <View style={{ paddingVertical: 10 }}>
                <KV k={tr("Còn lại")} v={tr("{0} chuyến", mine.trips_left)} />
                {mine.ends_at ? <KV k={tr("Hết hạn")} v={formatDate(mine.ends_at)} /> : null}
              </View>
            </Section>
          ) : null}
          <Section title={tr("Bạn được gì")}>
            <View style={{ paddingVertical: 12, gap: 12 }}>
              {[
                tr("Giảm {0}%, tối đa {1} mỗi chuyến.", plan.percent, formatVnd(plan.max_discount)),
                tr("Dùng cho {0} chuyến trong {1} ngày.", plan.trips, plan.days),
                tr("Tài xế vẫn nhận đủ tiền, GoAn trả phần giảm."),
              ].map((t) => <View key={t} style={{ flexDirection: "row", gap: 10 }}><Icon name="check-circle" size={20} /><Text style={[type.body, { flex: 1 }]}>{t}</Text></View>)}
            </View>
          </Section>
          <P muted>{tr("Trả một lần bằng chuyển khoản, không tự gia hạn. Gói chỉ dùng cho tài khoản này và không cộng dồn với mã khác trong cùng chuyến.")}</P>
        </>
      ) : null}
    </Screen>
  );
}
