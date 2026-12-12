import { View } from "react-native";
import { formatVnd } from "./format";
import { KV, P } from "./ui";
import type { FareBreakdown } from "./types";

/** Bảng cước minh bạch cho khách: KHÔNG hiện take-rate, ký quỹ hay phần tài xế (tài liệu §2.1). */
export function FareBreakdownView({ fare, totalLabel = "Tạm tính", footnote }: { fare: FareBreakdown; totalLabel?: string; footnote?: string }) {
  const surcharge = Number(fare.pickup_surcharge) > 0;
  const minApplied = Number(fare.final_fare) > Number(fare.subtotal);
  return (
    <View style={{ gap: 2 }}>
      <KV k="Phí nền (gồm bảo hiểm)" v={formatVnd(fare.base_fee)} />
      <KV k="Theo quãng đường" v={formatVnd(fare.distance_fee)} />
      <KV k="Theo thời gian" v={formatVnd(fare.time_fee)} />
      {surcharge ? <KV k="Phụ thu đón xa" v={formatVnd(fare.pickup_surcharge)} /> : null}
      {minApplied ? <KV k="Bù cước tối thiểu khung giờ" v={formatVnd(Number(fare.final_fare) - Number(fare.subtotal))} /> : null}
      <KV k={totalLabel} v={formatVnd(fare.final_fare)} total />
      {footnote ? <P muted style={{ marginTop: 6 }}>{footnote}</P> : null}
    </View>
  );
}
