import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Image, Linking, Pressable, Share, Text, View } from "react-native";
import { Appear, Button, Note, Screen, color, font, formatVnd, tap, type, type Wallet, tr, Icon } from "@goan/mobile";
import { api } from "@/api";

interface DebtPayment { configured: boolean; debt: string; amount: string; transfer_note: string; bank_bin: string | null; account_no: string | null; account_name: string | null; qr_image_url: string | null }

/** Nộp công nợ bằng chuyển khoản VietQR. Tiền về, máy chủ tự ghi nhận; màn này hỏi lại mỗi 5 giây. */
export default function Debt() {
  const [info, setInfo] = useState<DebtPayment | null>(null);
  const [paid, setPaid] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const start = useRef<number | null>(null);

  const load = useCallback(() => api.get<DebtPayment>("/drivers/me/debt-payment").then((d) => { setInfo(d); if (start.current === null) start.current = Number(d.debt); }).catch((e: Error) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (paid || !info || Number(info.debt) <= 0) return;
    const t = setInterval(async () => {
      const w = await api.get<Wallet>("/drivers/me/wallet").catch(() => null);
      if (!w) return;
      const bal = Number(w.available_balance) + Number(w.pending_balance);
      if (start.current !== null && -bal < start.current) { setPaid(true); tap("success"); load(); }
    }, 5000);
    return () => clearInterval(t);
  }, [info, paid, load]);

  if (!info) return <Screen back canvas><Text style={type.caption}>{error ?? tr("Đang tải…")}</Text></Screen>;
  const nothing = Number(info.debt) <= 0;

  return (
    <Screen back canvas>
      <Text accessibilityRole="header" style={type.display}>{tr("Nộp công nợ")}</Text>
      <View style={{ gap: 2 }}>
        <Text style={type.caption}>{tr("Bạn đang nợ GoAn (phần nền tảng từ các cuốc thu tiền mặt)")}</Text>
        <Text style={[type.big, { color: nothing ? color.positive : color.text }]}>{formatVnd(info.debt)}</Text>
      </View>
      {paid ? (
        <Appear>
          <View style={{ backgroundColor: color.positiveSoft, borderRadius: 14, padding: 16, flexDirection: "row", gap: 12, alignItems: "center" }}>
            <Icon name="check-circle" size={22} color={color.positive} />
            <Text style={[type.bodyStrong, { flex: 1, color: color.positive }]}>{tr("GoAn đã nhận tiền. Công nợ đã cập nhật.")}</Text>
          </View>
        </Appear>
      ) : null}
      {nothing ? <Note>{tr("Bạn không có công nợ cần nộp.")}</Note> : !info.configured ? (
        <Note tone="warning">{tr("GoAn chưa bật nộp qua ngân hàng. Nộp tại văn phòng hoặc liên hệ CSKH để được hướng dẫn chuyển khoản.")}</Note>
      ) : (
        <>
          <View style={{ backgroundColor: color.paper, borderRadius: 18, padding: 16, alignItems: "center", gap: 12 }}>
            <View style={{ alignSelf: "stretch", flexDirection: "row", justifyContent: "space-between" }}>
              <Text style={{ fontFamily: font.bold, fontSize: 15, color: color.ink }}>VietQR</Text>
              <Text style={type.caption}>{tr("Quét bằng app ngân hàng bất kỳ")}</Text>
            </View>
            {info.qr_image_url ? <Image source={{ uri: info.qr_image_url }} style={{ width: 240, height: 240 }} resizeMode="contain" accessibilityLabel={tr("Mã VietQR nộp công nợ")} /> : <ActivityIndicator />}
            <View style={{ alignSelf: "stretch", gap: 6 }}>
              {[[tr("Người nhận"), info.account_name ?? ""], [tr("Số tài khoản"), info.account_no ?? ""], [tr("Số tiền"), formatVnd(info.amount)], [tr("Nội dung"), info.transfer_note]].map(([k, v]) => (
                <View key={k} style={{ flexDirection: "row", justifyContent: "space-between", gap: 12 }}><Text style={type.caption}>{k}</Text><Text selectable style={[type.bodyStrong, { flexShrink: 1, textAlign: "right" }]}>{v}</Text></View>
              ))}
            </View>
          </View>
          <View style={{ backgroundColor: color.paper, borderRadius: 14, padding: 14, flexDirection: "row", gap: 10, alignItems: "center" }}>
            <ActivityIndicator color={color.primary} />
            <Text style={[type.body, { flex: 1 }]}>{tr("Đang chờ tiền về. Giữ đúng nội dung")} <Text style={{ fontFamily: font.bold, color: color.text }}>{info.transfer_note}</Text> {tr("để GoAn tự ghi nhận, không cần gửi ảnh chụp.")}</Text>
          </View>
          <View style={{ flexDirection: "row", gap: 8 }}>
            <View style={{ flex: 1 }}><Button variant="secondary" title={tr("Chia sẻ mã")} onPress={() => Share.share({ message: tr("Chuyển {0} tới {1} – {2}, nội dung: {3}\n{4}", formatVnd(info.amount), info.account_name, info.account_no, info.transfer_note, info.qr_image_url ?? "") })} /></View>
            <View style={{ flex: 1 }}><Button variant="go" title={tr("Mở ảnh mã QR")} onPress={() => Linking.openURL(info.qr_image_url ?? "").catch(() => undefined)} /></View>
          </View>
        </>
      )}
      {error ? <Note tone="danger">{error}</Note> : null}
    </Screen>
  );
}
