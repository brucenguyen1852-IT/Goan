import { Text, View } from "react-native";
import { hoursName, spanText, useHire } from "./errand";
import { formatVnd } from "./format";
import { tr } from "./i18n";
import { color, type } from "./theme";
import { SheetCard } from "./TripKit";
import type { Hire } from "./types";

export function HireCard({ hire }: { hire: Hire }) {
  const t = useHire(hire)!;
  const part = Math.min(1, t.used / hire.minutes);
  return (
    <SheetCard style={{ gap: 8 }}>
      <Text style={type.display}>{t.over ? tr("Quá giờ {0}", spanText(t.over)) : !hire.running ? tr("Đã đi {0}", spanText(t.used)) : t.left ? tr("Còn {0}", spanText(t.left)) : tr("Vừa hết {0}", hoursName(hire.minutes))}</Text>
      <View accessibilityRole="progressbar" accessibilityValue={{ min: 0, max: hire.minutes, now: Math.min(t.used, hire.minutes) }} style={{ height: 6, borderRadius: 3, backgroundColor: color.border, overflow: "hidden" }}>
        <View style={{ width: `${part * 100}%`, height: 6, backgroundColor: t.over ? color.danger : color.accent }} />
      </View>
      <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 12 }}>
        <Text style={type.caption}>{hire.running ? tr("Đã đi {0} trong gói {1}", spanText(t.used), hoursName(hire.minutes)) : tr("Gói {0}", hoursName(hire.minutes))}</Text>
        {t.over ? <Text style={[type.bodyStrong, { fontVariant: ["tabular-nums"] }]}>{`+${formatVnd(t.fee)}`}</Text> : null}
      </View>
    </SheetCard>
  );
}
