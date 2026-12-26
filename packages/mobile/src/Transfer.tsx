/**
 * Mã VietQR trả cước cho tài xế, có sẵn số tiền. Khách và tài xế xem cùng một mã: khách quét trên máy
 * tài xế, hoặc lưu ảnh từ máy mình rồi mở app ngân hàng. Tiền đi thẳng tới tài xế, GoAn không giữ.
 */
import { useCallback, useEffect, useState } from "react";
import { Image, Text, View } from "react-native";
import type { Api } from "./api";
import { formatVnd } from "./format";
import { tr } from "./i18n";
import { color, font, type } from "./theme";
import { SheetCard } from "./TripKit";
import type { TripTransfer } from "./types";
import { Button } from "./ui";

export function TransferCard({ api, tripId, role, onAddAccount }: { api: Api; tripId: string; role: "rider" | "driver"; onAddAccount?: () => void }) {
  const [t, setT] = useState<TripTransfer | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(() => {
    setFailed(false);
    api.get<TripTransfer>(`/trips/${tripId}/transfer`).then(setT).catch(() => setFailed(true));
  }, [api, tripId]);
  useEffect(load, [load]);

  if (failed) return (
    <SheetCard style={{ gap: 10 }}>
      <Text style={type.body}>{tr("Chưa tải được mã chuyển khoản.")}</Text>
      <Button variant="secondary" title={tr("Thử lại")} onPress={load} />
    </SheetCard>
  );
  if (!t) return null;
  if (!t.available) return role === "driver" && onAddAccount ? (
    <SheetCard style={{ gap: 10 }}>
      <Text style={type.bodyStrong}>{tr("Khách muốn chuyển khoản?")}</Text>
      <Text style={type.body}>{tr("Thêm tài khoản ngân hàng một lần, các chuyến sau app hiện sẵn mã đúng số tiền.")}</Text>
      <Button variant="secondary" title={tr("Thêm tài khoản nhận tiền")} onPress={onAddAccount} />
    </SheetCard>
  ) : null;
  const rows: [string, string][] = [[tr("Ngân hàng"), t.bank_name ?? ""], [tr("Số tài khoản"), t.account_no ?? ""], [tr("Chủ tài khoản"), t.account_name ?? ""], [tr("Số tiền"), formatVnd(t.amount)], [tr("Nội dung"), t.note ?? ""]];
  return (
    <SheetCard style={{ gap: 12 }}>
      <View style={{ gap: 2 }}>
        <Text style={type.title}>{role === "driver" ? tr("Đưa khách quét để chuyển khoản") : tr("Chuyển khoản cho tài xế")}</Text>
        <Text style={type.caption}>{role === "driver" ? tr("Nhìn app ngân hàng báo tiền về rồi hãy chào khách.") : tr("Quét bằng app ngân hàng bất kỳ, số tiền đã điền sẵn.")}</Text>
      </View>
      {t.qr_image ? <View style={{ alignSelf: "center", padding: 8, borderRadius: 16, backgroundColor: "#FFFFFF" }}><Image source={{ uri: t.qr_image }} style={{ width: 216, height: 216 }} accessibilityLabel={tr("Mã VietQR trả cước")} /></View> : null}
      <View style={{ gap: 7 }}>
        {rows.map(([k, v]) => (
          <View key={k} style={{ flexDirection: "row", justifyContent: "space-between", gap: 12 }}>
            <Text style={type.caption}>{k}</Text>
            <Text selectable style={{ flexShrink: 1, textAlign: "right", fontFamily: font.semibold, fontSize: 15, color: color.text }}>{v}</Text>
          </View>
        ))}
      </View>
    </SheetCard>
  );
}
