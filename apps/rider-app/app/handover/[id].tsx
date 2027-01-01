import { useLocalSearchParams } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Image, Pressable, ScrollView, Text, View } from "react-native";
import { Button, FUEL_LABEL, Field, KV, Note, P, Screen, color, type, type Handover, tr, locale, parseTs } from "@goan/mobile";
import { api } from "@/api";

export default function HandoverReview() {
  const { id, phase = "pickup" } = useLocalSearchParams<{ id: string; phase?: string }>();
  const back = phase === "dropoff";
  const [h, setH] = useState<Handover | null>(null);
  const [zoom, setZoom] = useState<string | null>(null);
  const [disputing, setDisputing] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const all = await api.get<Handover[]>(`/trips/${id}/handover`);
      setH(all.find((x) => x.phase === phase) ?? null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id, phase]);
  useEffect(() => { load(); }, [load]);

  async function respond(agree: boolean) {
    setBusy(true);
    setError(null);
    try {
      setH(await api.post<Handover>(`/trips/${id}/handover/${phase}/respond`, { agree, note: agree ? null : note }));
      setDisputing(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const pending = h?.rider_status === "pending";
  const footer = h && pending ? (
    disputing
      ? <><Button title={tr("Gửi khiếu nại")} disabled={note.trim().length < 5} loading={busy} onPress={() => respond(false)} /><Button variant="secondary" title={tr("Quay lại")} onPress={() => setDisputing(false)} /></>
      : <><Button title={tr("Đúng tình trạng xe")} loading={busy} onPress={() => respond(true)} /><Button variant="secondary" title={tr("Có điểm chưa đúng")} onPress={() => setDisputing(true)} /></>
  ) : undefined;

  return (
    <Screen back title={back ? tr("Ảnh xe lúc trả") : tr("Biên bản nhận xe")} footer={footer}>
      {!h ? <P muted>{error ?? tr("Đang tải…")}</P> : (
        <>
          {back ? null : <P muted>{tr("Ảnh tài xế chụp lúc nhận xe của bạn. Nếu có vết trầy cũ chưa được ghi, báo ngay trước khi đi.")}</P>}
          <ScrollView horizontal contentContainerStyle={{ gap: 8 }} showsHorizontalScrollIndicator={false}>
            {h.photo_urls.map((u) => (
              <Pressable key={u} accessibilityRole="imagebutton" accessibilityLabel={tr("Phóng to ảnh")} onPress={() => setZoom(u)}>
                <Image source={{ uri: u }} style={{ width: 200, height: 150, borderRadius: 10, backgroundColor: color.field }} />
              </Pressable>
            ))}
          </ScrollView>
          {zoom ? <Pressable onPress={() => setZoom(null)} accessibilityLabel={tr("Thu nhỏ ảnh")}><Image source={{ uri: zoom }} style={{ width: "100%", aspectRatio: 3 / 4, borderRadius: 10 }} resizeMode="contain" /></Pressable> : null}
          <View>
            {back ? null : <><KV k={tr("Số km")} v={h.odometer_km != null ? h.odometer_km.toLocaleString(locale()) : "—"} />
            <KV k={tr("Mức xăng")} v={h.fuel_level ? FUEL_LABEL[h.fuel_level] ?? h.fuel_level : "—"} />
            <KV k={tr("Đồ trong xe")} v={h.belongings ?? "—"} /></>}
            <KV k={tr("Ghi chú của tài xế")} v={h.note ?? "—"} />
            <KV k={tr("Lập lúc")} v={parseTs(h.submitted_at).toLocaleString(locale())} />
          </View>
          {h.rider_status === "confirmed" ? <Note>{tr("Bạn đã xác nhận biên bản này.")}</Note> : null}
          {h.rider_status === "disputed" ? <Note tone="warning">{tr("Bạn đã khiếu nại:")} {h.rider_note}{tr(". CSKH GoAn sẽ liên hệ trong mục Hỗ trợ.")}</Note> : null}
          {disputing ? <Field label={tr("Điểm chưa đúng")} value={note} onChangeText={setNote} multiline placeholder={tr("Ví dụ: vết trầy mới ở cửa sau bên phải")} /> : null}
          {error ? <Note tone="danger">{error}</Note> : null}
        </>
      )}
      <Text style={type.caption}> </Text>
    </Screen>
  );
}
