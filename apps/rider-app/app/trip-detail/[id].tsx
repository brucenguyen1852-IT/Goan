import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Text, View } from "react-native";
import { Button, H1, KV, Note, P, Screen, TRIP_STATUS_LABEL, color, formatKm, formatTime, formatVnd, type, type Trip, type TripEvent } from "@goan/mobile";
import { api } from "@/api";

const EVENT_LABEL: Record<string, string> = {
  created: "Tạo chuyến", matching_started: "Bắt đầu tìm tài xế", offer_sent: "Gửi lời mời cho tài xế",
  driver_accepted: "Tài xế nhận chuyến", driver_assigned_manually: "CSKH gán tài xế", driver_arrived: "Tài xế đến điểm đón",
  qr_verified: "Quét QR, bắt đầu chuyến", completed: "Kết thúc, chốt cước", rated: "Bạn đã đánh giá",
  cancelled: "Huỷ chuyến", no_driver_found: "Không tìm được tài xế", matching_retried: "Tìm lại tài xế",
};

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
  if (!trip) return <Screen>{error ? <Note tone="danger">{error}</Note> : <P muted>Đang tải…</P>}</Screen>;
  return (
    <Screen footer={<Button variant="secondary" title="Báo cáo sự cố" onPress={() => router.push({ pathname: "/ticket-new", params: { trip: trip.id } })} />}>
      <H1>{trip.dropoff_address ?? "Chuyến lái hộ"}</H1>
      <P muted>{TRIP_STATUS_LABEL[trip.status]}. Đón tại {trip.pickup_address ?? "điểm đón"}.</P>
      <View>
        {trip.distance_km ? <KV k="Quãng đường" v={formatKm(trip.distance_km)} /> : null}
        {trip.duration_minutes ? <KV k="Thời gian" v={`${trip.duration_minutes} phút`} /> : null}
        {Number(trip.cancellation_fee) > 0 ? <KV k="Phí huỷ" v={formatVnd(trip.cancellation_fee)} /> : null}
        <KV k={trip.final_fare ? "Đã thanh toán" : "Ước tính"} v={formatVnd(trip.final_fare ?? trip.estimated_fare)} total />
      </View>
      <Text style={type.title}>Diễn biến chuyến</Text>
      <View style={{ gap: 14 }}>
        {events.map((e) => (
          <View key={e.id} style={{ flexDirection: "row", gap: 12 }}>
            <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: color.ink, marginTop: 7 }} />
            <View><Text style={type.body}>{EVENT_LABEL[e.event_type] ?? e.event_type}</Text><Text style={type.caption}>{formatTime(e.created_at)}</Text></View>
          </View>
        ))}
      </View>
    </Screen>
  );
}
