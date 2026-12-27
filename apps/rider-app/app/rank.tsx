import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { Text, View } from "react-native";
import { Card, H1, Icon, Note, P, Screen, Tag, color, font, tr, tierMedal, type, type Rank } from "@goan/mobile";
import { api } from "@/api";

/** Các hạng và quyền lợi. Danh sách lấy từ máy chủ: máy chủ cũng là nơi áp quyền lợi đó. */
export default function RankScreen() {
  const [rank, setRank] = useState<Rank | null>(null);
  const [error, setError] = useState<string | null>(null);
  useFocusEffect(useCallback(() => {
    api.get<Rank>("/membership/rank").then(setRank).catch((e: Error) => setError(e.message));
  }, []));
  const base = rank?.tiers[0];
  return (
    <Screen back>
      <H1>{tr("Hạng thành viên")}</H1>
      {error ? <Note tone="danger">{error}</Note> : null}
      {rank ? <P>{tr("Bạn đã đi {0} chuyến trong 12 tháng qua.", rank.trips)}</P> : null}
      {rank?.tiers.map((t) => {
        const mine = t.key === rank.tier;
        const reached = rank.trips >= t.min_trips;
        return (
          <Card key={t.key} style={mine ? { borderColor: color.primary, borderWidth: 2 } : undefined}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
              <View style={{ opacity: reached ? 1 : 0.45 }}><Icon name={tierMedal(t.key)} size={44} /></View>
              <View style={{ flex: 1 }}>
                <Text style={type.title}>{tr(t.name)}</Text>
                <Text style={type.caption}>{t.min_trips ? tr("Từ {0} chuyến", t.min_trips) : tr("Có ngay khi đăng ký")}</Text>
              </View>
              {mine ? <Tag>{tr("Hạng của bạn")}</Tag> : null}
            </View>
            <Perk text={tr("Hẹn trước cùng lúc {0} chuyến", t.scheduled_trips)} strong={!!base && t.scheduled_trips > base.scheduled_trips} />
            {t.priority_support ? <Perk text={tr("Yêu cầu hỗ trợ được xử lý trước")} strong /> : null}
          </Card>
        );
      })}
      <P muted>{tr("Hạng tính theo chuyến đã hoàn thành từ 1 km trở lên trong 12 tháng gần nhất, cập nhật sau mỗi chuyến.")}</P>
    </Screen>
  );
}

function Perk({ text, strong }: { text: string; strong?: boolean }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
      <Icon name="check" size={16} mono color={strong ? color.primaryDeep : color.muted} />
      <Text style={[type.body, { flex: 1 }, strong && { fontFamily: font.semibold }]}>{text}</Text>
    </View>
  );
}
