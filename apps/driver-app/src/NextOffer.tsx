import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { isHourly, serviceName, Appear, Button, color, elevation, font, formatVnd, tap, tr, type } from "@goan/mobile";
import { offerGoal, skipOffer, takeOffer, useOfferClock } from "@/offer";
import { useShift } from "@/shift";

export function NextOffer() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const waiting = useShift((s) => s.offer);
  const offer = waiting?.after_current ? waiting : null;
  const left = useOfferClock(offer);
  const [said, setSaid] = useState<string | null>(null);
  useEffect(() => {
    if (!said) return;
    const t = setTimeout(() => setSaid(null), 5000);
    return () => clearTimeout(t);
  }, [said]);
  if (!offer && !said) return null;
  const accept = () => {
    if (!offer) return;
    tap("success");
    takeOffer(offer)
      .then((t) => {
        if (t.queued) setSaid(tr("Đã giữ chuyến tiếp theo. Bạn cứ chạy xong chuyến này."));
        else router.push(`/trip/${t.id}`);
      })
      .catch((e: Error) => setSaid(e.message));
  };
  return (
    <View pointerEvents="box-none" style={{ position: "absolute", left: 12, right: 12, top: insets.top + 8 }}>
      <Appear key={offer?.trip_id ?? "said"}>
        <View accessibilityLiveRegion="polite" style={{ backgroundColor: color.paper, borderRadius: 22, overflow: "hidden", ...elevation() }}>
          {offer ? (
            <>
              <View style={{ height: 4, backgroundColor: color.primarySoft }}><View style={{ height: 4, width: `${(left / 20) * 100}%`, backgroundColor: left <= 5 ? color.danger : color.accent }} /></View>
              <View style={{ padding: 14, gap: 12 }}>
                <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
                  <View style={{ flex: 1, gap: 2 }}>
                    <Text style={type.title}>{tr("Chuyến tiếp theo gần đây")}</Text>
                    <Text numberOfLines={1} style={type.caption}>{tr("Đón: {0}", offer.pickup.address ?? tr("điểm đón"))}</Text>
                    <Text numberOfLines={1} style={type.caption}>{isHourly(offer) ? `${serviceName(offer)}. ${offerGoal(offer)}` : tr("Đến: {0}", offerGoal(offer))}</Text>
                  </View>
                  <View style={{ alignItems: "flex-end" }}>
                    <Text style={type.caption}>{tr("Bạn nhận")}</Text>
                    <Text style={{ fontFamily: font.bold, fontSize: 20, fontVariant: ["tabular-nums"], color: color.text }}>{formatVnd(offer.driver_payout ?? offer.estimated_fare ?? 0)}</Text>
                  </View>
                </View>
                <View style={{ flexDirection: "row", gap: 10 }}>
                  <View style={{ width: 104 }}><Button variant="secondary" title={tr("Bỏ qua")} onPress={skipOffer} /></View>
                  <View style={{ flex: 1 }}><Button variant="go" title={tr("Nhận chuyến · {0}s", left)} onPress={accept} /></View>
                </View>
              </View>
            </>
          ) : <Text style={[type.bodyStrong, { padding: 16 }]}>{said}</Text>}
        </View>
      </Appear>
    </View>
  );
}
