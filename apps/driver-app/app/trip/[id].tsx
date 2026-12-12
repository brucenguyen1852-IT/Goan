import { Feather } from "@expo/vector-icons";
import * as Location from "expo-location";
import { useKeepAwake } from "expo-keep-awake";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Linking, Modal, Pressable, Text, View } from "react-native";
import MapView, { Marker, Polyline } from "react-native-maps";
import QRCode from "react-native-qrcode-svg";
import { Button, H1, KV, MAP_PROVIDER, MAP_STYLE, Note, P, color, font, formatKm, formatVnd, haversineKm, s, type, useRealtime, type CompleteTripResponse, type Conversation, type Trip } from "@goan/mobile";
import { api } from "@/api";
import { startTripGps, stopTripGps } from "@/background";
import { useShift } from "@/shift";

const DRIVER_CANCEL = ["Khách không có mặt sau 10 phút", "Khách say, không an toàn để chở", "Xe của khách có vấn đề kỹ thuật", "Lý do khác"];

export default function DriverTrip() {
  useKeepAwake();
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const qrToken = useShift((st) => st.qrToken);
  const [trip, setTrip] = useState<Trip | null>(null);
  const [here, setHere] = useState<{ lat: number; lng: number } | null>(null);
  const [summary, setSummary] = useState<CompleteTripResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [reason, setReason] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setTrip(await api.get<Trip>(`/trips/${id}`));
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load]);
  useRealtime((m) => { if (m.trip_id === id) load(); });

  useEffect(() => {
    let sub: Location.LocationSubscription | null = null;
    Location.watchPositionAsync({ accuracy: Location.Accuracy.High, timeInterval: 3000, distanceInterval: 5 }, (p) => setHere({ lat: p.coords.latitude, lng: p.coords.longitude })).then((x) => (sub = x));
    return () => sub?.remove();
  }, []);

  // GPS nền chạy đúng trong khoảng in_progress; dừng ngay khi chuyến kết thúc hoặc bị huỷ.
  useEffect(() => {
    if (trip?.status === "in_progress") startTripGps(trip.id).catch((e: Error) => setError(e.message));
    if (trip && ["completed", "rated", "cancelled_by_rider", "cancelled_by_driver"].includes(trip.status)) stopTripGps().catch(() => undefined);
  }, [trip?.status, trip]);

  if (!trip) return <View style={{ flex: 1, padding: 20, paddingTop: 80 }}>{error ? <Note tone="danger">{error}</Note> : <P muted>Đang tải chuyến…</P>}</View>;

  const pickup = { lat: trip.pickup_lat, lng: trip.pickup_lng };
  const dropoff = trip.dropoff_lat != null && trip.dropoff_lng != null ? { lat: trip.dropoff_lat, lng: trip.dropoff_lng } : null;
  const st = trip.status;
  const going = (st === "matched" || st === "driver_arriving") && !trip.driver_arrived_at;
  const waiting = st === "driver_arriving" && !!trip.driver_arrived_at;
  const target = going || waiting ? pickup : dropoff;
  const distM = here && target ? haversineKm(here, target) * 1000 : null;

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
  }

  function navigate() {
    if (!target) return;
    Linking.openURL(`https://www.google.com/maps/dir/?api=1&destination=${target.lat},${target.lng}&travelmode=driving`);
  }

  if (summary) {
    const f = summary.fare;
    return (
      <View style={{ flex: 1, backgroundColor: color.paper, padding: 20, paddingTop: 72, gap: 16 }}>
        <P muted>Bạn thực nhận</P>
        <Text style={{ fontFamily: font.bold, fontSize: 44, letterSpacing: -1.2 }}>{formatVnd(summary.driver_actual_payout)}</Text>
        <P muted>Vào số dư chờ, chuyển sang khả dụng sau 24 giờ.</P>
        <View>
          <KV k="Khách trả" v={formatVnd(f.final_fare)} />
          <KV k="Phần của bạn" v={formatVnd(f.driver_payout)} />
          {Number(f.pickup_surcharge) > 0 ? <KV k="Trong đó phụ thu đón xa (100%)" v={formatVnd(f.pickup_surcharge)} /> : null}
          <KV k="Trích ký quỹ (15%)" v={`−${formatVnd(summary.escrow_deducted)}`} />
          <KV k="Thực nhận" v={formatVnd(summary.driver_actual_payout)} total />
        </View>
        <P muted>Nền tảng giữ {formatVnd(f.platform_commission)}, đã gồm bảo hiểm chuyến {formatVnd(f.insurance_fee)} và phí cổng thanh toán {formatVnd(f.payment_gateway_fee)}.</P>
        {summary.route_deviation_detected ? <Note tone="warning">Quãng đường thực tế dài hơn 1,5 lần tuyến tối ưu. Chuyến được chuyển đối soát; bạn có thể giải trình trong mục Hỗ trợ.</Note> : null}
        <View style={{ marginTop: "auto" }}><Button title="Tiếp tục nhận chuyến" onPress={() => router.replace("/(tabs)")} /></View>
      </View>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: color.paper }}>
      <MapView provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ height: waiting ? "28%" : "44%" }} initialRegion={{ latitude: pickup.lat, longitude: pickup.lng, latitudeDelta: 0.05, longitudeDelta: 0.05 }} showsUserLocation>
        <Marker coordinate={{ latitude: pickup.lat, longitude: pickup.lng }} pinColor={color.ink} title="Điểm đón" />
        {dropoff ? <Marker coordinate={{ latitude: dropoff.lat, longitude: dropoff.lng }} pinColor={color.ink} title="Điểm đến" /> : null}
        {dropoff ? <Polyline coordinates={[{ latitude: pickup.lat, longitude: pickup.lng }, { latitude: dropoff.lat, longitude: dropoff.lng }]} strokeColor={color.ink} strokeWidth={4} /> : null}
      </MapView>
      <View style={{ flex: 1, marginTop: -16, borderTopLeftRadius: 16, borderTopRightRadius: 16, backgroundColor: color.paper, padding: 20, gap: 14 }}>
        <H1>{going ? "Đến điểm đón" : waiting ? "Chờ khách quét QR" : st === "in_progress" ? "Đang chở khách về" : st.startsWith("cancelled") ? (st === "cancelled_by_rider" ? "Khách đã huỷ chuyến" : "Bạn đã huỷ chuyến") : "Chuyến đã kết thúc"}</H1>
        {waiting && qrToken ? (
          <View style={{ alignItems: "center", gap: 8 }}>
            <QRCode value={qrToken} size={180} />
            <Text style={{ fontFamily: font.bold, fontSize: 18, letterSpacing: 1.5 }}>{qrToken}</Text>
            <P muted>Chuyến chỉ bắt đầu khi khách quét đúng mã này. Không có QR thì không tính cước và không có bảo hiểm.</P>
          </View>
        ) : null}
        <View style={{ gap: 2 }}>
          <Text style={type.caption}>{going || waiting ? "Đón tại" : "Đưa tới"}</Text>
          <Text style={type.bodyStrong}>{(going || waiting ? trip.pickup_address : trip.dropoff_address) ?? "—"}</Text>
          {distM != null && !waiting ? <Text style={type.caption}>Còn {formatKm(distM / 1000)}</Text> : null}
        </View>
        {going || st === "in_progress" ? (
          <View style={{ flexDirection: "row", gap: 8 }}>
            <Pressable accessibilityRole="button" onPress={navigate} style={[s.row, { flex: 1, justifyContent: "center", borderRadius: 10, backgroundColor: color.field, borderBottomWidth: 0, minHeight: 56 }]}><Feather name="navigation" size={18} /><Text style={type.bodyStrong}>Chỉ đường</Text></Pressable>
            <Pressable accessibilityRole="button" onPress={openChat} style={[s.row, { flex: 1, justifyContent: "center", borderRadius: 10, backgroundColor: color.field, borderBottomWidth: 0, minHeight: 56 }]}><Feather name="message-circle" size={18} /><Text style={type.bodyStrong}>Nhắn khách</Text></Pressable>
          </View>
        ) : null}
        {st === "in_progress" ? <P muted>Đang ghi GPS mỗi 3 giây, kể cả khi khoá màn hình. Chỉ kết thúc được khi cách điểm đến dưới 300 m.</P> : null}
        {st === "cancelled_by_rider" && Number(trip.cancellation_fee) > 0 ? <P muted>Khách chịu phí huỷ {formatVnd(trip.cancellation_fee)}.</P> : null}
        {error ? <Note tone="danger">{error}</Note> : null}
        <View style={{ marginTop: "auto", gap: 8 }}>
          {going ? <Button title="Đã đến điểm đón" loading={busy} onPress={() => run(() => api.post(`/trips/${trip.id}/arrived`, here ?? {}))} /> : null}
          {st === "in_progress" ? <Button title="Kết thúc chuyến" loading={busy} onPress={() => run(async () => {
            const r = await api.post<CompleteTripResponse>(`/trips/${trip.id}/complete`, { ...(here ?? {}) }, { idempotent: true });
            await stopTripGps();
            setSummary(r);
          })} /> : null}
          {going || waiting ? <Button variant="danger" title={waiting ? "Khách không có mặt, huỷ chuyến" : "Huỷ chuyến"} onPress={() => setCancelOpen(true)} /> : null}
          {st.startsWith("cancelled") || st === "completed" || st === "rated" ? <Button variant="secondary" title="Về ca làm" onPress={() => router.replace("/(tabs)")} /> : null}
        </View>
      </View>
      <Modal visible={cancelOpen} transparent animationType="slide" onRequestClose={() => setCancelOpen(false)}>
        <Pressable style={{ flex: 1, backgroundColor: "rgba(0,0,0,.45)" }} onPress={() => setCancelOpen(false)} accessibilityLabel="Đóng" />
        <View style={{ backgroundColor: color.paper, borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 20, gap: 12 }}>
          <H1>Huỷ chuyến?</H1>
          <P muted>Huỷ không có lý do chính đáng sẽ bị trừ điểm hoàn thành.</P>
          {DRIVER_CANCEL.map((r) => (
            <Pressable key={r} accessibilityRole="radio" accessibilityState={{ checked: reason === r }} onPress={() => setReason(r)} style={s.row}>
              <Text style={[type.bodyStrong, { flex: 1 }]}>{r}</Text>
              {reason === r ? <Feather name="check" size={22} /> : null}
            </Pressable>
          ))}
          <Button title="Huỷ chuyến" disabled={!reason} loading={busy} onPress={() => run(async () => { await api.post(`/trips/${trip.id}/cancel`, { reason }, { idempotent: true }); setCancelOpen(false); })} />
          <Button variant="secondary" title="Quay lại" onPress={() => setCancelOpen(false)} />
        </View>
      </Modal>
    </View>
  );
}
