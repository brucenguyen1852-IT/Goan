import { tr } from "./i18n";
import { View } from "react-native";
import { formatVnd } from "./format";
import { KV, P } from "./ui";
import type { FareBreakdown } from "./types";

/** Bảng cước minh bạch cho khách: KHÔNG hiện take-rate, ký quỹ hay phần tài xế (tài liệu §2.1). */
export function FareBreakdownView({ fare, totalLabel = tr("Tạm tính"), footnote }: { fare: FareBreakdown; totalLabel?: string; footnote?: string }) {
  const surcharge = Number(fare.pickup_surcharge) > 0;
  const minApplied = Number(fare.final_fare) > Number(fare.subtotal);
  return (
    <View style={{ gap: 2 }}>
      <KV k={tr("Phí nền (gồm bảo hiểm)")} v={formatVnd(fare.base_fee)} />
      <KV k={tr("Theo quãng đường")} v={formatVnd(fare.distance_fee)} />
      <KV k={tr("Theo thời gian")} v={formatVnd(fare.time_fee)} />
      {surcharge ? <KV k={tr("Phụ thu đón xa")} v={formatVnd(fare.pickup_surcharge)} /> : null}
      {Number(fare.waiting_fee ?? 0) > 0 ? <KV k={tr("Phí chờ tại điểm đón")} v={formatVnd(fare.waiting_fee ?? 0)} /> : null}
      {minApplied ? <KV k={tr("Bù cước tối thiểu khung giờ")} v={formatVnd(Number(fare.final_fare) - Number(fare.subtotal))} /> : null}
      <KV k={totalLabel} v={formatVnd(fare.final_fare)} total />
      {footnote ? <P muted style={{ marginTop: 6 }}>{footnote}</P> : null}
    </View>
  );
}
