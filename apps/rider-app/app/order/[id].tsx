import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, Image, Text, View } from "react-native";
import { Button, Card, Empty, H1, KV, Note, P, Screen, color, formatVnd, tr, type, type RiderOrder } from "@goan/mobile";
import { api } from "@/api";

/** Chuyển khoản cho đơn thẻ quà hoặc gói hội viên; hỏi máy chủ 5 giây một lần tới khi tiền về. */
export default function OrderScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [o, setO] = useState<RiderOrder | null>(null);
  const [error, setError] = useState<string | null>(null);
  const paid = o?.status === "paid";
  useEffect(() => {
    if (paid) return;
    const load = () => api.get<RiderOrder>(`/membership/orders/${id}`).then((r) => { setO(r); setError(null); }).catch((e: Error) => setError(e.message));
    void load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [id, paid]);

  const gift = o?.kind === "gift_card";
  if (paid) {
    return (
      <Screen back footer={<Button title={gift ? tr("Dùng hoặc gửi tặng") : tr("Xem gói của bạn")} onPress={() => router.replace(gift ? "/promotions" : "/membership")} />}>
        <Empty illo={gift ? "gift" : "medal"} title={gift ? tr("Đã nhận tiền. Thẻ {0} đã sẵn sàng.", formatVnd(o.amount)) : tr("Đã nhận tiền. Bạn là hội viên GoAn từ bây giờ.")} />
      </Screen>
    );
  }
  return (
    <Screen back>
      <H1>{tr("Chuyển khoản để hoàn tất")}</H1>
      {error ? <Note tone="danger">{error}</Note> : null}
      {o ? (
        <>
          <Card style={{ alignItems: "center", backgroundColor: "#FFFFFF" }}>
            <Image accessibilityLabel={tr("Mã VietQR")} source={{ uri: o.qr_image_url }} style={{ width: "100%", maxWidth: 300, aspectRatio: 0.83 }} resizeMode="contain" />
          </Card>
          <Card>
            <KV k={tr("Số tiền")} v={formatVnd(o.amount)} />
            <KV k={tr("Số tài khoản")} v={o.account_no} />
            <KV k={tr("Chủ tài khoản")} v={o.account_name} />
            <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingTop: 8 }}>
              <Text style={[type.body, { color: color.muted }]}>{tr("Nội dung")}</Text><Text selectable style={type.title}>{o.transfer_note}</Text>
            </View>
          </Card>
          <View style={{ flexDirection: "row", gap: 10, alignItems: "center", justifyContent: "center" }}><ActivityIndicator color={color.primaryDeep} /><Text style={type.body}>{tr("Đang chờ tiền về")}</Text></View>
          <P muted>{tr("Giữ đúng số tiền và nội dung để hệ thống tự nhận ra. Bạn rời trang này cũng được, GoAn sẽ báo khi xong.")}</P>
        </>
      ) : null}
    </Screen>
  );
}
