import { Text, View } from "react-native";
import { hoursName, spanText, useHire } from "./errand";
import { formatVnd } from "./format";
import { tr } from "./i18n";
import { color, type } from "./theme";
import { SheetCard } from "./TripKit";
import type { Trip } from "./types";
import { KV } from "./ui";

export function HireCard({ trip }: { trip: Trip }) {
  const hire = trip.hire!;
  const waiting = Number(trip.waiting_fee ?? 0);
  const t = useHire(hire, waiting)!;
  const part = Math.min(1, t.used / hire.minutes);
  const more = t.over > 0 || waiting > 0;
  return (
    <SheetCard style={{ gap: 8 }}>
      <Text style={type.display}>{t.over ? tr("Quá giờ {0}", spanText(t.over)) : !hire.running ? tr("Đã đi {0}", spanText(t.used)) : t.left ? tr("Còn {0}", spanText(t.left)) : tr("Vừa hết {0}", hoursName(hire.minutes))}</Text>
      <View accessibilityRole="progressbar" accessibilityValue={{ min: 0, max: hire.minutes, now: Math.min(t.used, hire.minutes) }} style={{ height: 6, borderRadius: 3, backgroundColor: color.border, overflow: "hidden" }}>
        <View style={{ width: `${part * 100}%`, height: 6, backgroundColor: t.over ? color.danger : color.accent }} />
      </View>
      {hire.running ? <Text style={type.caption}>{tr("Đã đi {0} trong gói {1}", spanText(t.used), hoursName(hire.minutes))}</Text> : null}
      {more || !hire.running ? <KV k={tr("Gói {0}", hoursName(hire.minutes))} v={formatVnd(hire.price)} /> : null}
      {waiting > 0 ? <KV k={tr("Phí chờ tại điểm đón")} v={formatVnd(waiting)} /> : null}
      {t.over ? <KV k={tr("Quá giờ {0}", spanText(t.over))} v={formatVnd(t.fee)} /> : null}
      {more && hire.running ? <KV k={tr("Tạm tính")} v={formatVnd(t.total)} /> : null}
      {more && hire.running && Number(trip.discount_amount ?? 0) > 0 ? <Text style={type.caption}>{tr("Chưa trừ mã giảm giá")}</Text> : null}
    </SheetCard>
  );
}
