import { useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { Modal, Pressable, Share, Text, TextInput, View } from "react-native";
import MapView, { Marker, Polyline } from "react-native-maps";
import { paidAmount, Button, H1, MAP_PROVIDER, haversineKm, formatKm, parsePolyline, toCoords, MAP_STYLE, Note, P, Plate, color, font, formatVnd, s, type, useRealtime, type Conversation, type Trip, type Handover, WAIT_FREE_MINUTES, WAIT_FEE_PER_MINUTE, tr, lz, Icon, parseTs, billableWait } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

const CANCEL_REASONS = lz(() => ([tr("Tài xế đến quá lâu"), tr("Tôi đổi kế hoạch"), tr("Đặt nhầm điểm đón"), tr("Lý do khác")]));
const RATE_TAGS = lz(() => ([tr("Lái êm"), tr("Đúng giờ"), tr("Lịch sự"), tr("Thạo đường"), tr("Giữ xe cẩn thận")]));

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
  const [handovers, setHandovers] = useState<Handover[]>([]);
  const [passenger, setPassenger] = useState<{ passenger_name: string | null; pin: string | null } | null>(null);
  const mounted = useRef(true);

  const load = useCallback(async () => {
    try {
      const t = await api.get<Trip>(`/trips/${id}`);
      if (mounted.current) { setTrip(t); setError(null); }
      if (["driver_arriving", "in_progress", "completed", "rated"].includes(t.status)) {
        const h = await api.get<Handover[]>(`/trips/${id}/handover`).catch(() => null);
        if (h && mounted.current) setHandovers(h);
      }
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

  // Dự phòng khi WebSocket không tới được: lấy vị trí tài xế qua HTTP mỗi 1,5 giây trong lúc xe đang tới / đang chạy.
  const tracking = trip ? ["matched", "driver_arriving", "qr_verified", "in_progress"].includes(trip.status) : false;
  useEffect(() => {
    if (!tracking) return;
    const tick = () =>
      api.get<{ lat: number | null; lng: number | null }>(`/trips/${id}/driver-location`)
        .then((p) => { if (mounted.current && p.lat != null && p.lng != null) setDriverAt({ latitude: p.lat, longitude: p.lng }); })
        .catch(() => undefined);
    tick();
    const t = setInterval(tick, 1500);
    return () => clearInterval(t);
  }, [tracking, id]);
  // Chuyển trạng thái nhanh hơn chu kỳ 4 giây khi đang chờ tài xế nhận.
  useEffect(() => {
    if (trip?.status !== "matching") return;
    const t = setInterval(load, 1500);
    return () => clearInterval(t);
  }, [trip?.status, load]);

  const hasPassenger = !!trip?.passenger_phone;
  useEffect(() => {
    if (!hasPassenger) return;
    api.get<{ passenger_name: string | null; pin: string | null }>(`/trips/${id}/passenger`).then((p) => { if (mounted.current) setPassenger(p); }).catch(() => undefined);
  }, [hasPassenger, id]);

  useRealtime((m) => {
    if (m.trip_id !== id) return;
    if (m.type === "driver_location" && typeof m.lat === "number" && typeof m.lng === "number") setDriverAt({ latitude: m.lat, longitude: m.lng });
    else load();
  });

  if (!trip) return <View style={{ flex: 1, backgroundColor: color.paper, padding: 20, paddingTop: 80 }}>{error ? <Note tone="danger">{error}</Note> : <P muted>{tr("Đang tải chuyến…")}</P>}</View>;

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
    else setError(tr("Cuộc trò chuyện sẽ mở khi tài xế nhận chuyến."));
  }

  async function shareTrip() {
    try {
      const { url } = await api.post<{ url: string }>(`/trips/${trip!.id}/share-link`);
      await Share.share({ message: tr("Theo dõi chuyến lái hộ GoAn của mình{0}: {1}", trip!.dropoff_address ? tr(" về {0}", trip!.dropoff_address) : "", url) });
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const st = trip.status;
  const arrived = st === "driver_arriving" && !!trip.driver_arrived_at;
  const forOther = !!trip.passenger_phone;
  const pickupH = handovers.find((h) => h.phase === "pickup");
  const dropoffH = handovers.find((h) => h.phase === "dropoff");
  const waitedMin = arrived && trip.driver_arrived_at ? Math.max(0, Math.floor((Date.now() - parseTs(trip.driver_arrived_at).getTime()) / 60000)) : 0;
  const title =
    st === "matching" || st === "requested" ? tr("Đang tìm tài xế gần bạn")
    : st === "no_driver_found" ? tr("Chưa tìm được tài xế")
    : st === "matched" || (st === "driver_arriving" && !arrived) ? tr("Tài xế đang đến")
    : arrived ? tr("Tài xế đã đến điểm đón")
    : st === "in_progress" || st === "qr_verified" ? tr("Đang trên đường về")
    : st === "completed" ? tr("Bạn và xe đã về đến nơi")
    : st === "rated" ? tr("Cảm ơn bạn đã đi cùng GoAn")
    : st === "cancelled_by_driver" ? tr("Tài xế đã huỷ chuyến") : tr("Đã huỷ chuyến");

  return (
    <View style={{ flex: 1, backgroundColor: color.paper }}>
      <MapView provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ height: "42%" }} initialRegion={{ ...pickup, latitudeDelta: 0.04, longitudeDelta: 0.04 }}>
        <Marker coordinate={pickup} pinColor={color.ink} title={tr("Điểm đón")} />
        {dropoff ? <Marker coordinate={dropoff} pinColor={color.green} title={tr("Điểm đến")} /> : null}
        {dropoff ? <Polyline coordinates={trip.route_polyline ? toCoords(parsePolyline(trip.route_polyline)) : [pickup, dropoff]} strokeColor={color.green} strokeWidth={5} /> : null}
        {driverAt && tracking ? <Marker coordinate={driverAt} title={tr("Tài xế")}><View style={{ width: 26, height: 26, borderRadius: 13, backgroundColor: color.ink, borderWidth: 3, borderColor: color.paper }} /></Marker> : null}
      </MapView>
      <Pressable accessibilityRole="button" accessibilityLabel={tr("Về trang chủ")} onPress={() => router.replace("/(tabs)")} style={{ position: "absolute", top: 56, left: 16, width: 44, height: 44, borderRadius: 22, backgroundColor: color.paper, alignItems: "center", justifyContent: "center", elevation: 3 }}>
        <Icon name="home" size={20} />
      </Pressable>
      <View style={{ flex: 1, marginTop: -16, borderTopLeftRadius: 16, borderTopRightRadius: 16, backgroundColor: color.paper, padding: 20, gap: 14 }}>
        <H1>{title}</H1>
        {(st === "matched" || st === "driver_arriving") && !arrived && driverAt ? (() => {
          const km = haversineKm({ lat: driverAt.latitude, lng: driverAt.longitude }, { lat: trip.pickup_lat, lng: trip.pickup_lng }) * 1.3;
          const min = Math.max(1, Math.round((km / 22) * 60));
          return <Text style={[type.bodyStrong, { color: color.greenDeep }]}>{tr("Cách bạn")} {formatKm(km)}{tr(", khoảng")} {min} {tr("phút")}</Text>;
        })() : null}
        {(st === "matching" || st === "requested") ? <P muted>{tr("Đang mở rộng bán kính tìm dần 5, 8 rồi 12 km. Huỷ lúc này không mất phí.")}</P> : null}
        {st === "no_driver_found" ? <P muted>{tr("Chưa có tài xế nào nhận. Bạn không bị tính phí.")}</P> : null}
        {forOther && passenger?.pin && ["requested", "matching", "matched", "driver_arriving"].includes(st) ? (
          <View style={{ padding: 14, borderRadius: 10, backgroundColor: color.field, gap: 4 }}>
            <Text style={type.caption}>{tr("Đặt hộ")} {trip.passenger_name ?? passenger.passenger_name ?? tr("người đi")} · {trip.passenger_phone}</Text>
            <Text style={{ fontFamily: font.bold, fontSize: 30, letterSpacing: 8, color: color.ink }}>{passenger.pin}</Text>
            <Text style={type.caption}>{tr("Mã nhận xe đã gửi qua tin nhắn cho người đi. Người đi đọc mã này cho tài xế để bắt đầu chuyến.")}</Text>
          </View>
        ) : null}
        {arrived ? <Note>{forOther ? tr("Tài xế đã tới. Nhắc người đi đọc mã nhận xe cho tài xế.") : tr("Kiểm tra tài xế mặc đồng phục GoAn, rồi quét mã QR trên điện thoại tài xế. Chuyến chỉ bắt đầu khi mã khớp. Đừng giao chìa khoá nếu mã sai.")}</Note> : null}
        {arrived ? (
          <Text style={type.caption}>
            {tr("Tài xế đã chờ")} {waitedMin} {tr("phút. Miễn phí")} {WAIT_FREE_MINUTES} {tr("phút đầu, sau đó")} {formatVnd(WAIT_FEE_PER_MINUTE)}{tr("/phút")}{waitedMin > WAIT_FREE_MINUTES ? tr(" (hiện {0})", formatVnd(billableWait(waitedMin) * WAIT_FEE_PER_MINUTE)) : ""}.
          </Text>
        ) : null}
        {arrived && !pickupH ? <P muted>{tr("Tài xế đang chụp ảnh xe (biên bản nhận xe) trước khi lái.")}</P> : null}
        {(arrived || st === "in_progress") && pickupH ? (
          <Pressable accessibilityRole="button" onPress={() => router.push({ pathname: "/handover/[id]", params: { id: trip.id, phase: "pickup" } })} style={[s.row, { borderBottomWidth: 0, backgroundColor: color.field, borderRadius: 10, paddingHorizontal: 14 }]}>
            <Icon name="camera" size={18} />
            <Text style={[type.bodyStrong, { flex: 1 }]}>{tr("Biên bản nhận xe ·")} {pickupH.photo_urls.length} {tr("ảnh")}</Text>
            <Icon name="chevron-right" size={18} />
          </Pressable>
        ) : null}
        {(st === "completed" || st === "rated") && dropoffH ? (
          <Pressable accessibilityRole="button" onPress={() => router.push({ pathname: "/handover/[id]", params: { id: trip.id, phase: "dropoff" } })} style={[s.row, { borderBottomWidth: 0, backgroundColor: dropoffH.rider_status === "pending" ? color.amberSoft : color.field, borderRadius: 10, paddingHorizontal: 14 }]}>
            <Icon name="camera" size={18} />
            <Text style={[type.bodyStrong, { flex: 1 }]}>{dropoffH.rider_status === "pending" ? tr("Kiểm tra xe và xác nhận biên bản trả xe") : dropoffH.rider_status === "disputed" ? tr("Biên bản trả xe · đã khiếu nại") : tr("Biên bản trả xe · đã xác nhận")}</Text>
            <Icon name="chevron-right" size={18} />
          </Pressable>
        ) : null}
        {(st === "matched" || st === "driver_arriving" || st === "in_progress") && vehicle ? (
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
            <View><Text style={type.caption}>{tr("Tài xế sẽ lái")}</Text><Text style={type.bodyStrong}>{vehicle.model}</Text></View>
            <Plate value={vehicle.plate} />
          </View>
        ) : null}
        {(st === "matched" || st === "driver_arriving" || st === "in_progress") ? (
          <View style={{ flexDirection: "row", gap: 8 }}>
            {[{ icon: "message-circle" as const, label: tr("Nhắn tin"), on: openChat }, { icon: "share-2" as const, label: tr("Chia sẻ"), on: shareTrip }, st === "in_progress" || arrived ? { icon: "alert-octagon" as const, label: "SOS", on: () => router.push({ pathname: "/sos", params: { trip: trip.id, contact: emergency?.phone ?? "" } }) } : null]
              .filter((x): x is NonNullable<typeof x> => x !== null)
              .map((a) => (
                <Pressable key={a.label} accessibilityRole="button" onPress={a.on} style={{ flex: 1, minHeight: 64, borderRadius: 10, backgroundColor: color.field, alignItems: "center", justifyContent: "center", gap: 3 }}>
                  <Icon name={a.icon} size={20} color={a.label === "SOS" ? color.danger : color.ink} />
                  <Text style={{ fontFamily: font.semibold, fontSize: 14, color: a.label === "SOS" ? color.danger : color.ink }}>{a.label}</Text>
                </Pressable>
              ))}
          </View>
        ) : null}
        {st === "completed" && trip.final_fare ? (
          <>
            <Text style={type.money}>{tr("Trả tài xế")} {formatVnd(paidAmount(trip))}{Number(trip.discount_amount ?? 0) > 0 ? <Text style={[type.caption, { color: color.greenDeep }]}>{"  "}{tr("đã giảm")} {formatVnd(trip.discount_amount)}</Text> : null}</Text>
            <View accessibilityRole="radiogroup" style={{ flexDirection: "row", gap: 4 }}>
              {[1, 2, 3, 4, 5].map((n) => (
                <Pressable key={n} accessibilityRole="radio" accessibilityLabel={`${n} sao`} accessibilityState={{ checked: stars === n }} onPress={() => setStars(n)} style={{ width: 48, height: 48, alignItems: "center", justifyContent: "center" }}>
                  <Icon name={n <= stars ? "star-solid" : "star"} size={36} color={n <= stars ? "#F2A71B" : color.disabled} accent="#F2A71B" />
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
            <TextInput accessibilityLabel={tr("Góp ý thêm")} placeholder={tr("Góp ý thêm (không bắt buộc)")} value={comment} onChangeText={setComment} style={s.input} />
          </>
        ) : null}
        {st === "rated" && trip.final_fare ? <Text style={type.money}>{tr("Trả tài xế")} {formatVnd(paidAmount(trip))}{Number(trip.discount_amount ?? 0) > 0 ? <Text style={[type.caption, { color: color.greenDeep }]}>{"  "}{tr("đã giảm")} {formatVnd(trip.discount_amount)}</Text> : null}</Text> : null}
        {st.startsWith("cancelled") && Number(trip.cancellation_fee) > 0 ? <P muted>{tr("Phí huỷ")} {formatVnd(trip.cancellation_fee)} {tr("vì đã quá 5 phút kể từ khi tài xế nhận.")}</P> : null}
        {error ? <Note tone="danger">{error}</Note> : null}
        <View style={{ marginTop: "auto", gap: 8 }}>
          {arrived ? <Button title={tr("Quét QR để bắt đầu")} onPress={() => router.push(`/scan/${trip.id}`)} /> : null}
          {st === "no_driver_found" ? <Button title={tr("Tìm lại")} loading={busy} onPress={() => run(() => api.post(`/trips/${trip.id}/retry-matching`))} /> : null}
          {st === "completed" ? <Button title={tr("Gửi đánh giá")} loading={busy} onPress={() => run(() => api.post(`/trips/${trip.id}/rate`, { stars, comment: [tags.join(", "), comment.trim()].filter(Boolean).join(". ") || null }))} /> : null}
          {st === "completed" || st === "rated" ? <Button variant="secondary" title={tr("Báo cáo sự cố")} onPress={() => router.push({ pathname: "/ticket-new", params: { trip: trip.id } })} /> : null}
          {st.startsWith("cancelled") || st === "rated" ? <Button variant="secondary" title={tr("Về trang chủ")} onPress={() => router.replace("/(tabs)")} /> : null}
          {["requested", "matching", "matched", "driver_arriving", "no_driver_found"].includes(st) ? <Button variant="danger" title={tr("Huỷ chuyến")} onPress={() => setCancelOpen(true)} /> : null}
        </View>
      </View>
      <Modal visible={cancelOpen} transparent animationType="slide" onRequestClose={() => setCancelOpen(false)}>
        <Pressable style={{ flex: 1, backgroundColor: color.scrim }} onPress={() => setCancelOpen(false)} accessibilityLabel={tr("Đóng")} />
        <View style={{ backgroundColor: color.paper, borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 20, gap: 12 }}>
          <H1>{tr("Huỷ chuyến?")}</H1>
          <P muted>{tr("Huỷ trong 5 phút đầu sau khi tài xế nhận thì miễn phí, sau đó phí huỷ 20.000đ.")}</P>
          {CANCEL_REASONS.map((r) => (
            <Pressable key={r} accessibilityRole="radio" accessibilityState={{ checked: reason === r }} onPress={() => setReason(r)} style={s.row}>
              <Text style={[type.bodyStrong, { flex: 1 }]}>{r}</Text>
              {reason === r ? <Icon name="check" size={22} /> : null}
            </Pressable>
          ))}
          <Button title={tr("Huỷ chuyến")} disabled={!reason} loading={busy} onPress={() => run(async () => { await api.post(`/trips/${trip.id}/cancel`, { reason }, { idempotent: true }); setCancelOpen(false); })} />
          <Button variant="secondary" title={tr("Giữ chuyến")} onPress={() => setCancelOpen(false)} />
        </View>
      </Modal>
    </View>
  );
}
