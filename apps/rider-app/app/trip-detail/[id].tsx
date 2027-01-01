import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { hireBill, hoursName, isErrand, spanText, stopOf, tripPlace, tripTitle, paidAmount, RoundingLine, BottomSheet, Button, Card, Field, tap, H1, PersonCard, RouteLines, type TripContact, KV, RoutePreview, Note, P, Screen, TRIP_STATUS_LABEL, color, font, formatDate, formatKm, formatTime, formatVnd, parsePolyline, type, type Trip, type TripEvent, tr, lz } from "@goan/mobile";
import { api } from "@/api";
import { bookAgain } from "@/again";

const EVENT_LABEL: Record<string, string> = lz(() => ({
  created: tr("Tạo chuyến"), matching_started: tr("Bắt đầu tìm tài xế"), offer_sent: tr("Gửi lời mời cho tài xế"),
  driver_accepted: tr("Tài xế nhận chuyến"), driver_assigned_manually: tr("CSKH gán tài xế"), driver_arrived: tr("Tài xế đến điểm đón"),
  qr_verified: tr("Quét QR, bắt đầu chuyến"), completed: tr("Kết thúc, chốt cước"), rated: tr("Bạn đã đánh giá"),
  handover_submitted: tr("Tài xế gửi ảnh xe"), handover_confirmed: tr("Bạn xác nhận đã nhận xe"), handover_disputed: tr("Bạn khiếu nại tình trạng xe"), passenger_pin_verified: tr("Nhập đúng mã, bắt đầu chuyến"), sos_raised: tr("Đã gọi SOS"),
  errand_arrived: tr("Xe tới nơi làm việc"), errand_done: tr("Xong việc, xe quay về"), prepaid: tr("Đã trả tiền cho tài xế"),
  cancelled: tr("Huỷ chuyến"), no_driver_found: tr("Không tìm được tài xế"), matching_retried: tr("Tìm lại tài xế"),
}));

