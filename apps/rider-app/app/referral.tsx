import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { Share, Text, View } from "react-native";
import { Button, H1, Note, P, Screen, color, font, formatVnd, type, type Referral, tr, Icon } from "@goan/mobile";
import { api } from "@/api";

/** Giới thiệu bạn bè: mã riêng của khách, chia sẻ, đếm số bạn đã đi chuyến đầu. */
export default function ReferralScreen() {
  const [r, setR] = useState<Referral | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  useFocusEffect(useCallback(() => {
    api.get<Referral>("/promotions/referral").then(setR).catch((e: Error) => setError(e.message));
  }, []));

  const message = r
    ? tr("Mình hay dùng GoAn khi đi nhậu: tài xế lái xe của mình về tận nhà. Nhập mã {0} để được giảm {1} chuyến đầu nhé.", r.code, formatVnd(r.friend_discount))
    : "";

  async function share() {
    try {
      await Share.share({ message });
    } catch {
      /* người dùng đóng bảng chia sẻ */
    }
  }

  async function copy() {
    try {
      await (globalThis.navigator as Navigator | undefined)?.clipboard?.writeText(r?.code ?? "");
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <Screen back footer={r ? <Button title={tr("Chia sẻ mã cho bạn bè")} onPress={share} /> : undefined}>
      <H1>{tr("Giới thiệu bạn bè")}</H1>
      {error ? <Note tone="danger">{error}</Note> : null}
      {r ? (
        <>
          <View style={{ backgroundColor: color.brand, borderRadius: 16, padding: 20, gap: 8, alignItems: "center" }}>
            <Text style={{ color: "#D5D3F7", fontFamily: font.regular, fontSize: 14.5 }}>{tr("Mã của bạn")}</Text>
            <Text selectable accessibilityLabel={tr("Mã giới thiệu {0}", r.code.split("").join(" "))} style={{ color: color.onColor, fontFamily: font.bold, fontSize: 34, letterSpacing: 4 }}>{r.code}</Text>
            <Text onPress={copy} style={{ color: "#D5D3F7", fontFamily: font.semibold, fontSize: 15, paddingVertical: 6 }}>{copied ? tr("Đã chép mã") : tr("Chạm để chép mã")}</Text>
          </View>
          {[
            { icon: "send" as const, text: tr("Gửi mã cho bạn bè chưa từng đi GoAn.") },
            { icon: "tag" as const, text: tr("Bạn bè nhập mã khi đặt chuyến đầu tiên, được giảm {0}.", formatVnd(r.friend_discount)) },
            { icon: "gift" as const, text: tr("Bạn bè đi xong chuyến đó, bạn nhận voucher {0}, dùng trong {1} ngày.", formatVnd(r.reward), r.reward_valid_days) },
          ].map((step) => (
            <View key={step.text} style={{ flexDirection: "row", gap: 12, alignItems: "flex-start" }}>
              <View style={{ width: 36, height: 36, borderRadius: 18, backgroundColor: color.primarySoft, alignItems: "center", justifyContent: "center" }}>
                <Icon name={step.icon} size={18} color={color.primaryDeep} />
              </View>
              <Text style={[type.body, { flex: 1, paddingTop: 6 }]}>{step.text}</Text>
            </View>
          ))}
          <P muted>{tr("Đã có")} {r.friends_rewarded} {tr("người bạn đi chuyến đầu bằng mã của bạn.")}</P>
        </>
      ) : null}
    </Screen>
  );
}
