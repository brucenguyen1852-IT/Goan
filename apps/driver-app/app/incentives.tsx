import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { Text, View } from "react-native";
import { Empty, H1, Note, P, Screen, Section, color, font, formatDate, formatTime, formatVnd, type, type Incentives, tr } from "@goan/mobile";
import { api } from "@/api";

/** Thưởng: tiến độ từng chương trình kỳ này, và lịch sử thưởng đã vào ví. */
export default function IncentivesScreen() {
  const [data, setData] = useState<Incentives | null>(null);
  const [error, setError] = useState<string | null>(null);
  useFocusEffect(useCallback(() => {
    api.get<Incentives>("/incentives/me").then(setData).catch((e: Error) => setError(e.message));
  }, []));

  return (
    <Screen back>
      <H1>{tr("Thưởng")}</H1>
      <P muted>{tr("Đạt mốc là cộng vào ví, rút được sau 24 giờ.")}</P>
      <P muted>{tr("Tính chuyến từ 1 km và 5 phút trở lên, mỗi khách tối đa 2 chuyến trong một kỳ.")}</P>
      {error ? <Note tone="danger">{error}</Note> : null}
      {data?.programs.map((p) => {
        const pct = Math.min(1, p.trips / p.target_trips);
        const done = p.awarded;
        return (
          <View key={p.code} style={{ borderRadius: 22, padding: 16, gap: 10, backgroundColor: done ? color.primarySoft : color.paper }}>
            <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 12 }}>
              <View style={{ flex: 1, gap: 2 }}>
                <Text style={[type.title, { fontSize: 17 }]}>{p.title}</Text>
                <Text style={type.caption}>{p.description}</Text>
              </View>
              <Text style={{ fontFamily: font.bold, fontSize: 18, color: done ? color.primaryDeep : color.ink }}>+{formatVnd(p.reward)}</Text>
            </View>
            <View style={{ height: 8, borderRadius: 4, backgroundColor: done ? color.paper : color.field, overflow: "hidden" }}>
              <View style={{ height: 8, width: `${pct * 100}%`, backgroundColor: color.primary, borderRadius: 4 }} />
            </View>
            <Text style={[type.caption, { color: done ? color.primaryDeep : color.muted }]}>
              {done
                ? tr("Đã nhận thưởng kỳ này")
                : tr("{0}/{1} chuyến{2}. {3}", p.trips, p.target_trips, p.min_rating ? tr(", đánh giá {0}/{1}", p.rating?.toFixed(2).replace(".", ",") ?? "—", p.min_rating.toFixed(1).replace(".", ",")) : "", p.period === "day" ? tr("Hết hạn cuối ngày hôm nay") : tr("Hết hạn {0} lúc {1}", formatDate(p.ends_at), formatTime(p.ends_at)))}
            </Text>
          </View>
        );
      })}
      <Text style={[type.title, { marginTop: 8 }]}>{tr("Đã nhận")}</Text>
      <Section>
        {data && !data.history.length ? <Empty illo="medal" title={tr("Chưa có khoản thưởng nào. Hoàn thành mốc đầu tiên để nhận.")} /> : null}
        {data?.history.map((h) => (
          <View key={`${h.program_code}-${h.period_key}`} style={{ flexDirection: "row", justifyContent: "space-between", paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: color.line }}>
            <View><Text style={type.bodyStrong}>{h.title}</Text><Text style={type.caption}>{formatDate(h.created_at)}, {formatTime(h.created_at)}</Text></View>
            <Text style={{ fontFamily: font.bold, fontSize: 17, color: color.primaryDeep }}>+{formatVnd(h.amount)}</Text>
          </View>
        ))}
      </Section>
    </Screen>
  );
}
