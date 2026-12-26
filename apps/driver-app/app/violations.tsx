import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { Modal, Pressable, Text, View } from "react-native";
import { Button, Empty, Field, H1, Note, P, Screen, color, font, formatDate, formatVnd, type, type Violation, type Violations, tr, Icon } from "@goan/mobile";
import { api } from "@/api";

/** Vi phạm và xử lý: xem lý do, mức xử lý, tiền phạt; khiếu nại từng quyết định (mở ticket CSKH). */
export default function ViolationsScreen() {
  const [data, setData] = useState<Violations | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [target, setTarget] = useState<Violation | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(() => {
    api.get<Violations>("/violations/me").then(setData).catch((e: Error) => setError(e.message));
  }, []);
  useFocusEffect(load);

  async function appeal() {
    if (!target) return;
    setBusy(true);
    try {
      const v = await api.post<Violation>(`/violations/${target.id}/appeal`, { reason: reason.trim() }, { idempotent: true });
      setTarget(null);
      setReason("");
      setNotice(tr("Đã gửi khiếu nại, mã {0}. Đội rủi ro phản hồi trong ngày làm việc.", v.appeal_ticket_code));
      load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const strikes = data?.strikes ?? 0;
  const max = data?.lock_threshold ?? 3;
  return (
    <Screen back>
      <H1>{tr("Vi phạm")}</H1>
      <View style={{ backgroundColor: strikes >= max - 1 && strikes > 0 ? color.roseSoft : color.paper, borderRadius: 22, padding: 16, gap: 8 }}>
        <Text style={type.caption}>{tr("Vi phạm đã xác nhận")}</Text>
        <Text style={{ fontFamily: font.bold, fontSize: 28, color: strikes ? color.danger : color.ink }}>{strikes}/{max}</Text>
        <View style={{ flexDirection: "row", gap: 6 }}>
          {Array.from({ length: max }, (_, i) => (
            <View key={i} style={{ flex: 1, height: 6, borderRadius: 3, backgroundColor: i < strikes ? color.danger : color.line }} />
          ))}
        </View>
        <Text style={type.caption}>{tr("Đủ")} {max} {tr("lần sẽ khoá tài khoản. Mỗi quyết định phạt tiền do hai người khác nhau đề xuất và duyệt.")}</Text>
      </View>
      {notice ? <Note>{notice}</Note> : null}
      {error ? <Note tone="danger">{error}</Note> : null}
      {data && !data.items.length ? <Empty illo="shield" title={tr("Bạn chưa có vi phạm nào. Giữ vững nhé.")} /> : null}
      {data?.items.map((v) => (
        <View key={v.id} style={{ borderRadius: 22, backgroundColor: color.paper, padding: 16, gap: 8 }}>
          <View style={{ flexDirection: "row", gap: 10, alignItems: "flex-start" }}>
            <Icon name="alert-triangle" size={20} color={v.severity === "account_locked" ? color.danger : color.warning} style={{ marginTop: 2 }} />
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={type.bodyStrong}>{v.title}</Text>
              <Text style={type.caption}>{formatDate(v.created_at)}. {v.severity_label}{Number(v.penalty_amount) > 0 ? tr(", phạt {0} trừ vào ký quỹ", formatVnd(v.penalty_amount)) : ""}</Text>
            </View>
          </View>
          {v.appeal_status ? (
            <Text style={[type.caption, { color: color.primaryDeep }]}>{tr("Đã khiếu nại (")}{v.appeal_ticket_code}{tr("), đang chờ xử lý")}</Text>
          ) : (
            <Pressable accessibilityRole="button" onPress={() => { setTarget(v); setError(null); }} style={{ alignSelf: "flex-start", minHeight: 40, justifyContent: "center" }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 15, color: color.ink, textDecorationLine: "underline" }}>{tr("Khiếu nại quyết định này")}</Text>
            </Pressable>
          )}
        </View>
      ))}
      <Modal visible={!!target} transparent animationType="slide" onRequestClose={() => setTarget(null)}>
        <View style={{ flex: 1, backgroundColor: color.scrim, justifyContent: "flex-end" }}>
          <View style={{ backgroundColor: color.paper, borderTopLeftRadius: 26, borderTopRightRadius: 26, padding: 20, gap: 12 }}>
            <Text style={type.title}>{tr("Khiếu nại:")} {target?.title}</Text>
            <P muted>{tr("Trình bày điều đã xảy ra. Có ảnh hoặc bằng chứng thì gửi tiếp trong cuộc trò chuyện CSKH sau khi tạo khiếu nại.")}</P>
            <Field label={tr("Lý do (ít nhất 10 ký tự)")} value={reason} onChangeText={setReason} multiline style={{ minHeight: 100, textAlignVertical: "top" }} />
            <Button title={tr("Gửi khiếu nại")} loading={busy} disabled={reason.trim().length < 10} onPress={appeal} />
            <Button variant="secondary" title={tr("Để sau")} onPress={() => setTarget(null)} />
          </View>
        </View>
      </Modal>
    </Screen>
  );
}
