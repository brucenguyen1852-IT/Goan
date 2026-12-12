import { Feather } from "@expo/vector-icons";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { Modal, Pressable, Share, Text, TextInput, View } from "react-native";
import MapView, { Marker, Polyline } from "react-native-maps";
import { Button, H1, MAP_PROVIDER, MAP_STYLE, Note, P, Plate, color, font, formatVnd, s, type, useRealtime, type Conversation, type Trip } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

const CANCEL_REASONS = ["Tài xế đến quá lâu", "Tôi đổi kế hoạch", "Đặt nhầm điểm đón", "Lý do khác"];
const RATE_TAGS = ["Lái êm", "Đúng giờ", "Lịch sự", "Thạo đường", "Giữ xe cẩn thận"];

/**
 * Một màn hình theo suốt vòng đời chuyến (state machine ở backend): tìm tài xế → tài xế đang
 * đến → đã đến, quét QR → đang chạy → hoàn tất, đánh giá. Trạng thái luôn lấy từ server
 * (WebSocket đẩy, thêm thăm dò 4 giây khi socket đứt) — app không tự suy diễn bước kế tiếp.
 */
export default function TripScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const vehicle = useRider((st) => st.vehicle);
  const emergency = useRider((st) => st.emergency);
  const [trip, setTrip] = useState<Trip | null>(null);
  const [driverAt, setDriverAt] = useState<{ latitude: number; longitude: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [reason, setReason] = useState<string | null>(null);
  const [stars, setStars] = useState(5);
  const [tags, setTags] = useState<string[]>([]);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const mounted = useRef(true);

  const load = useCallback(async () => {
    try {
      const t = await api.get<Trip>(`/trips/${id}`);
      if (mounted.current) setTrip(t);
    } catch (e) {
      if (mounted.current) setError((e as Error).message);
    }
  }, [id]);

  useEffect(() => {
    mounted.current = true;
    load();
    const t = setInterval(load, 4000);
    return () => {
      mounted.current = false;
      clearInterval(t);
    };
  }, [load]);

  useRealtime((m) => {
    if (m.trip_id !== id) return;
    if (m.type === "driver_location" && typeof m.lat === "number" && typeof m.lng === "number") setDriverAt({ latitude: m.lat, longitude: m.lng });
    else load();
  });

  if (!trip) return <View style={{ flex: 1, backgroundColor: color.paper, padding: 20, paddingTop: 80 }}>{error ? <Note tone="danger">{error}</Note> : <P muted>Đang tải chuyến…</P>}</View>;

  const pickup = { latitude: trip.pickup_lat, longitude: trip.pickup_lng };
  const dropoff = trip.dropoff_lat != null && trip.dropoff_lng != null ? { latitude: trip.dropoff_lat, longitude: trip.dropoff_lng } : null;

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function openChat() {
    const convs = await api.get<Conversation[]>("/chat/conversations");
    const c = convs.find((x) => x.trip_id === trip!.id);
    if (c) router.push(`/chat/${c.id}`);
    else setError("Cuộc trò chuyện sẽ mở khi tài xế nhận chuyến.");
  }

  async function shareTrip() {
    await Share.share({ message: `Mình đang đi chuyến GoAn về ${trip!.dropoff_address ?? ""}. Mã chuyến ${trip!.id.slice(0, 8).toUpperCase()}.` });
  }

  const st = trip.status;
  const arrived = st === "driver_arriving" && !!trip.driver_arrived_at;
  const title =
    st === "matching" || st === "requested" ? "Đang tìm tài xế gần bạn"
    : st === "no_driver_found" ? "Chưa tìm được tài xế"
    : st === "matched" || (st === "driver_arriving" && !arrived) ? "Tài xế đang đến"
    : arrived ? "Tài xế đã đến điểm đón"
    : st === "in_progress" || st === "qr_verified" ? "Đang trên đường về"
    : st === "completed" ? "Bạn và xe đã về đến nơi"
    : st === "rated" ? "Cảm ơn bạn đã đi cùng GoAn"
    : st === "cancelled_by_driver" ? "Tài xế đã huỷ chuyến" : "Đã huỷ chuyến";

  return (
    <View style={{ flex: 1, backgroundColor: color.paper }}>
      <MapView provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ height: "42%" }} initialRegion={{ ...pickup, latitudeDelta: 0.04, longitudeDelta: 0.04 }}>
        <Marker coordinate={pickup} pinColor={color.ink} title="Điểm đón" />
        {dropoff ? <Marker coordinate={dropoff} pinColor={color.ink} title="Điểm đến" /> : null}
        {dropoff ? <Polyline coordinates={[pickup, dropoff]} strokeColor={color.ink} strokeWidth={4} /> : null}
        {driverAt ? <Marker coordinate={driverAt} title="Tài xế"><View style={{ width: 26, height: 26, borderRadius: 13, backgroundColor: color.ink, borderWidth: 3, borderColor: color.paper }} /></Marker> : null}
      </MapView>
      <Pressable accessibilityRole="button" accessibilityLabel="Về trang chủ" onPress={() => router.replace("/(tabs)")} style={{ position: "absolute", top: 56, left: 16, width: 44, height: 44, borderRadius: 22, backgroundColor: color.paper, alignItems: "center", justifyContent: "center", elevation: 3 }}>
        <Feather name="home" size={20} />
      </Pressable>
      <View style={{ flex: 1, marginTop: -16, borderTopLeftRadius: 16, borderTopRightRadius: 16, backgroundColor: color.paper, padding: 20, gap: 14 }}>
        <H1>{title}</H1>
        {(st === "matching" || st === "requested") ? <P muted>Đang mở rộng bán kính tìm dần 5, 8 rồi 12 km. Huỷ lúc này không mất phí.</P> : null}
        {st === "no_driver_found" ? <P muted>Chưa có tài xế nào nhận. Bạn không bị tính phí.</P> : null}
        {arrived ? <Note>Kiểm tra tài xế mặc đồng phục GoAn, rồi quét mã QR trên điện thoại tài xế. Chuyến chỉ bắt đầu khi mã khớp. Đừng giao chìa khoá nếu mã sai.</Note> : null}
        {(st === "matched" || st === "driver_arriving" || st === "in_progress") && vehicle ? (
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
            <View><Text style={type.caption}>Tài xế sẽ lái</Text><Text style={type.bodyStrong}>{vehicle.model}</Text></View>
            <Plate value={vehicle.plate} />
          </View>
        ) : null}
        {(st === "matched" || st === "driver_arriving" || st === "in_progress") ? (
          <View style={{ flexDirection: "row", gap: 8 }}>
            {[{ icon: "message-circle" as const, label: "Nhắn tin", on: openChat }, { icon: "share-2" as const, label: "Chia sẻ", on: shareTrip }, st === "in_progress" ? { icon: "alert-octagon" as const, label: "SOS", on: () => router.push({ pathname: "/sos", params: { trip: trip.id, contact: emergency?.phone ?? "" } }) } : null]
              .filter((x): x is { icon: "message-circle"; label: string; on: () => void } => !!x)
              .map((a) => (
                <Pressable key={a.label} accessibilityRole="button" onPress={a.on} style={{ flex: 1, minHeight: 64, borderRadius: 10, backgroundColor: color.field, alignItems: "center", justifyContent: "center", gap: 3 }}>
                  <Feather name={a.icon} size={20} color={a.label === "SOS" ? color.danger : color.ink} />
                  <Text style={{ fontFamily: font.semibold, fontSize: 14, color: a.label === "SOS" ? color.danger : color.ink }}>{a.label}</Text>
                </Pressable>
              ))}
          </View>
        ) : null}
        {st === "completed" && trip.final_fare ? (
          <>
            <Text style={type.money}>Đã thanh toán {formatVnd(trip.final_fare)}</Text>
            <View accessibilityRole="radiogroup" style={{ flexDirection: "row", gap: 4 }}>
              {[1, 2, 3, 4, 5].map((n) => (
                <Pressable key={n} accessibilityRole="radio" accessibilityLabel={`${n} sao`} accessibilityState={{ checked: stars === n }} onPress={() => setStars(n)} style={{ width: 48, height: 48, alignItems: "center", justifyContent: "center" }}>
                  <Feather name="star" size={32} color={n <= stars ? color.ink : "#BDBDBD"} />
                </Pressable>
              ))}
            </View>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
              {RATE_TAGS.map((t) => {
                const on = tags.includes(t);
                return (
                  <Pressable key={t} accessibilityRole="checkbox" accessibilityState={{ checked: on }} onPress={() => setTags(on ? tags.filter((x) => x !== t) : [...tags, t])} style={{ minHeight: 40, paddingHorizontal: 16, borderRadius: 20, justifyContent: "center", backgroundColor: on ? color.ink : color.field }}>
                    <Text style={{ fontFamily: font.semibold, fontSize: 15, color: on ? color.paper : color.ink }}>{t}</Text>
                  </Pressable>
                );
              })}
            </View>
            <TextInput accessibilityLabel="Góp ý thêm" placeholder="Góp ý thêm (không bắt buộc)" value={comment} onChangeText={setComment} style={s.input} />
          </>
        ) : null}
        {st === "rated" && trip.final_fare ? <Text style={type.money}>Đã thanh toán {formatVnd(trip.final_fare)}</Text> : null}
        {st.startsWith("cancelled") && Number(trip.cancellation_fee) > 0 ? <P muted>Phí huỷ {formatVnd(trip.cancellation_fee)} vì đã quá 5 phút kể từ khi tài xế nhận.</P> : null}
        {error ? <Note tone="danger">{error}</Note> : null}
        <View style={{ marginTop: "auto", gap: 8 }}>
          {arrived ? <Button title="Quét QR để bắt đầu" onPress={() => router.push(`/scan/${trip.id}`)} /> : null}
          {st === "no_driver_found" ? <Button title="Tìm lại" loading={busy} onPress={() => run(() => api.post(`/trips/${trip.id}/retry-matching`))} /> : null}
          {st === "completed" ? <Button title="Gửi đánh giá" loading={busy} onPress={() => run(() => api.post(`/trips/${trip.id}/rate`, { stars, comment: [tags.join(", "), comment.trim()].filter(Boolean).join(". ") || null }))} /> : null}
          {st === "completed" || st === "rated" ? <Button variant="secondary" title="Báo cáo sự cố" onPress={() => router.push({ pathname: "/ticket-new", params: { trip: trip.id } })} /> : null}
          {st.startsWith("cancelled") || st === "rated" ? <Button variant="secondary" title="Về trang chủ" onPress={() => router.replace("/(tabs)")} /> : null}
          {["requested", "matching", "matched", "driver_arriving", "no_driver_found"].includes(st) ? <Button variant="danger" title="Huỷ chuyến" onPress={() => setCancelOpen(true)} /> : null}
        </View>
      </View>
      <Modal visible={cancelOpen} transparent animationType="slide" onRequestClose={() => setCancelOpen(false)}>
        <Pressable style={{ flex: 1, backgroundColor: "rgba(0,0,0,.45)" }} onPress={() => setCancelOpen(false)} accessibilityLabel="Đóng" />
        <View style={{ backgroundColor: color.paper, borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 20, gap: 12 }}>
          <H1>Huỷ chuyến?</H1>
          <P muted>Huỷ trong 5 phút đầu sau khi tài xế nhận thì miễn phí, sau đó phí huỷ 20.000đ.</P>
          {CANCEL_REASONS.map((r) => (
            <Pressable key={r} accessibilityRole="radio" accessibilityState={{ checked: reason === r }} onPress={() => setReason(r)} style={s.row}>
              <Text style={[type.bodyStrong, { flex: 1 }]}>{r}</Text>
              {reason === r ? <Feather name="check" size={22} /> : null}
            </Pressable>
          ))}
          <Button title="Huỷ chuyến" disabled={!reason} loading={busy} onPress={() => run(async () => { await api.post(`/trips/${trip.id}/cancel`, { reason }, { idempotent: true }); setCancelOpen(false); })} />
          <Button variant="secondary" title="Giữ chuyến" onPress={() => setCancelOpen(false)} />
        </View>
      </Modal>
    </View>
  );
}
