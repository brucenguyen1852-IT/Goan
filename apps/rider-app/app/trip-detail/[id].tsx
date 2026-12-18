import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Text, View } from "react-native";
import MapView, { Marker, Polyline } from "react-native-maps";
import { paidAmount, Button, H1, KV, MAP_PROVIDER, MAP_STYLE, Note, P, Screen, TRIP_STATUS_LABEL, color, font, formatDate, formatKm, formatTime, formatVnd, parsePolyline, toCoords, type, type Trip, type TripEvent, tr, lz } from "@goan/mobile";
import { api } from "@/api";

const EVENT_LABEL: Record<string, string> = lz(() => ({
  created: tr("Tạo chuyến"), matching_started: tr("Bắt đầu tìm tài xế"), offer_sent: tr("Gửi lời mời cho tài xế"),
  driver_accepted: tr("Tài xế nhận chuyến"), driver_assigned_manually: tr("CSKH gán tài xế"), driver_arrived: tr("Tài xế đến điểm đón"),
  qr_verified: tr("Quét QR, bắt đầu chuyến"), completed: tr("Kết thúc, chốt cước"), rated: tr("Bạn đã đánh giá"),
  cancelled: tr("Huỷ chuyến"), no_driver_found: tr("Không tìm được tài xế"), matching_retried: tr("Tìm lại tài xế"),
}));

export default function TripDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [trip, setTrip] = useState<Trip | null>(null);
  const [events, setEvents] = useState<TripEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    Promise.all([api.get<Trip>(`/trips/${id}`), api.get<TripEvent[]>(`/trips/${id}/events`)])
      .then(([t, e]) => { setTrip(t); setEvents(e); }).catch((e: Error) => setError(e.message));
  }, [id]);
  if (!trip) return <Screen back>{error ? <Note tone="danger">{error}</Note> : <P muted>{tr("Đang tải…")}</P>}</Screen>;

  const pickup = { latitude: trip.pickup_lat, longitude: trip.pickup_lng };
  const dropoff = trip.dropoff_lat != null && trip.dropoff_lng != null ? { latitude: trip.dropoff_lat, longitude: trip.dropoff_lng } : null;
  const line = trip.route_polyline ? toCoords(parsePolyline(trip.route_polyline)) : dropoff ? [pickup, dropoff] : [];
  // Một số bước ghi hai lần (ví dụ QR được xác nhận lại): chỉ hiện một dòng cho các bước liền nhau giống nhau.
  const timeline = events.filter((e, i) => i === 0 || events[i - 1]!.event_type !== e.event_type);
  const paid = !!trip.final_fare;

  return (
    <Screen back footer={<Button variant="secondary" title={tr("Báo cáo sự cố")} onPress={() => router.push({ pathname: "/ticket-new", params: { trip: trip.id } })} />}>
      <View style={{ height: 180, borderRadius: 12, overflow: "hidden", backgroundColor: color.fog }}>
        <MapView provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ flex: 1 }} scrollEnabled={false} zoomEnabled={false}
          initialRegion={{ ...pickup, latitudeDelta: 0.04, longitudeDelta: 0.04 }}>
          <Marker coordinate={pickup} pinColor={color.ink} title={tr("Điểm đón")} />
          {dropoff ? <Marker coordinate={dropoff} pinColor={color.green} title={tr("Điểm đến")} /> : null}
          {line.length > 1 ? <Polyline coordinates={line} strokeColor={color.green} strokeWidth={4} /> : null}
        </MapView>
      </View>
      <View style={{ gap: 4 }}>
        <Text style={type.caption}>{formatDate(trip.requested_at)} {tr("lúc")} {formatTime(trip.requested_at)}. {TRIP_STATUS_LABEL[trip.status]}</Text>
        <H1>{trip.dropoff_address ?? tr("Chuyến lái hộ")}</H1>
      </View>
      <View style={{ gap: 10 }}>
        <View style={{ flexDirection: "row", gap: 12 }}>
          <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: color.ink, marginTop: 6 }} />
          <View style={{ flex: 1 }}><Text style={type.caption}>{tr("Đón")}</Text><Text style={type.body}>{trip.pickup_address ?? tr("Điểm đón")}</Text></View>
        </View>
        <View style={{ flexDirection: "row", gap: 12 }}>
          <View style={{ width: 10, height: 10, borderRadius: 2, backgroundColor: color.green, marginTop: 6 }} />
          <View style={{ flex: 1 }}><Text style={type.caption}>{tr("Đến")}</Text><Text style={type.body}>{trip.dropoff_address ?? tr("Điểm đến")}</Text></View>
        </View>
      </View>
      <View style={{ backgroundColor: color.fog, borderRadius: 12, padding: 14, gap: 2 }}>
        <Text style={[type.title, { marginBottom: 6 }]}>{paid ? tr("Biên nhận") : tr("Cước")}</Text>
        {trip.distance_km ? <KV k={tr("Quãng đường")} v={formatKm(trip.distance_km)} /> : null}
        {trip.duration_minutes ? <KV k={tr("Thời gian")} v={tr("{0} phút", trip.duration_minutes)} /> : null}
        {Number(trip.cancellation_fee) > 0 ? <KV k={tr("Phí huỷ")} v={formatVnd(trip.cancellation_fee)} /> : null}
        {Number(trip.discount_amount ?? 0) > 0 ? <KV k={tr("Cước chuyến")} v={formatVnd(trip.final_fare ?? trip.estimated_fare)} /> : null}
        {Number(trip.discount_amount ?? 0) > 0 ? <KV k={tr("Khuyến mãi {0}", trip.promo_code ?? "")} v={`−${formatVnd(trip.discount_amount)}`} /> : null}
        <KV k={paid ? tr("Đã trả tài xế") : tr("Ước tính")} v={formatVnd(paidAmount(trip))} total />
        {paid ? <Text style={[type.caption, { marginTop: 6 }]}>{tr("Đã gồm bảo hiểm chuyến. Mã chuyến")} {trip.id.slice(0, 8).toUpperCase()}.</Text> : null}
      </View>
      <Text style={type.title}>{tr("Diễn biến chuyến")}</Text>
      <View style={{ gap: 0 }}>
        {timeline.map((e, i) => (
          <View key={`${e.event_type}-${i}`} style={{ flexDirection: "row", gap: 12 }}>
            <View style={{ alignItems: "center", width: 12 }}>
              <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: i === timeline.length - 1 ? color.green : color.ink, marginTop: 7 }} />
              {i < timeline.length - 1 ? <View style={{ width: 2, flex: 1, backgroundColor: color.line, marginVertical: 2 }} /> : null}
            </View>
            <View style={{ paddingBottom: 14, flex: 1 }}>
              <Text style={[type.body, { fontFamily: font.medium }]}>{EVENT_LABEL[e.event_type] ?? e.event_type}</Text>
              <Text style={type.caption}>{formatTime(e.created_at)}</Text>
            </View>
          </View>
        ))}
      </View>
    </Screen>
  );
}
