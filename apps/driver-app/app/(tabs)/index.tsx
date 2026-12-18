import * as Location from "expo-location";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Modal, Pressable, Text, View } from "react-native";
import MapView, { Circle, Marker } from "react-native-maps";
import QRCode from "react-native-qrcode-svg";
import { SafeAreaView } from "react-native-safe-area-context";
import { Button, DEMO, DRIVER_DEMO_START, MAP_PROVIDER, Tag, tap, MAP_STYLE, Note, P, color, font, formatKm, formatVnd, haversineKm, sendRealtime, type, type DriverProfile, type GoOnlineResponse, type HeatmapZone, type Trip, tr, Icon } from "@goan/mobile";
import { api } from "@/api";
import { primeOfferAlerts, startOfferAlert, stopOfferAlert } from "@/alert";
import { declinedOffers, OFFER_TTL_MS, useShift } from "@/shift";

interface HomeMode { home_lat: number | null; home_lng: number | null; home_address: string | null; radius_km: number | null; uses_left: number }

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
  const [home, setHome] = useState<HomeMode | null>(null);
  const slide = useRef(new Animated.Value(0)).current;

  const refresh = useCallback(async () => {
    try {
      let p = await api.get<DriverProfile>("/drivers/me");
      if (p.online_status === "offline") setQr(null);
      // Mở lại app khi đang online: mã QR chỉ trả về lúc bật nhận chuyến, nên bật lại để lấy mã mới.
      if (p.online_status === "online" && !useShift.getState().qrToken) {
        const pos = DEMO ? DRIVER_DEMO_START : await Location.getLastKnownPositionAsync().then((l) => l && { lat: l.coords.latitude, lng: l.coords.longitude }).catch(() => null);
        if (pos) {
          const r = await api.post<GoOnlineResponse>("/drivers/me/online", { lat: pos.lat, lng: pos.lng });
          setQr(r.qr_token);
          p = await api.get<DriverProfile>("/drivers/me");
        }
      }
      setProfile(p);
    } catch (e) {
      setError((e as Error).message);
    }
    api.get<HeatmapZone[]>("/matching/heatmap").then(setZones).catch(() => undefined);
    api.get<HomeMode>("/drivers/me/home-mode").then(setHome).catch(() => undefined);
  }, [setQr]);

  useFocusEffect(useCallback(() => { refresh(); }, [refresh]));

  const online = profile?.online_status === "online" || profile?.online_status === "on_trip";

  useEffect(() => {
    let sub: Location.LocationSubscription | null = null;
    if (DEMO) {
      // Demo: đứng chờ ở Công viên APEC, Đà Nẵng; vẫn gửi vị trí định kỳ để matching thấy mình.
      setHere({ lat: DRIVER_DEMO_START.lat, lng: DRIVER_DEMO_START.lng });
      // Chỉ "đứng chờ" ở điểm xuất phát khi đang rảnh; đang chạy chuyến thì màn chuyến tự gửi vị trí.
      if (profile?.online_status !== "online") return;
      const post = () => api.post("/drivers/me/location", { lat: DRIVER_DEMO_START.lat, lng: DRIVER_DEMO_START.lng }).catch(() => undefined);
      post();
      const t = setInterval(post, 10_000);
      return () => clearInterval(t);
    }
    (async () => {
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.status !== "granted") return setError(tr("Cần quyền vị trí để nhận chuyến gần bạn."));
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
  }, [online, profile?.online_status]);

  // Chuông + rung lặp lại đến khi tài xế nhận, bỏ qua hoặc lời mời hết hạn.
  useEffect(() => {
    if (!offer) return stopOfferAlert();
    startOfferAlert(tr("Đón: {0} → {1}", offer.pickup.address ?? tr("điểm đón"), offer.dropoff.address ?? tr("điểm đến")));
    return stopOfferAlert;
  }, [offer?.trip_id]);

  // Thẻ cuốc mới trượt lên có lò xo; máy bật Giảm chuyển động thì hiện ngay.
  useEffect(() => {
    if (!offer) return slide.setValue(0);
    AccessibilityInfo.isReduceMotionEnabled().then((reduce) =>
      reduce ? slide.setValue(1) : Animated.spring(slide, { toValue: 1, useNativeDriver: true, speed: 14, bounciness: 6 }).start(),
    );
  }, [offer?.trip_id, slide]);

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
    primeOfferAlerts();
    if (!here) return setError(tr("Đang lấy vị trí của bạn, thử lại sau vài giây."));
    setBusy(true);
    setError(null);
    try {
      const r = await api.post<GoOnlineResponse>("/drivers/me/online", here);
      setQr(r.qr_token);
      await refresh();
    } catch (e) {
      const msg = (e as Error).message;
      setError(msg.includes("eKYC") || msg.includes("duyệt") ? tr("Tài khoản chưa kích hoạt. Hoàn tất đăng ký trước khi nhận chuyến.") : msg);
      if (msg.includes("eKYC") || msg.includes("duyệt")) router.push("/onboarding");
      else if (msg.includes("hợp đồng")) router.push("/contract");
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
    if (offer) {
      declinedOffers.add(offer.trip_id);
      sendRealtime({ type: "trip_offer_response", trip_id: offer.trip_id, accept: false });
    }
    setOffer(null);
  }

  const toPickup = offer && here ? haversineKm(here, offer.pickup) : null;
  const towardsHome = !!(offer && home?.radius_km && home.home_lat != null && offer.dropoff.lat != null && haversineKm({ lat: home.home_lat, lng: home.home_lng! }, { lat: offer.dropoff.lat, lng: offer.dropoff.lng! }) <= home.radius_km);
  const region = here ? { latitude: here.lat, longitude: here.lng, latitudeDelta: 0.045, longitudeDelta: 0.045 } : undefined;
  const onTrip = profile?.online_status === "on_trip";
  const pill = { minHeight: 40, paddingHorizontal: 14, borderRadius: 20, backgroundColor: color.paper, flexDirection: "row" as const, alignItems: "center" as const, gap: 8, elevation: 4, shadowColor: "#000", shadowOpacity: 0.12, shadowRadius: 8, shadowOffset: { width: 0, height: 2 } };

  return (
    <View style={{ flex: 1, backgroundColor: color.canvas }}>
      <MapView provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ position: "absolute", top: 0, left: 0, right: 0, bottom: 0 }} region={region} showsUserLocation>
        {zones.map((z) => (
          <Circle key={z.id} center={{ latitude: z.lat, longitude: z.lng }} radius={z.radius_m} fillColor="rgba(39,162,67,0.12)" strokeColor="rgba(27,138,62,0.5)" />
        ))}
        {zones.map((z) => <Marker key={`l${z.id}`} pinColor={color.greenDeep} coordinate={{ latitude: z.lat, longitude: z.lng }} title={z.name} description={z.is_new_zone ? tr("Vùng mới, có trợ cấp đón xa") : tr("Nhiều khách")} />)}
        {home?.home_lat != null && home.radius_km ? <Circle center={{ latitude: home.home_lat, longitude: home.home_lng! }} radius={home.radius_km * 1000} fillColor="rgba(11,54,99,0.08)" strokeColor="rgba(11,54,99,0.45)" /> : null}
        {here ? <Marker coordinate={{ latitude: here.lat, longitude: here.lng }} title={tr("Bạn")}><View style={{ width: 24, height: 24, borderRadius: 12, backgroundColor: color.green, borderWidth: 4, borderColor: color.paper }} /></Marker> : null}
      </MapView>

      <SafeAreaView edges={["top"]} style={{ paddingHorizontal: 16, paddingTop: 8, flexDirection: "row", gap: 8 }}>
        <View style={pill}>
          <View style={{ width: 9, height: 9, borderRadius: 5, backgroundColor: onTrip ? color.ink : online ? color.green : color.disabled }} />
          <Text style={{ fontFamily: font.semibold, fontSize: 14, color: color.text }}>{onTrip ? tr("Đang có chuyến") : online ? tr("Đang trực tuyến") : tr("Đang nghỉ")}</Text>
        </View>
        <View style={{ flex: 1 }} />
        <Pressable accessibilityRole="button" onPress={() => router.push("/home-mode")} style={[pill, home?.radius_km ? { backgroundColor: color.ink } : null]}>
          <Icon name="home" size={15} color={home?.radius_km ? color.onInk : color.text} mono />
          <Text style={{ fontFamily: font.semibold, fontSize: 14, color: home?.radius_km ? color.onInk : color.text }}>{home?.radius_km ? tr("Về nhà · {0} km", home.radius_km) : tr("Về nhà")}</Text>
        </Pressable>
      </SafeAreaView>

      <View style={{ position: "absolute", left: 0, right: 0, bottom: 0, backgroundColor: color.paper, borderTopLeftRadius: 18, borderTopRightRadius: 18, padding: 16, paddingBottom: 20, gap: 14, elevation: 8, shadowColor: "#000", shadowOpacity: 0.1, shadowRadius: 16, shadowOffset: { width: 0, height: -4 } }}>
        {online && qrToken ? (
          <Pressable accessibilityRole="button" accessibilityLabel={tr("Phóng to mã QR")} onPress={() => setQrOpen(true)} style={{ flexDirection: "row", gap: 14, alignItems: "center" }}>
            <QRCode value={qrToken} size={72} />
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={type.title}>{onTrip ? tr("Bạn đang có chuyến") : tr("Đang chờ cuốc gần bạn")}</Text>
              <Text style={type.caption}>{tr("Mã QR phiên này · chạm để phóng to cho khách quét")}</Text>
            </View>
          </Pressable>
        ) : (
          <View style={{ gap: 4 }}>
            <Text style={type.display}>{tr("Sẵn sàng nhận chuyến?")}</Text>
            <Text style={type.caption}>{tr("Khách gần bạn gửi lời mời, bạn có 20 giây để nhận.")}</Text>
          </View>
        )}
        {profile ? (
          <View style={{ flexDirection: "row", gap: 8 }}>
            {[[tr("Đánh giá"), Number(profile.rating_avg).toFixed(1).replace(".", ",")], [tr("Tổng chuyến"), String(profile.total_trips)], [tr("Ký quỹ"), formatVnd(profile.escrow_balance)]].map(([k, v]) => (
              <View key={k} style={{ flex: 1, backgroundColor: color.fog, borderRadius: 12, padding: 10 }}>
                <Text style={type.caption}>{k}</Text>
                <Text style={{ fontFamily: font.bold, fontSize: 17, color: color.text }}>{v}</Text>
              </View>
            ))}
          </View>
        ) : null}
        {profile && profile.fraud_strikes > 0 ? <Note tone="warning">{tr("Bạn có")} {profile.fraud_strikes}{tr("/3 lần vi phạm đã xác nhận. Đủ 3 lần tài khoản sẽ bị khoá.")}</Note> : null}
        {error ? <Note tone="danger">{error}</Note> : null}
        {onTrip ? null : online ? <Button variant="secondary" title={tr("Tắt nhận chuyến")} loading={busy} onPress={goOffline} /> : <Button variant="go" title={tr("Bật nhận chuyến")} loading={busy} onPress={goOnline} />}
      </View>

      {offer ? (
        <View style={{ position: "absolute", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: "rgba(0,0,0,.25)", justifyContent: "flex-end" }}>
          <Animated.View accessibilityViewIsModal style={{ transform: [{ translateY: slide.interpolate({ inputRange: [0, 1], outputRange: [420, 0] }) }], backgroundColor: color.paper, borderTopLeftRadius: 18, borderTopRightRadius: 18, overflow: "hidden" }}>
            <View style={{ height: 4, backgroundColor: color.greenSoft }}><View style={{ height: 4, width: `${(left / 20) * 100}%`, backgroundColor: left <= 5 ? color.danger : color.green }} /></View>
            <View style={{ padding: 16, paddingBottom: 30, gap: 14 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                <Tag tone="navy">{tr("GoAn Lái hộ")}</Tag>
                {towardsHome ? <Tag tone="green">{tr("Về hướng nhà bạn")}</Tag> : null}
                <View style={{ flex: 1 }} />
                <Text style={type.caption}>{tr("Tiền mặt")}</Text>
              </View>
              <View style={{ flexDirection: "row", alignItems: "flex-end", justifyContent: "space-between" }}>
                <View><Text style={type.caption}>{tr("Cước khoảng")}</Text><Text style={type.big}>{formatVnd(offer.estimated_fare)}</Text></View>
                <Text style={[type.caption, { textAlign: "right" }]}>{tr("Đón cách bạn")}{"\n"}<Text style={{ fontFamily: font.bold, fontSize: 15, color: color.text }}>{toPickup != null ? formatKm(toPickup) : "—"}</Text></Text>
              </View>
              <View style={{ flexDirection: "row", gap: 12, padding: 12, borderRadius: 12, backgroundColor: color.fog }}>
                <View style={{ alignItems: "center", paddingTop: 5 }}>
                  <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: color.ink }} />
                  <View style={{ width: 2, flex: 1, backgroundColor: color.border, marginVertical: 3 }} />
                  <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: color.green }} />
                </View>
                <View style={{ flex: 1, gap: 10 }}>
                  <Text numberOfLines={2} style={type.bodyStrong}>{offer.pickup.address ?? tr("Điểm đón")}</Text>
                  <Text numberOfLines={2} style={type.bodyStrong}>{offer.dropoff.address ?? tr("Điểm đến")}</Text>
                </View>
              </View>
              {offer.vehicle_model ? (
                <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
                  <Icon name="car" size={20} color={color.muted} />
                  <Text style={type.bodyStrong}>{offer.vehicle_model}</Text>
                  <Text style={type.caption}>{offer.vehicle_gearbox === "manual" ? tr("Số sàn") : tr("Số tự động")}</Text>
                </View>
              ) : null}
              {toPickup != null && toPickup > 5 ? <Note>{tr("Bạn ở xa hơn 5 km nên được cộng 20.000đ phụ thu đón xa, nhận 100%.")}</Note> : null}
              <View style={{ flexDirection: "row", gap: 10 }}>
                <View style={{ width: 100 }}><Button variant="secondary" title={tr("Bỏ qua")} onPress={decline} /></View>
                <View style={{ flex: 1 }}><Button variant="go" title={tr("Nhận chuyến · {0}s", left)} onPress={() => { tap("success"); accept(); }} /></View>
              </View>
            </View>
          </Animated.View>
        </View>
      ) : null}

      <Modal visible={qrOpen} animationType="fade" onRequestClose={() => setQrOpen(false)}>
        <SafeAreaView style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: 20, padding: 24 }}>
          {qrToken ? <QRCode value={qrToken} size={260} /> : null}
          <Text selectable style={{ fontFamily: font.bold, fontSize: 18, letterSpacing: 0.8, textAlign: "center", color: color.ink }}>{qrToken?.slice(0, 16)}{"\n"}{qrToken?.slice(16)}</Text>
          <P muted>{tr("Đưa khách quét khi đã gặp khách và nhận chìa khoá. Không chụp hay gửi mã cho người khác.")}</P>
          <Pressable accessibilityRole="button" onPress={() => setQrOpen(false)} style={{ minHeight: 48, paddingHorizontal: 24, borderRadius: 24, backgroundColor: color.field, justifyContent: "center" }}>
            <Icon name="x" size={22} />
          </Pressable>
        </SafeAreaView>
      </Modal>
    </View>
  );
}
