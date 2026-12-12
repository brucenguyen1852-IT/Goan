import { Feather } from "@expo/vector-icons";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable, Text, View } from "react-native";
import MapView, { Marker, Polyline } from "react-native-maps";
import { Button, FareBreakdownView, MAP_PROVIDER, MAP_STYLE, Note, P, TIME_BAND_LABEL, color, font, formatKm, formatTime, formatVnd, s, type, uuid, type FareEstimate, type TripCreateResponse } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

export default function Quote() {
  const router = useRouter();
  const { pickup, dropoff, partnerToken, vehicle, resetDraft } = useRider();
  const [est, setEst] = useState<FareEstimate | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [booking, setBooking] = useState(false);
  // Một khoá cho cả lần đặt này: bấm lại sau khi mất sóng vẫn gửi đúng khoá cũ.
  const [idem] = useState(uuid);

  useEffect(() => {
    if (!pickup || !dropoff) return;
    api.post<FareEstimate>("/pricing/estimate", { pickup: { lat: pickup.lat, lng: pickup.lng }, dropoff: { lat: dropoff.lat, lng: dropoff.lng } })
      .then(setEst).catch((e: Error) => setError(e.message));
  }, [pickup, dropoff]);

  if (!pickup || !dropoff) return null;

  async function book() {
    if (!vehicle) return router.push("/vehicle");
    setBooking(true);
    setError(null);
    try {
      const res = await api.post<TripCreateResponse>("/trips", {
        pickup: { lat: pickup!.lat, lng: pickup!.lng }, pickup_address: pickup!.address,
        dropoff: { lat: dropoff!.lat, lng: dropoff!.lng }, dropoff_address: dropoff!.address,
        restaurant_partner_qr_token: partnerToken, idempotency_key: idem,
      });
      resetDraft();
      router.replace(`/trip/${res.trip.id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBooking(false);
    }
  }

  const eta = est ? formatTime(new Date(Date.now() + (6 + est.duration_minutes) * 60000).toISOString()) : "";
  return (
    <View style={{ flex: 1, backgroundColor: color.paper }}>
      <MapView provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ height: "38%" }}
        initialRegion={{ latitude: (pickup.lat + dropoff.lat) / 2, longitude: (pickup.lng + dropoff.lng) / 2, latitudeDelta: Math.abs(pickup.lat - dropoff.lat) * 1.8 + 0.01, longitudeDelta: Math.abs(pickup.lng - dropoff.lng) * 1.8 + 0.01 }}>
        <Marker coordinate={{ latitude: pickup.lat, longitude: pickup.lng }} pinColor={color.ink} title="Điểm đón" />
        <Marker coordinate={{ latitude: dropoff.lat, longitude: dropoff.lng }} pinColor={color.ink} title="Điểm đến" />
        <Polyline coordinates={[{ latitude: pickup.lat, longitude: pickup.lng }, { latitude: dropoff.lat, longitude: dropoff.lng }]} strokeColor={color.ink} strokeWidth={4} />
      </MapView>
      <Pressable accessibilityRole="button" accessibilityLabel="Quay lại" onPress={() => router.back()} style={{ position: "absolute", top: 56, left: 16, width: 44, height: 44, borderRadius: 22, backgroundColor: color.paper, alignItems: "center", justifyContent: "center", elevation: 3 }}>
        <Feather name="arrow-left" size={22} />
      </Pressable>
      <View style={{ flex: 1, marginTop: -16, borderTopLeftRadius: 16, borderTopRightRadius: 16, backgroundColor: color.paper, padding: 20, gap: 14 }}>
        <Text style={[type.title, { textAlign: "center" }]}>Chọn dịch vụ</Text>
        <View style={{ borderWidth: 2, borderColor: color.ink, borderRadius: 12, padding: 14, flexDirection: "row", alignItems: "center", gap: 14 }}>
          <View style={{ width: 42, height: 42, borderRadius: 21, backgroundColor: color.ink, alignItems: "center", justifyContent: "center" }}><Feather name="truck" size={20} color={color.paper} /></View>
          <View style={{ flex: 1 }}>
            <Text style={{ fontFamily: font.bold, fontSize: 19 }}>GoAn Lái hộ</Text>
            <Text style={type.caption}>{est ? `${formatKm(est.distance_km)}, về tới nơi khoảng ${eta}` : "Đang tính giá…"}</Text>
          </View>
          <Text style={type.money}>{est ? formatVnd(est.breakdown.final_fare) : ""}</Text>
        </View>
        {est ? <P muted>{TIME_BAND_LABEL[est.time_band]}. Cước cuối tính theo quãng đường và thời gian thực tế từ GPS.</P> : null}
        <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }} onPress={() => setOpen(!open)} style={s.row}>
          <Text style={[type.bodyStrong, { flex: 1 }]}>Chi tiết giá</Text>
          <Feather name={open ? "chevron-up" : "chevron-down"} size={20} />
        </Pressable>
        {open && est ? <FareBreakdownView fare={est.breakdown} footnote="Nếu tài xế nhận chuyến ở xa hơn 5 km, cộng 20.000đ phụ thu đón xa, trả toàn bộ cho tài xế." /> : null}
        {!vehicle ? <Note tone="warning">Thêm xe của bạn trước khi đặt để tài xế tìm đúng xe.</Note> : null}
        {error ? <Note tone="danger">{error}</Note> : null}
        <View style={{ marginTop: "auto", gap: 8 }}>
          <P muted>GoAn không nhận tiền mặt. Cước được trừ vào phương thức đã liên kết khi chuyến kết thúc.</P>
          <Button title={vehicle ? "Đặt GoAn Lái hộ" : "Thêm xe của bạn"} onPress={book} loading={booking} disabled={!est} />
        </View>
      </View>
    </View>
  );
}
