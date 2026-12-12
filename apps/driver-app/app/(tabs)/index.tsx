import { Feather } from "@expo/vector-icons";
import * as Location from "expo-location";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Modal, Pressable, Text, View } from "react-native";
import MapView, { Circle, Marker } from "react-native-maps";
import QRCode from "react-native-qrcode-svg";
import { SafeAreaView } from "react-native-safe-area-context";
import { Button, H1, MAP_PROVIDER, MAP_STYLE, Note, P, color, font, formatKm, formatVnd, haversineKm, sendRealtime, type, type DriverProfile, type GoOnlineResponse, type HeatmapZone, type Trip } from "@goan/mobile";
import { api } from "@/api";
import { OFFER_TTL_MS, useShift } from "@/shift";

/**
 * Ca làm: bật/tắt nhận chuyến, mã QR của phiên, bản đồ nhiệt gợi ý chỗ trực, và lời mời chuyến.
 * Vị trí gửi 10 giây một lần khi chờ chuyến (đủ cho matching, đỡ tốn pin) — trong chuyến thì
 * task GPS nền gửi 3 giây một lần.
 */
export default function Shift() {
  const router = useRouter();
  const { qrToken, offer, setQr, setOffer } = useShift();
  const [profile, setProfile] = useState<DriverProfile | null>(null);
  const [zones, setZones] = useState<HeatmapZone[]>([]);
  const [here, setHere] = useState<{ lat: number; lng: number } | null>(null);
  const [left, setLeft] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [qrOpen, setQrOpen] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const p = await api.get<DriverProfile>("/drivers/me");
      setProfile(p);
      if (p.online_status === "offline") setQr(null);
    } catch (e) {
      setError((e as Error).message);
    }
    api.get<HeatmapZone[]>("/matching/heatmap").then(setZones).catch(() => undefined);
  }, [setQr]);

  useFocusEffect(useCallback(() => { refresh(); }, [refresh]));

  const online = profile?.online_status === "online" || profile?.online_status === "on_trip";

  useEffect(() => {
    let sub: Location.LocationSubscription | null = null;
    (async () => {
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.status !== "granted") return setError("Cần quyền vị trí để nhận chuyến gần bạn.");
      sub = await Location.watchPositionAsync({ accuracy: Location.Accuracy.Balanced, timeInterval: 10_000, distanceInterval: 30 }, (pos) => {
        const p = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        setHere(p);
        if (online) {
          api.post("/drivers/me/location", p).catch(() => undefined);
          sendRealtime({ type: "location_update", ...p });
        }
      });
    })();
    return () => sub?.remove();
  }, [online]);

  useEffect(() => {
    if (!offer) return;
    const t = setInterval(() => {
      const ms = OFFER_TTL_MS - (Date.now() - offer.received_at);
      setLeft(Math.max(0, Math.ceil(ms / 1000)));
      if (ms <= 0) setOffer(null);
    }, 250);
    return () => clearInterval(t);
  }, [offer, setOffer]);

  async function goOnline() {
    if (!here) return setError("Đang lấy vị trí của bạn, thử lại sau vài giây.");
    setBusy(true);
    setError(null);
    try {
      const r = await api.post<GoOnlineResponse>("/drivers/me/online", here);
      setQr(r.qr_token);
      await refresh();
    } catch (e) {
      const msg = (e as Error).message;
      setError(msg.includes("eKYC") ? "Hoàn tất xác minh danh tính trước khi nhận chuyến." : msg);
      if (msg.includes("eKYC")) router.push("/onboarding");
    } finally {
      setBusy(false);
    }
  }

  async function goOffline() {
    setBusy(true);
    try {
      await api.post("/drivers/me/offline");
      setQr(null);
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function accept() {
    if (!offer) return;
    const id = offer.trip_id;
    setOffer(null);
    try {
      const t = await api.post<Trip>(`/matching/trips/${id}/accept`);
      router.push(`/trip/${t.id}`);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  function decline() {
    if (offer) sendRealtime({ type: "trip_offer_response", trip_id: offer.trip_id, accept: false });
    setOffer(null);
  }

  const toPickup = offer && here ? haversineKm(here, offer.pickup) : null;
  const region = here ? { latitude: here.lat, longitude: here.lng, latitudeDelta: 0.08, longitudeDelta: 0.08 } : undefined;

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.paper }} edges={["top"]}>
      <MapView provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ height: "40%" }} region={region} showsUserLocation>
        {zones.map((z) => (
          <Circle key={z.id} center={{ latitude: z.lat, longitude: z.lng }} radius={z.radius_m} fillColor="rgba(0,0,0,0.12)" strokeColor="rgba(0,0,0,0.3)" />
        ))}
        {zones.map((z) => <Marker key={`l${z.id}`} coordinate={{ latitude: z.lat, longitude: z.lng }} title={z.name} description={z.is_new_zone ? "Vùng mới, có trợ cấp đón xa" : "Nhiều khách"} />)}
      </MapView>
      <View style={{ position: "absolute", top: 60, left: 16, flexDirection: "row", gap: 8 }}>
        <View style={{ minHeight: 42, paddingHorizontal: 16, borderRadius: 21, backgroundColor: online ? color.ink : color.paper, flexDirection: "row", alignItems: "center", gap: 8, elevation: 3 }}>
          {online ? <View style={{ width: 9, height: 9, borderRadius: 5, backgroundColor: color.positive }} /> : null}
          <Text style={{ fontFamily: font.semibold, fontSize: 15, color: online ? color.paper : color.ink }}>{profile?.online_status === "on_trip" ? "Đang có chuyến" : online ? "Đang nhận chuyến" : "Đang nghỉ"}</Text>
        </View>
      </View>
      <View style={{ flex: 1, marginTop: -16, borderTopLeftRadius: 16, borderTopRightRadius: 16, backgroundColor: color.paper, padding: 20, gap: 16 }}>
        {online && qrToken ? (
          <Pressable accessibilityRole="button" accessibilityLabel="Phóng to mã QR" onPress={() => setQrOpen(true)} style={{ flexDirection: "row", gap: 16, alignItems: "center" }}>
            <QRCode value={qrToken} size={96} />
            <View style={{ flex: 1, gap: 4 }}>
              <Text style={type.title}>Mã QR phiên này</Text>
              <Text style={{ fontFamily: font.bold, fontSize: 18, letterSpacing: 1.5 }}>{qrToken}</Text>
              <P muted>Khách quét mã này để bắt đầu chuyến. Mã đổi mỗi lần bạn bật nhận chuyến.</P>
            </View>
          </Pressable>
        ) : (
          <View style={{ gap: 6 }}>
            <H1>{online ? "Đang chờ chuyến" : "Sẵn sàng nhận chuyến?"}</H1>
            <P muted>Khách gần bạn gửi lời mời, bạn có 20 giây để nhận.</P>
          </View>
        )}
        {profile ? (
          <View style={{ flexDirection: "row", gap: 8 }}>
            {[["Đánh giá", Number(profile.rating_avg).toFixed(1).replace(".", ",")], ["Tổng chuyến", String(profile.total_trips)], ["Ký quỹ", formatVnd(profile.escrow_balance)]].map(([k, v]) => (
              <View key={k} style={{ flex: 1, backgroundColor: color.fog, borderRadius: 12, padding: 12 }}>
                <Text style={type.caption}>{k}</Text>
                <Text style={{ fontFamily: font.bold, fontSize: 19 }}>{v}</Text>
              </View>
            ))}
          </View>
        ) : null}
        {profile && profile.fraud_strikes > 0 ? <Note tone="warning">Bạn có {profile.fraud_strikes}/3 lần vi phạm đã xác nhận. Đủ 3 lần tài khoản sẽ bị khoá.</Note> : null}
        {error ? <Note tone="danger">{error}</Note> : null}
        <View style={{ marginTop: "auto" }}>
          {profile?.online_status === "on_trip" ? null : online ? <Button variant="secondary" title="Tắt nhận chuyến" loading={busy} onPress={goOffline} /> : <Button title="Bật nhận chuyến" loading={busy} onPress={goOnline} />}
        </View>
      </View>

      <Modal visible={!!offer} transparent animationType="slide" onRequestClose={decline}>
        <View style={{ flex: 1, backgroundColor: "rgba(0,0,0,.45)", justifyContent: "flex-end" }}>
          <View accessibilityViewIsModal style={{ backgroundColor: color.paper, borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 20, gap: 14 }}>
            <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
              <H1>Chuyến mới</H1>
              <Text accessibilityLiveRegion="polite" style={{ fontFamily: font.bold, fontSize: 20, color: left <= 5 ? color.danger : color.ink }}>{left} giây</Text>
            </View>
            <View style={{ height: 4, backgroundColor: color.field, borderRadius: 2 }}><View style={{ height: 4, width: `${(left / 20) * 100}%`, backgroundColor: color.ink, borderRadius: 2 }} /></View>
            <View style={{ gap: 4 }}>
              <Text style={type.caption}>Đón</Text><Text style={type.bodyStrong}>{offer?.pickup.address ?? "Điểm đón"}</Text>
              <Text style={[type.caption, { marginTop: 6 }]}>Đến</Text><Text style={type.bodyStrong}>{offer?.dropoff.address ?? "Điểm đến"}</Text>
            </View>
            <View style={{ flexDirection: "row", gap: 8 }}>
              <View style={{ flex: 1, backgroundColor: color.fog, borderRadius: 12, padding: 12 }}><Text style={type.caption}>Tới điểm đón</Text><Text style={{ fontFamily: font.bold, fontSize: 19 }}>{toPickup != null ? formatKm(toPickup) : "—"}</Text></View>
              <View style={{ flex: 1, backgroundColor: color.fog, borderRadius: 12, padding: 12 }}><Text style={type.caption}>Cước ước tính</Text><Text style={{ fontFamily: font.bold, fontSize: 19 }}>{formatVnd(offer?.estimated_fare)}</Text></View>
            </View>
            {toPickup != null && toPickup > 5 ? <Note>Bạn ở xa hơn 5 km nên được cộng 20.000đ phụ thu đón xa, nhận 100%.</Note> : null}
            <View style={{ flexDirection: "row", gap: 8 }}>
              <View style={{ flex: 1 }}><Button variant="secondary" title="Bỏ qua" onPress={decline} /></View>
              <View style={{ flex: 1 }}><Button title="Nhận chuyến" onPress={accept} /></View>
            </View>
          </View>
        </View>
      </Modal>

      <Modal visible={qrOpen} animationType="fade" onRequestClose={() => setQrOpen(false)}>
        <SafeAreaView style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: 20, padding: 24 }}>
          {qrToken ? <QRCode value={qrToken} size={260} /> : null}
          <Text style={{ fontFamily: font.bold, fontSize: 24, letterSpacing: 2 }}>{qrToken}</Text>
          <P muted>Đưa khách quét khi đã gặp khách và nhận chìa khoá. Không chụp hay gửi mã cho người khác.</P>
          <Pressable accessibilityRole="button" onPress={() => setQrOpen(false)} style={{ minHeight: 48, paddingHorizontal: 24, borderRadius: 24, backgroundColor: color.field, justifyContent: "center" }}>
            <Feather name="x" size={22} />
          </Pressable>
        </SafeAreaView>
      </Modal>
    </SafeAreaView>
  );
}
