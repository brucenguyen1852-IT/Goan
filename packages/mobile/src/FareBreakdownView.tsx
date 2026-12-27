import { tr } from "./i18n";
import { View } from "react-native";
import { formatVnd } from "./format";
import { KV, P } from "./ui";
import type { FareBreakdown } from "./types";

export function FareBreakdownView({ fare, totalLabel = tr("Tạm tính"), footnote }: { fare: FareBreakdown; totalLabel?: string; footnote?: string }) {
  const surcharge = Number(fare.pickup_surcharge) > 0;
  const rounding = Number(fare.rounding ?? 0);
  const topUp = Number(fare.final_fare) - rounding - Number(fare.waiting_fee ?? 0) - Number(fare.subtotal);
  return (
    <View style={{ gap: 2 }}>
      <KV k={tr("Phí nền")} v={formatVnd(fare.base_fee)} />
      <KV k={tr("Theo quãng đường")} v={formatVnd(fare.distance_fee)} />
      <KV k={tr("Theo thời gian")} v={formatVnd(fare.time_fee)} />
      {surcharge ? <KV k={tr("Phụ thu đón xa")} v={formatVnd(fare.pickup_surcharge)} /> : null}
      {Number(fare.waiting_fee ?? 0) > 0 ? <KV k={tr("Phí chờ tại điểm đón")} v={formatVnd(fare.waiting_fee ?? 0)} /> : null}
      {topUp > 0 ? <KV k={tr("Bù cước tối thiểu khung giờ")} v={formatVnd(topUp)} /> : null}
      <RoundingLine amount={rounding} />
      <KV k={totalLabel} v={formatVnd(fare.final_fare)} total />
      {footnote ? <P muted style={{ marginTop: 6 }}>{footnote}</P> : null}
    </View>
  );
}

export function RoundingLine({ amount }: { amount: number }) {
  return amount ? <KV k={tr("Làm tròn nghìn đồng")} v={`${amount < 0 ? "−" : "+"}${formatVnd(Math.abs(amount))}`} /> : null;
}
