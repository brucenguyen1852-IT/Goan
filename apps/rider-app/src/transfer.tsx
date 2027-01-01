import { ActivityIndicator, Image, Text, View } from "react-native";
import { Card, KV, P, color, formatVnd, tr, type, type RiderOrder } from "@goan/mobile";

export function BankTransfer({ o }: { o: Pick<RiderOrder, "amount" | "qr_image_url" | "account_no" | "account_name" | "transfer_note"> }) {
  return (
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
  );
}