export default function TripDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [trip, setTrip] = useState<Trip | null>(null);
  const [events, setEvents] = useState<TripEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [driver, setDriver] = useState<TripContact | null>(null);
  const [reporting, setReporting] = useState(false);
  const [note, setNote] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reportError, setReportError] = useState<string | null>(null);
  useEffect(() => {
    api.get<TripContact>(`/trips/${id}/contact`).then(setDriver).catch(() => undefined);
    Promise.all([api.get<Trip>(`/trips/${id}`), api.get<TripEvent[]>(`/trips/${id}/events`)])
      .then(([t, e]) => { setTrip(t); setEvents(e); }).catch((e: Error) => setError(e.message));
  }, [id]);
  if (!trip) return <Screen back>{error ? <Note tone="danger">{error}</Note> : <P muted>{tr("Đang tải…")}</P>}</Screen>;

  const pickup = { lat: trip.pickup_lat, lng: trip.pickup_lng };
  const dropoff = stopOf(trip);
  const timeline = events.filter((e) => EVENT_LABEL[e.event_type]).filter((e, i, events) => i === 0 || events[i - 1]!.event_type !== e.event_type);
  const paid = !!trip.final_fare;
  const gross = trip.final_fare ?? (trip.hire ? String(hireBill(trip.hire, Math.ceil(trip.hire.elapsed_seconds / 60), Number(trip.waiting_fee ?? 0)).total) : trip.estimated_fare);
  const finished = trip.status === "completed" || trip.status === "rated";

  async function report() {
    setBusy(true);
    setReportError(null);
    try {
      await api.post(`/trips/${id}/report-private-deal`, { note: note.trim() || null });
      tap("success");
      setSent(true);
      setReporting(false);
    } catch (e) {
      setReportError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen back footer={
      <>
        {finished && driver?.name ? <Button title={tr("Gọi lại {0}", driver.name)} onPress={() => { tap(); router.push(bookAgain(trip, driver.name!)); }} /> : null}
        <Button variant="secondary" title={tr("Báo cáo sự cố")} onPress={() => router.push({ pathname: "/ticket-new", params: { trip: trip.id } })} />
      </>
    }>
      <View style={{ height: 190, borderRadius: 22, overflow: "hidden", backgroundColor: color.fog }}>
        <RoutePreview still work={isErrand(trip)} plain={!!trip.hire} style={{ flex: 1 }} pickup={pickup} dropoff={dropoff} points={trip.route_polyline ? parsePolyline(trip.route_polyline) : null} />
      </View>
      <View style={{ gap: 4 }}>
        <Text style={type.caption}>{formatDate(trip.requested_at)} {tr("lúc")} {formatTime(trip.requested_at)}. {TRIP_STATUS_LABEL[trip.status]}</Text>
        {trip.scheduled_at ? <Text style={type.bodyStrong}>{tr("Đón lúc {0}", `${formatTime(trip.scheduled_at)}, ${formatDate(trip.scheduled_at)}`)}</Text> : null}
        <H1>{tripTitle(trip)}</H1>
      </View>
      {driver?.name ? <PersonCard who={driver} role="driver" /> : null}
      <Card><RouteLines from={trip.pickup_address ?? tr("Điểm đón")} to={tripPlace(trip) ?? tr("Điểm đến")} back={isErrand(trip)} /></Card>
      <Card style={{ gap: 2 }}>
        <Text style={[type.title, { marginBottom: 6 }]}>{paid ? tr("Biên nhận") : tr("Cước")}</Text>
        {trip.hire ? <KV k={tr("Gói {0}", hoursName(trip.hire.minutes))} v={formatVnd(trip.hire.price)} /> : null}
        {trip.hire?.overtime_minutes ? <KV k={tr("Quá giờ {0}", spanText(trip.hire.overtime_minutes))} v={formatVnd(trip.hire.overtime_fee)} /> : null}
        {trip.hire?.elapsed_seconds ? <KV k={tr("Thời gian")} v={spanText(Math.ceil(trip.hire.elapsed_seconds / 60))} /> : null}
        {trip.hire && Number(trip.waiting_fee ?? 0) > 0 ? <KV k={tr("Phí chờ tại điểm đón")} v={formatVnd(trip.waiting_fee)} /> : null}
        {trip.hire ? <RoundingLine amount={Number(gross) - Number(trip.hire.price) - Number(trip.hire.overtime_fee) - Number(trip.waiting_fee ?? 0)} /> : null}
        {trip.distance_km && !trip.hire ? <KV k={tr("Quãng đường")} v={formatKm(trip.distance_km)} /> : null}
        {trip.duration_minutes && !trip.hire ? <KV k={tr("Thời gian")} v={tr("{0} phút", trip.duration_minutes)} /> : null}
        {Number(trip.errand_wait_fee ?? 0) > 0 ? <KV k={tr("Chờ thêm {0} phút", trip.errand_wait_minutes ?? 0)} v={formatVnd(trip.errand_wait_fee ?? 0)} /> : null}
        {Number(trip.cancellation_fee) > 0 ? <KV k={tr("Phí huỷ")} v={formatVnd(trip.cancellation_fee)} /> : null}
        {Number(trip.discount_amount ?? 0) > 0 ? <KV k={tr("Cước chuyến")} v={formatVnd(trip.final_fare ?? trip.estimated_fare)} /> : null}
        {Number(trip.discount_amount ?? 0) > 0 ? <KV k={tr("Khuyến mãi {0}", trip.promo_code ?? "")} v={`−${formatVnd(trip.discount_amount)}`} /> : null}
        <KV k={paid ? tr("Đã trả tài xế") : tr("Ước tính")} v={formatVnd(paidAmount({ ...trip, final_fare: gross }))} total />
        {paid ? <Text style={[type.caption, { marginTop: 6 }]}>{tr("Mã chuyến")} {trip.id.slice(0, 8).toUpperCase()}.</Text> : null}
      </Card>
      {trip.key_spot ? <Card><KV k={tr("Chỗ để chìa khoá")} v={trip.key_spot} /></Card> : null}
      <Text style={type.title}>{tr("Diễn biến chuyến")}</Text>
      <Card style={{ gap: 0, paddingBottom: 4 }}>
        {timeline.map((e, i) => (
          <View key={`${e.event_type}-${i}`} style={{ flexDirection: "row", gap: 12 }}>
            <View style={{ alignItems: "center", width: 12 }}>
              <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: i === timeline.length - 1 ? color.primary : color.ink, marginTop: 7 }} />
              {i < timeline.length - 1 ? <View style={{ width: 2, flex: 1, backgroundColor: color.line, marginVertical: 2 }} /> : null}
            </View>
            <View style={{ paddingBottom: 14, flex: 1 }}>
              <Text style={[type.body, { fontFamily: font.medium }]}>{EVENT_LABEL[e.event_type] ?? e.event_type}</Text>
              <Text style={type.caption}>{formatTime(e.created_at)}</Text>
            </View>
          </View>
        ))}
      </Card>
      {sent ? <Note>{tr("GoAn đã nhận. Nhân viên sẽ xem lại chuyến này.")}</Note>
        : trip.driver_id ? (
          <Pressable accessibilityRole="button" onPress={() => setReporting(true)} style={{ minHeight: 44, alignItems: "center", justifyContent: "center" }}>
            <Text style={[type.caption, { textDecorationLine: "underline" }]}>{tr("Báo tài xế rủ đi ngoài app")}</Text>
          </Pressable>
        ) : null}
      <BottomSheet open={reporting} onClose={() => setReporting(false)} title={tr("Báo tài xế rủ đi ngoài app")} note={tr("Chuyến ngoài app không có giá chốt trước, không có hồ sơ khi xe gặp chuyện. Bạn báo thì không mất gì.")}>
        <Field label={tr("Tài xế đã nói gì? (không bắt buộc)")} value={note} onChangeText={setNote} maxLength={300} />
        {reportError ? <Note tone="danger">{reportError}</Note> : null}
        <Button title={tr("Gửi cho GoAn")} loading={busy} onPress={report} />
      </BottomSheet>
    </Screen>
  );
}
