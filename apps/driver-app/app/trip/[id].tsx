import * as Location from "expo-location";
import { useKeepAwake } from "expo-keep-awake";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useEffect, useState, useRef } from "react";
import { Linking, Modal, Pressable, Text, TextInput, View } from "react-native";
import MapView, { Marker, Polyline } from "react-native-maps";
import QRCode from "react-native-qrcode-svg";
import { Button, DEMO, SIM, DRIVER_DEMO_START, fetchRoute, parsePolyline, resample, toCoords, type LL, H1, KV, MAP_PROVIDER, MAP_STYLE, sendRealtime, Note, P, color, font, formatKm, formatVnd, haversineKm, s, type, useRealtime, type CompleteTripResponse, type Conversation, type Trip, paidAmount, type Handover, WAIT_FREE_MINUTES, WAIT_FEE_PER_MINUTE, tr, lz, Icon, parseTs, billableWait } from "@goan/mobile";
import { api } from "@/api";
import { startTripGps, stopTripGps } from "@/background";
import { useShift } from "@/shift";

const DRIVER_CANCEL = lz(() => ([tr("Khách không có mặt sau 10 phút"), tr("Khách say, không an toàn để chở"), tr("Xe của khách có vấn đề kỹ thuật"), tr("Lý do khác")]));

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
  const [handovers, setHandovers] = useState<Handover[]>([]);
  const [pinOpen, setPinOpen] = useState(false);
  const [pin, setPin] = useState("");
  const [now, setNow] = useState(Date.now());

  const load = useCallback(async () => {
    try {
      const t = await api.get<Trip>(`/trips/${id}`);
      setTrip(t);
      if (t.status === "driver_arriving" || t.status === "in_progress") {
        setHandovers(await api.get<Handover[]>(`/trips/${id}/handover`).catch(() => []));
      }
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 15000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load]);
  useRealtime((m) => { if (m.trip_id === id) load(); });

  const [sim, setSim] = useState<string | null>(null);
  const simming = useRef(false);
  const [approach, setApproach] = useState<LL[] | null>(null);
  const approachKey = trip && here && (trip.status === "matched" || trip.status === "driver_arriving") && !trip.driver_arrived_at ? `${trip.id}` : null;
  // Chặng tài xế → điểm đón: hỏi đường bộ một lần khi bắt đầu chặng (không hỏi lại mỗi lần xe nhích).
  useEffect(() => {
    if (!approachKey || !here || !trip || approach) return;
    fetchRoute(here, { lat: trip.pickup_lat, lng: trip.pickup_lng }).then(setApproach);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [approachKey, !!here]);
  useEffect(() => {
    if (DEMO) {
      // Mở lại màn chuyến: lấy vị trí tài xế đã gửi lên máy chủ, không nhảy về điểm xuất phát.
      api.get<{ lat: number | null; lng: number | null }>(`/trips/${id}/driver-location`)
        .then((p) => setHere((h) => h ?? (p.lat != null && p.lng != null ? { lat: p.lat, lng: p.lng } : { lat: DRIVER_DEMO_START.lat, lng: DRIVER_DEMO_START.lng })))
        .catch(() => setHere((h) => h ?? { lat: DRIVER_DEMO_START.lat, lng: DRIVER_DEMO_START.lng }));
      return;
    }
    let sub: Location.LocationSubscription | null = null;
    Location.watchPositionAsync({ accuracy: Location.Accuracy.High, timeInterval: 3000, distanceInterval: 5 }, (p) => { if (!simming.current) setHere({ lat: p.coords.latitude, lng: p.coords.longitude }); }).then((x) => (sub = x));
    return () => sub?.remove();
  }, []);

  // GPS nền chạy từ lúc đi đón tới hết chuyến; dừng ngay khi chuyến kết thúc hoặc bị huỷ.
  useEffect(() => {
    // Bật từ lúc đi đón: dấu vết đi đón dùng để xác nhận phụ thu đón xa và vị trí lúc khách quét mã.
    if ((trip?.status === "in_progress" || trip?.status === "driver_arriving") && !simming.current) startTripGps(trip.id).catch((e: Error) => setError(e.message));
    if (trip && ["completed", "rated", "cancelled_by_rider", "cancelled_by_driver"].includes(trip.status)) stopTripGps().catch(() => undefined);
  }, [trip?.status, trip]);

  if (!trip) return <View style={{ flex: 1, padding: 20, paddingTop: 80 }}>{error ? <Note tone="danger">{error}</Note> : <P muted>{tr("Đang tải chuyến…")}</P>}</View>;

  const pickup = { lat: trip.pickup_lat, lng: trip.pickup_lng };
  const dropoff = trip.dropoff_lat != null && trip.dropoff_lng != null ? { lat: trip.dropoff_lat, lng: trip.dropoff_lng } : null;
  const st = trip.status;
  const going = (st === "matched" || st === "driver_arriving") && !trip.driver_arrived_at;
  const waiting = st === "driver_arriving" && !!trip.driver_arrived_at;
  const target = going || waiting ? pickup : dropoff;
  const distM = here && target ? haversineKm(here, target) * 1000 : null;
  const pickupDone = handovers.some((h) => h.phase === "pickup");
  const dropoffDone = handovers.some((h) => h.phase === "dropoff");
  const forOther = !!trip.passenger_phone;
  const waitedMin = waiting && trip.driver_arrived_at ? Math.max(0, Math.floor((now - parseTs(trip.driver_arrived_at).getTime()) / 60000)) : 0;
  const billableMin = billableWait(waitedMin);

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

  /** Demo: cho xe chạy theo đường bộ thật tới mục tiêu, gửi vị trí mỗi giây như GPS thật. */
  async function simulateDrive() {
    if (!target || !here || sim) return;
    setSim(going ? tr("Đang chạy tới điểm đón…") : tr("Đang chở khách về…"));
    // Thử trên điện thoại thật: tạm ngắt GPS thật để không lẫn với vị trí giả lập.
    simming.current = true;
    if (!DEMO) await stopTripGps().catch(() => undefined);
    let path: LL[] = going ? approach ?? (await fetchRoute(here, target)) : parsePolyline(trip!.route_polyline);
    if (path.length < 2) path = await fetchRoute(here, target);
    path = [here, ...path, target];
    const km = path.slice(1).reduce((s, p, i) => s + haversineKm(path[i]!, p), 0);
    const steps = Math.min(40, Math.max(15, Math.round(km * 8)));
    for (const p of resample(path, steps)) {
      setHere(p);
      sendRealtime({ type: "location_update", lat: p.lat, lng: p.lng, trip_id: trip!.id });
      api.post("/drivers/me/location", p).catch(() => undefined); // khách vẫn thấy xe chạy kể cả khi không có WebSocket
      // Gửi cả lúc đi đón: máy chủ dùng dấu vết này để xác nhận phụ thu đón xa và vị trí lúc quét mã.
      await api.post(`/trips/${trip!.id}/gps-ping`, p).catch(() => undefined);
      await new Promise((r) => setTimeout(r, 1000));
    }
    simming.current = false;
    setSim(null);
  }

  function navigate() {
    if (!target) return;
    Linking.openURL(`https://www.google.com/maps/dir/?api=1&destination=${target.lat},${target.lng}&travelmode=driving`);
  }

  if (summary) {
    const f = summary.fare;
    const riderPays = paidAmount(summary.trip);
    return (
      <View style={{ flex: 1, backgroundColor: color.paper, padding: 20, paddingTop: 72, gap: 16 }}>
        <P muted>{tr("Thu của khách (tiền mặt hoặc chuyển khoản)")}</P>
        <Text style={{ fontFamily: font.bold, fontSize: 44, letterSpacing: -1.2, color: color.ink }}>{formatVnd(riderPays)}</Text>
        <P muted>{tr("Bạn giữ toàn bộ số tiền này. Phần của GoAn (")}{formatVnd(Math.max(0, riderPays - Number(summary.driver_actual_payout)))}{tr(") được ghi vào công nợ trên ví, nộp lại sau.")}</P>
        <View>
          <KV k={tr("Cước chuyến")} v={formatVnd(f.final_fare)} />
          {Number(summary.trip.discount_amount ?? 0) > 0 ? <KV k={tr("Khuyến mãi GoAn chịu")} v={`−${formatVnd(summary.trip.discount_amount)}`} /> : null}
          <KV k={tr("Phần của bạn")} v={formatVnd(f.driver_payout)} />
          {Number(f.pickup_surcharge) > 0 ? <KV k={tr("Trong đó phụ thu đón xa (100%)")} v={formatVnd(f.pickup_surcharge)} /> : null}
          {Number(f.waiting_fee ?? 0) > 0 ? <KV k={tr("Trong đó phí chờ (100%)")} v={formatVnd(f.waiting_fee ?? 0)} /> : null}
          <KV k={tr("Trích ký quỹ (15%)")} v={`−${formatVnd(summary.escrow_deducted)}`} />
          <KV k={tr("Bạn thực nhận")} v={formatVnd(summary.driver_actual_payout)} total />
        </View>
        <P muted>{tr("Nền tảng giữ")} {formatVnd(f.platform_commission)}{tr(", đã gồm bảo hiểm chuyến")} {formatVnd(f.insurance_fee)} {tr("và các chi phí vận hành.")}</P>
        {summary.route_deviation_detected ? <Note tone="warning">{tr("Quãng đường thực tế dài hơn 1,5 lần tuyến tối ưu. Chuyến được chuyển đối soát; bạn có thể giải trình trong mục Hỗ trợ.")}</Note> : null}
        <View style={{ marginTop: "auto" }}><Button title={tr("Tiếp tục nhận chuyến")} onPress={() => router.replace("/(tabs)")} /></View>
      </View>
    );
  }

  return (
    <View style={{ flex: 1, backgroundColor: color.paper }}>
      <MapView provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ height: waiting ? "28%" : "44%" }} initialRegion={{ latitude: pickup.lat, longitude: pickup.lng, latitudeDelta: 0.05, longitudeDelta: 0.05 }} showsUserLocation>
        <Marker coordinate={{ latitude: pickup.lat, longitude: pickup.lng }} pinColor={color.ink} title={tr("Điểm đón")} />
        {dropoff ? <Marker coordinate={{ latitude: dropoff.lat, longitude: dropoff.lng }} pinColor={color.green} title={tr("Điểm đến")} /> : null}
        {here ? <Marker coordinate={{ latitude: here.lat, longitude: here.lng }} title={tr("Bạn")}><View style={{ width: 24, height: 24, borderRadius: 12, backgroundColor: color.ink, borderWidth: 3, borderColor: color.paper }} /></Marker> : null}
        {going && approach ? <Polyline coordinates={toCoords(approach)} strokeColor={color.ink} strokeWidth={5} /> : null}
        {!going && dropoff ? <Polyline coordinates={trip.route_polyline ? toCoords(parsePolyline(trip.route_polyline)) : [{ latitude: pickup.lat, longitude: pickup.lng }, { latitude: dropoff.lat, longitude: dropoff.lng }]} strokeColor={color.green} strokeWidth={5} /> : null}
      </MapView>
      <View style={{ flex: 1, marginTop: -16, borderTopLeftRadius: 16, borderTopRightRadius: 16, backgroundColor: color.paper, padding: 20, gap: 14 }}>
        <H1>{going ? tr("Đến điểm đón") : waiting ? (!pickupDone ? tr("Lập biên bản nhận xe") : forOther ? tr("Nhập mã người đi") : tr("Chờ khách quét QR")) : st === "in_progress" ? tr("Đang chở khách về") : st.startsWith("cancelled") ? (st === "cancelled_by_rider" ? tr("Khách đã huỷ chuyến") : tr("Bạn đã huỷ chuyến")) : tr("Chuyến đã kết thúc")}</H1>
        {waiting ? (
          <View style={{ flexDirection: "row", alignItems: "center", gap: 10, padding: 12, borderRadius: 10, backgroundColor: color.field }}>
            <Icon name="clock" size={18} color={color.ink} />
            <Text style={[type.body, { flex: 1 }]}>
              {tr("Đã chờ")} {waitedMin} {tr("phút.")}{" "}
              {billableMin > 0 ? tr("Phí chờ {0} (tính tới lúc bắt đầu).", formatVnd(billableMin * WAIT_FEE_PER_MINUTE)) : tr("Miễn phí {0} phút đầu, sau đó {1}/phút.", WAIT_FREE_MINUTES, formatVnd(WAIT_FEE_PER_MINUTE))}
            </Text>
          </View>
        ) : null}
        {(going || waiting) && forOther ? (
          <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
            <View style={{ flex: 1 }}>
              <Text style={type.caption}>{tr("Đặt hộ · người đi")}</Text>
              <Text style={type.bodyStrong}>{trip.passenger_name ?? tr("Khách")} · {trip.passenger_phone}</Text>
            </View>
            <Pressable accessibilityRole="button" accessibilityLabel={tr("Gọi người đi")} onPress={() => Linking.openURL(`tel:${trip.passenger_phone}`)} style={{ width: 48, height: 48, borderRadius: 24, backgroundColor: color.field, alignItems: "center", justifyContent: "center" }}><Icon name="phone" size={20} /></Pressable>
          </View>
        ) : null}
        {waiting && !pickupDone ? <P muted>{tr("Chụp bốn góc xe, đồng hồ km và mức xăng trước khi lái. Chưa có biên bản thì chuyến không bắt đầu được.")}</P> : null}
        {waiting && pickupDone && forOther ? <P muted>{tr("Người đi đã nhận mã 4 số qua tin nhắn. Hỏi mã rồi nhập để bắt đầu chuyến. Người đặt có app thì cũng có thể quét QR.")}</P> : null}
        {waiting && pickupDone && qrToken ? (
          <View style={{ alignItems: "center", gap: 8 }}>
            <QRCode value={qrToken} size={180} />
            <Text selectable style={{ fontFamily: font.bold, fontSize: 16, letterSpacing: 0.6, textAlign: "center", color: color.ink, alignSelf: "stretch" }}>{qrToken.slice(0, 16)}{"\n"}{qrToken.slice(16)}</Text>
            <P muted>{tr("Chuyến chỉ bắt đầu khi khách quét đúng mã này. Không có QR thì không tính cước và không có bảo hiểm.")}</P>
          </View>
        ) : null}
        {trip.vehicle_model ? (
          <View style={{ flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 4 }}>
            <Icon name="car" size={22} color={color.muted} />
            <View style={{ flex: 1 }}>
              <Text style={type.bodyStrong}>{trip.vehicle_model} · {trip.vehicle_gearbox === "manual" ? tr("Số sàn") : tr("Số tự động")}</Text>
              <Text style={type.caption}>{tr("Xe của khách")}</Text>
            </View>
            {trip.vehicle_plate ? <View style={s.plate}><Text style={s.plateText}>{trip.vehicle_plate}</Text></View> : null}
          </View>
        ) : null}
        <View style={{ gap: 2 }}>
          <Text style={type.caption}>{going || waiting ? tr("Đón tại") : tr("Đưa tới")}</Text>
          <Text style={type.bodyStrong}>{(going || waiting ? trip.pickup_address : trip.dropoff_address) ?? "—"}</Text>
          {distM != null && !waiting ? <Text style={type.caption}>{tr("Còn")} {formatKm(distM / 1000)}</Text> : null}
        </View>
        {going || st === "in_progress" ? (
          <View style={{ flexDirection: "row", gap: 8 }}>
            <Pressable accessibilityRole="button" onPress={navigate} style={[s.row, { flex: 1, justifyContent: "center", borderRadius: 10, backgroundColor: color.field, borderBottomWidth: 0, minHeight: 56 }]}><Icon name="navigation" size={18} /><Text style={type.bodyStrong}>{tr("Chỉ đường")}</Text></Pressable>
            <Pressable accessibilityRole="button" onPress={openChat} style={[s.row, { flex: 1, justifyContent: "center", borderRadius: 10, backgroundColor: color.field, borderBottomWidth: 0, minHeight: 56 }]}><Icon name="message-circle" size={18} /><Text style={type.bodyStrong}>{tr("Nhắn khách")}</Text></Pressable>
          </View>
        ) : null}
        {SIM && (going || st === "in_progress") ? <Button variant="secondary" title={sim ?? (going ? tr("Giả lập chạy tới điểm đón") : tr("Giả lập chở khách tới nơi"))} disabled={!!sim} onPress={simulateDrive} /> : null}
        {SIM && sim && here ? <Text style={type.caption}>{tr("Vị trí giả lập:")} {here.lat.toFixed(5)}, {here.lng.toFixed(5)}</Text> : null}
        {st === "in_progress" ? <P muted>{tr("Đang ghi GPS mỗi 3 giây, kể cả khi khoá màn hình. Chỉ kết thúc được khi cách điểm đến dưới 300 m.")}</P> : null}
        {st === "cancelled_by_rider" && Number(trip.cancellation_fee) > 0 ? <P muted>{tr("Khách chịu phí huỷ")} {formatVnd(trip.cancellation_fee)}.</P> : null}
        {error ? <Note tone="danger">{error}</Note> : null}
        <View style={{ marginTop: "auto", gap: 8 }}>
          {going ? <Button title={tr("Đã đến điểm đón")} loading={busy} onPress={() => run(() => api.post(`/trips/${trip.id}/arrived`, here ?? {}))} /> : null}
          {waiting ? <Button variant={pickupDone ? "secondary" : "primary"} title={pickupDone ? tr("Chụp lại biên bản nhận xe") : tr("Lập biên bản nhận xe")} onPress={() => router.push({ pathname: "/handover", params: { trip: trip.id, phase: "pickup" } })} /> : null}
          {waiting && pickupDone && forOther ? <Button title={tr("Nhập mã người đi")} onPress={() => { setPin(""); setPinOpen(true); }} /> : null}
          {st === "in_progress" && !dropoffDone ? <Button title={tr("Lập biên bản trả xe")} onPress={() => router.push({ pathname: "/handover", params: { trip: trip.id, phase: "dropoff" } })} /> : null}
          {st === "in_progress" && dropoffDone ? <Button title={tr("Kết thúc chuyến")} loading={busy} onPress={() => run(async () => {
            const r = await api.post<CompleteTripResponse>(`/trips/${trip.id}/complete`, { ...(here ?? {}) }, { idempotent: true });
            await stopTripGps();
            setSummary(r);
          })} /> : null}
          {going || waiting || st === "in_progress" ? (
            <Pressable accessibilityRole="button" onPress={() => router.push({ pathname: "/sos", params: { trip: trip.id } })} style={{ alignSelf: "center", flexDirection: "row", alignItems: "center", gap: 6, padding: 10 }}>
              <Icon name="alert-octagon" size={16} color={color.danger} />
              <Text style={[type.bodyStrong, { color: color.danger }]}>{tr("SOS khẩn cấp")}</Text>
            </Pressable>
          ) : null}
          {going || waiting ? <Button variant="danger" title={waiting ? tr("Khách không có mặt, huỷ chuyến") : tr("Huỷ chuyến")} onPress={() => setCancelOpen(true)} /> : null}
          {st.startsWith("cancelled") || st === "completed" || st === "rated" ? <Button variant="secondary" title={tr("Về ca làm")} onPress={() => router.replace("/(tabs)")} /> : null}
        </View>
      </View>
      <Modal visible={cancelOpen} transparent animationType="slide" onRequestClose={() => setCancelOpen(false)}>
        <Pressable style={{ flex: 1, backgroundColor: color.scrim }} onPress={() => setCancelOpen(false)} accessibilityLabel={tr("Đóng")} />
        <View style={{ backgroundColor: color.paper, borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 20, gap: 12 }}>
          <H1>{tr("Huỷ chuyến?")}</H1>
          <P muted>{tr("Huỷ không có lý do chính đáng sẽ bị trừ điểm hoàn thành.")}</P>
          {DRIVER_CANCEL.map((r) => (
            <Pressable key={r} accessibilityRole="radio" accessibilityState={{ checked: reason === r }} onPress={() => setReason(r)} style={s.row}>
              <Text style={[type.bodyStrong, { flex: 1 }]}>{r}</Text>
              {reason === r ? <Icon name="check" size={22} /> : null}
            </Pressable>
          ))}
          <Button title={tr("Huỷ chuyến")} disabled={!reason} loading={busy} onPress={() => run(async () => { await api.post(`/trips/${trip.id}/cancel`, { reason }, { idempotent: true }); setCancelOpen(false); })} />
          <Button variant="secondary" title={tr("Quay lại")} onPress={() => setCancelOpen(false)} />
        </View>
      </Modal>
      <Modal visible={pinOpen} transparent animationType="slide" onRequestClose={() => setPinOpen(false)}>
        <Pressable style={{ flex: 1, backgroundColor: color.scrim }} onPress={() => setPinOpen(false)} accessibilityLabel={tr("Đóng")} />
        <View style={{ backgroundColor: color.paper, borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 20, gap: 12 }}>
          <H1>{tr("Mã người đi")}</H1>
          <P muted>{tr("Hỏi người đi mã 4 số trong tin nhắn GoAn. Nhập sai 5 lần thì chuyến bị khoá.")}</P>
          <TextInput value={pin} onChangeText={(v) => setPin(v.replace(/\D/g, "").slice(0, 4))} keyboardType="number-pad" autoFocus maxLength={4} accessibilityLabel={tr("Mã 4 số")}
            style={{ fontFamily: font.bold, fontSize: 36, letterSpacing: 18, textAlign: "center", paddingVertical: 12, borderRadius: 10, backgroundColor: color.field, color: color.ink }} />
          {error ? <Note tone="danger">{error}</Note> : null}
          <Button title={tr("Bắt đầu chuyến")} disabled={pin.length !== 4} loading={busy} onPress={() => run(async () => {
            await api.post(`/trips/${trip.id}/verify-pin`, { pin, ...(here ?? {}) });
            setPinOpen(false);
          })} />
        </View>
      </Modal>
    </View>
  );
}
