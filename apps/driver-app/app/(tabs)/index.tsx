import * as Location from "expo-location";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, AppState, Easing, Modal, Pressable, Text, View } from "react-native";
import { Circle } from "react-native-maps";
import QRCode from "react-native-qrcode-svg";
import { SafeAreaView } from "react-native-safe-area-context";
import { atErrand, headingTo, useRealtime, isErrand, serviceName, WeatherStrip, useSky, ApiError, Button, DEMO, DRIVER_DEMO_START, MAP_PROVIDER, Tag, tap, MAP_STYLE, GoMap, MeMarker, ZoneMarker, RoutePreview, around, fetchRouteInfo, type RouteInfo, Note, P, color, font, formatKm, formatVnd, haversineKm, type, type DriverProfile, type GoOnlineResponse, type HeatmapZone, type PickupRange, useWeatherAt, type Trip, tr, Icon, elevation, StopDot } from "@goan/mobile";
import { api } from "@/api";
import { primeOfferAlerts, startOfferAlert, stopOfferAlert } from "@/alert";
import { declinedOffers, OFFER_TTL_MS, useShift, type Offer } from "@/shift";

/** Nơi cần tới trong lời mời: gara nếu là đưa xe đi việc, không thì điểm đến của khách. */
const offerPlace = (o: Offer) => o.stop ?? (o.dropoff.lat != null && o.dropoff.lng != null ? o.dropoff : null);

interface HomeMode { home_lat: number | null; home_lng: number | null; home_address: string | null; radius_km: number | null; uses_left: number }

/** Mở app mà đang có chuyến thì vào thẳng chuyến, đúng một lần: tài xế bấm lùi ra xem ca làm thì để yên. */
let reopened = false;
/** Lỡ tin nhắn gọi selfie (mất sóng, app đang tắt) thì mở màn chụp, một lần cho mỗi lượt gọi. */
let selfieOpened = false;

/** Việc đang làm của chuyến, nói bằng một câu ngắn trên thẻ mở lại chuyến. */
function tripNow(t: Trip): { title: string; place: string | null } {
  if (t.status === "matched" || t.status === "driver_arriving") return { title: t.driver_arrived_at ? tr("Đang chờ khách ở điểm đón") : tr("Đang tới đón khách"), place: t.pickup_address };
  if (!isErrand(t)) return { title: tr("Đang đưa khách về"), place: t.dropoff_address };
  if (atErrand(t)) return { title: tr("Đang chờ {0}", serviceName(t).toLowerCase()), place: t.stop_address ?? null };
  return t.errand_arrived_at ? { title: tr("Đang đưa xe về trả khách"), place: t.pickup_address } : { title: tr("Đang đưa xe đi {0}", serviceName(t).toLowerCase()), place: t.stop_address ?? null };
}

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
  const [range, setRange] = useState<PickupRange | null>(null);
  const [picking, setPicking] = useState(false);
  const [trip, setTrip] = useState<Trip | null>(null);
  useWeatherAt(api, here);
  const sky = useSky();
  const slide = useRef(new Animated.Value(0)).current;

  const refresh = useCallback(async () => {
    try {
      let p = await api.get<DriverProfile>("/drivers/me");
      if (p.online_status === "offline") setQr(null);
      // Mở lại app khi đang online: mã QR chỉ trả về lúc bật nhận chuyến, nên bật lại để lấy mã mới.
      if (p.online_status === "online" && !p.selfie_required && !useShift.getState().qrToken) {
        const pos = DEMO ? DRIVER_DEMO_START : await Location.getLastKnownPositionAsync().then((l) => l && { lat: l.coords.latitude, lng: l.coords.longitude }).catch(() => null);
        if (pos) {
          const r = await api.post<GoOnlineResponse>("/drivers/me/online", { lat: pos.lat, lng: pos.lng });
          setQr(r.qr_token);
          p = await api.get<DriverProfile>("/drivers/me");
        }
      }
      setProfile(p);
      if (!p.selfie_required) selfieOpened = false;
      else if (p.online_status === "online" && !selfieOpened) { selfieOpened = true; router.navigate("/selfie"); }
      const running = p.online_status === "on_trip" ? await api.get<Trip | null>("/trips/driving") : null;
      setTrip(running);
      if (running && !reopened) router.push(`/trip/${running.id}`);
      reopened = true;
    } catch (e) {
      setError((e as Error).message);
    }
    api.get<HeatmapZone[]>("/matching/heatmap").then(setZones).catch(() => undefined);
    api.get<HomeMode>("/drivers/me/home-mode").then(setHome).catch(() => undefined);
    api.get<PickupRange>("/drivers/me/pickup-range").then(setRange).catch(() => undefined);
  }, [setQr, router]);

  // Quay lại từ nền không tính là "focus": phải tự hỏi lại, không thì màn này giữ mãi trạng thái cũ.
  useFocusEffect(useCallback(() => {
    refresh();
    const sub = AppState.addEventListener("change", (s) => { if (s === "active") refresh(); });
    return () => sub.remove();
  }, [refresh]));
  useRealtime((m) => { if (m.trip_id && m.type !== "trip_offer" && m.type !== "driver_location") refresh(); });

  const online = profile?.online_status === "online" || profile?.online_status === "on_trip";

  useEffect(() => {
    let sub: Location.LocationSubscription | null = null;
    let last: { lat: number; lng: number } | null = null;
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
      sub = await Location.watchPositionAsync({ accuracy: Location.Accuracy.High, timeInterval: 8_000, distanceInterval: 20 }, (pos) => {
        const p = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        setHere(p);
        last = p;
        if (online) api.post("/drivers/me/location", p).catch(() => undefined);
      });
    })();
    // Đứng yên chờ cuốc thì GPS không báo điểm mới. Vẫn phải gửi nhịp đều, không thì máy chủ
    // tưởng app đã tắt và tự ngừng gửi lời mời.
    const beat = setInterval(() => { if (online && last) api.post("/drivers/me/location", last).catch(() => undefined); }, 45_000);
    return () => { clearInterval(beat); sub?.remove(); };
  }, [online, profile?.online_status]);

  // Chuông + rung lặp lại đến khi tài xế nhận, bỏ qua hoặc lời mời hết hạn.
  useEffect(() => {
    if (!offer) return stopOfferAlert();
    startOfferAlert(tr("Đón: {0} → {1}", offer.pickup.address ?? tr("điểm đón"), offerPlace(offer)?.address ?? tr("điểm đến")));
    return stopOfferAlert;
  }, [offer?.trip_id]);

  // Thẻ cuốc mới trượt lên một nhịp, không nảy; máy bật Giảm chuyển động thì hiện ngay.
  useEffect(() => {
    if (!offer) return slide.setValue(0);
    AccessibilityInfo.isReduceMotionEnabled().then((reduce) =>
      reduce ? slide.setValue(1) : Animated.timing(slide, { toValue: 1, duration: 260, easing: Easing.out(Easing.cubic), useNativeDriver: true }).start(),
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
      if (e instanceof ApiError && e.code === "selfie_required") return router.navigate("/selfie");
      const msg = (e as Error).message;
      setError(msg.includes("eKYC") || msg.includes("duyệt") ? tr("Tài khoản chưa kích hoạt. Hoàn tất đăng ký trước khi nhận chuyến.") : msg);
      if (msg.includes("eKYC") || msg.includes("duyệt")) router.push("/onboarding");
      else if (msg.includes("hợp đồng")) router.push("/contract");
    } finally {
      setBusy(false);
    }
  }

  /** Chọn là lưu ngay; máy chủ từ chối thì trả về mức cũ. */
  async function pickRange(km: number) {
    if (!range || km === range.radius_km) return;
    const before = range;
    tap();
    setError(null);
    setRange({ ...range, radius_km: km });
    try {
      setRange(await api.put<PickupRange>("/drivers/me/pickup-range", { radius_km: km }));
    } catch (e) {
      setRange(before);
      setError((e as Error).message);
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
    setError(null);
    declinedOffers.add(id); // vòng hỏi lời mời không được bật lại đúng chuyến này trong lúc đang nhận
    const take = () => api.post<Trip>(`/matching/trips/${id}/accept`);
    try {
      // Mất sóng một nhịp: máy chủ có thể đã nhận rồi. Gửi lại thì vẫn ra đúng chuyến đó.
      const t = await take().catch((e) => { if (e instanceof ApiError && e.status === 0) return new Promise<Trip>((ok, no) => setTimeout(() => take().then(ok, no), 1500)); throw e; });
      router.push(`/trip/${t.id}`);
    } catch (e) {
      if (e instanceof ApiError && e.status === 0) declinedOffers.delete(id);
      await refresh();
      setError((e as Error).message);
    }
  }

  function decline() {
    if (offer) {
      declinedOffers.add(offer.trip_id);
      // Báo máy chủ để mời ngay người kế tiếp, khách khỏi chờ hết 20 giây.
      api.post(`/matching/trips/${offer.trip_id}/decline`).catch(() => undefined);
    }
    setOffer(null);
  }

  // Đường tới điểm đón của lời mời: tài xế cần biết mất mấy phút, không phải mấy km chim bay.
  const [way, setWay] = useState<RouteInfo | null>(null);
  useEffect(() => {
    setWay(null);
    if (!offer || !here) return;
    let alive = true;
    fetchRouteInfo(here, offer.pickup).then((r) => { if (alive) setWay(r); });
    return () => { alive = false; };
  }, [offer?.trip_id]); // eslint-disable-line react-hooks/exhaustive-deps
  const toPickup = offer && here ? way?.km ?? haversineKm(here, offer.pickup) : null;
  const towardsHome = !!(offer && home?.radius_km && home.home_lat != null && offer.dropoff.lat != null && haversineKm({ lat: home.home_lat, lng: home.home_lng! }, { lat: offer.dropoff.lat, lng: offer.dropoff.lng! }) <= home.radius_km);
  const [again, setAgain] = useState(0);
  const onTrip = profile?.online_status === "on_trip";
  const pill = { minHeight: 42, paddingHorizontal: 15, borderRadius: 21, backgroundColor: color.paper, flexDirection: "row" as const, alignItems: "center" as const, gap: 8, ...elevation() };

  return (
    <View style={{ flex: 1, backgroundColor: color.canvas }}>
      {/* Thẻ ca làm che nửa dưới: chừa lề đáy để vị trí của mình nằm giữa phần bản đồ còn thấy. */}
      <GoMap provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ position: "absolute", top: 0, left: 0, right: 0, bottom: 0 }}
        fitKey={`${!!here}-${again}-${picking && range ? range.radius_km : ""}`} fitTo={here ? around(here, picking && range ? range.radius_km / 111 : 0.011) : undefined} fitPad={{ top: 110, right: 20, bottom: 330, left: 20 }}
        initialRegion={{ latitude: here?.lat ?? DRIVER_DEMO_START.lat, longitude: here?.lng ?? DRIVER_DEMO_START.lng, latitudeDelta: 0.045, longitudeDelta: 0.045 }}>
        {zones.map((z) => (
          <Circle key={z.id} center={{ latitude: z.lat, longitude: z.lng }} radius={z.radius_m} fillColor="rgba(249,115,22,0.13)" strokeColor="rgba(234,88,12,0.5)" />
        ))}
        {picking ? null : zones.map((z) => (
          <ZoneMarker key={`l${z.id}`} at={{ latitude: z.lat, longitude: z.lng }} name={z.name} note={z.is_new_zone ? tr("Có trợ cấp đón xa") : tr("Nhiều khách")} />
        ))}
        {home?.home_lat != null && home.radius_km ? <Circle center={{ latitude: home.home_lat, longitude: home.home_lng! }} radius={home.radius_km * 1000} fillColor="rgba(42,140,136,0.10)" strokeColor="rgba(42,140,136,0.55)" /> : null}
        {picking && here && range ? <Circle center={{ latitude: here.lat, longitude: here.lng }} radius={range.radius_km * 1000} fillColor="rgba(13,79,79,0.10)" strokeColor="rgba(13,79,79,0.8)" /> : null}
        {here ? <MeMarker at={here} active={online} /> : null}
      </GoMap>

      <SafeAreaView edges={["top"]} style={{ paddingHorizontal: 16, paddingTop: 8, flexDirection: "row", gap: 8 }}>
        <View style={pill}>
          <View style={{ width: 9, height: 9, borderRadius: 5, backgroundColor: onTrip ? color.ink : online ? color.positive : color.disabled }} />
          <Text style={{ fontFamily: font.semibold, fontSize: 14, color: color.text }}>{onTrip ? tr("Đang có chuyến") : online ? tr("Đang trực tuyến") : tr("Đang nghỉ")}</Text>
        </View>
        <View style={{ flex: 1 }} />
        <Pressable accessibilityRole="button" onPress={() => router.push("/home-mode")} style={[pill, home?.radius_km ? { backgroundColor: color.ink } : null]}>
          <Icon name="home" size={18} color={home?.radius_km ? color.onInk : color.text} />
          <Text style={{ fontFamily: font.semibold, fontSize: 14, color: home?.radius_km ? color.onInk : color.text }}>{home?.radius_km ? tr("Về nhà · {0} km", home.radius_km) : tr("Về nhà")}</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel={tr("Về vị trí của tôi")} onPress={() => { tap(); setAgain((n) => n + 1); }} style={[pill, { width: 42, paddingHorizontal: 0, justifyContent: "center" }]}>
          <Icon name="crosshair" size={18} color={color.text} />
        </Pressable>
      </SafeAreaView>
      {picking ? null : <View pointerEvents="none" style={{ paddingHorizontal: 16, paddingTop: 8 }}><WeatherStrip sky={sky} /></View>}

      <View style={{ position: "absolute", left: 12, right: 12, bottom: 32, backgroundColor: color.paper, borderRadius: 26, padding: 16, gap: 14, ...elevation() }}>
        {picking && range ? (
          <RangePicker range={range} onPick={pickRange} onDone={() => setPicking(false)} error={error} />
        ) : <>
        {onTrip ? (
          <View style={{ gap: 12 }}>
            <View style={{ flexDirection: "row", gap: 12, alignItems: "center" }}>
              <Icon name="steering" size={34} />
              <View style={{ flex: 1, gap: 2 }}>
                <Text style={type.title}>{trip ? tripNow(trip).title : tr("Bạn đang có chuyến")}</Text>
                {trip && tripNow(trip).place ? <Text numberOfLines={2} style={type.caption}>{tripNow(trip).place}</Text> : null}
              </View>
              {qrToken ? <Pressable accessibilityRole="button" accessibilityLabel={tr("Phóng to mã QR")} hitSlop={8} onPress={() => setQrOpen(true)} style={{ padding: 5, borderRadius: 10, backgroundColor: "#FFFFFF" }}><QRCode value={qrToken} size={44} /></Pressable> : null}
            </View>
            {/* Chưa tải được chuyến (mất sóng) thì nút thành thử lại, không để tài xế đứng nhìn chữ. */}
            <Button variant="go" title={trip ? tr("Mở chuyến đang chạy") : tr("Tải lại chuyến")} onPress={() => (trip ? router.push(`/trip/${trip.id}`) : refresh())} />
          </View>
        ) : online && qrToken ? (
          <Pressable accessibilityRole="button" accessibilityLabel={tr("Phóng to mã QR")} onPress={() => setQrOpen(true)} style={{ flexDirection: "row", gap: 14, alignItems: "center" }}>
            <QRCode value={qrToken} size={72} />
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={type.title}>{tr("Đang chờ cuốc gần bạn")}</Text>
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
              <View key={k} style={{ flex: 1, backgroundColor: color.canvas, borderRadius: 16, padding: 12 }}>
                <Text style={type.caption}>{k}</Text>
                <Text style={{ fontFamily: font.bold, fontSize: 17, color: color.text }}>{v}</Text>
              </View>
            ))}
          </View>
        ) : null}
        {range && !onTrip ? (
          <Pressable accessibilityRole="button" accessibilityLabel={tr("Đổi phạm vi nhận chuyến, hiện {0} km", range.radius_km)} onPress={() => { tap(); setPicking(true); }} style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", gap: 12, minHeight: 44, opacity: pressed ? 0.6 : 1 })}>
            <Icon name="range" size={24} />
            <View style={{ flex: 1 }}>
              <Text style={type.bodyStrong}>{tr("Phạm vi nhận chuyến")}</Text>
              <Text style={type.caption}>{tr("Đón khách cách bạn dưới {0} km", range.radius_km)}</Text>
            </View>
            <Text style={{ fontFamily: font.semibold, fontSize: 14, color: color.primaryDeep }}>{tr("Đổi")}</Text>
          </Pressable>
        ) : null}
        {profile && profile.fraud_strikes > 0 ? <Note tone="warning">{tr("Bạn có")} {profile.fraud_strikes}{tr("/3 lần vi phạm đã xác nhận. Đủ 3 lần tài khoản sẽ bị khoá.")}</Note> : null}
        {profile?.selfie_required && !onTrip ? (
          <View style={{ gap: 10 }}>
            <Note tone="warning">{online ? tr("Chụp selfie xác minh để không bị tắt nhận chuyến.") : tr("Chụp selfie xác minh rồi bật nhận chuyến lại.")}</Note>
            <Button variant="go" title={tr("Chụp selfie")} onPress={() => router.navigate("/selfie")} />
          </View>
        ) : null}
        {error ? <Note tone="danger">{error}</Note> : null}
        {onTrip || (profile?.selfie_required && !online) ? null : online ? <Button variant="secondary" title={tr("Tắt nhận chuyến")} loading={busy} onPress={goOffline} /> : <Button variant="go" title={tr("Bật nhận chuyến")} loading={busy} onPress={goOnline} />}
        </>}
      </View>

      {/* Lời mời nằm trong Modal để phủ lên cả thanh menu. */}
      <Modal transparent visible={!!offer} animationType="none" onRequestClose={decline}>
      {offer ? (
        <View style={{ flex: 1, backgroundColor: color.scrim, justifyContent: "flex-end" }}>
          <Animated.View accessibilityViewIsModal style={{ transform: [{ translateY: slide.interpolate({ inputRange: [0, 1], outputRange: [620, 0] }) }], backgroundColor: color.paper, borderTopLeftRadius: 28, borderTopRightRadius: 28, overflow: "hidden" }}>
            <View style={{ height: 4, backgroundColor: color.primarySoft }}><View style={{ height: 4, width: `${(left / 20) * 100}%`, backgroundColor: left <= 5 ? color.danger : color.accent }} /></View>
            <RoutePreview still work={isErrand(offer)} style={{ height: 150 }} pickup={offer.pickup} dropoff={offerPlace(offer)} car={here} pad={{ top: 56, right: 40, bottom: 20, left: 40 }} />
            <View style={{ padding: 16, paddingBottom: 30, gap: 14 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                <Tag tone="navy">{isErrand(offer) ? tr("Đưa xe đi: {0}", serviceName(offer)) : tr("GoAn Lái hộ")}</Tag>
                {towardsHome ? <Tag tone="green">{tr("Về hướng nhà bạn")}</Tag> : null}
                <View style={{ flex: 1 }} />
                <Text style={type.caption}>{tr("Tiền mặt")}</Text>
              </View>
              <View style={{ flexDirection: "row", alignItems: "flex-end", justifyContent: "space-between" }}>
                <View><Text style={type.caption}>{tr("Cước khoảng")}</Text><Text style={type.big}>{formatVnd(offer.estimated_fare)}</Text>{offer.driver_payout ? <Text style={{ fontFamily: font.semibold, fontSize: 14, color: color.positive }}>{tr("Bạn nhận {0}", formatVnd(offer.driver_payout))}</Text> : null}</View>
                <Text style={[type.caption, { textAlign: "right" }]}>{tr("Đón cách bạn")}{"\n"}<Text style={{ fontFamily: font.bold, fontSize: 15, color: color.text }}>{toPickup == null ? "—" : way ? tr("{0}, {1} phút", formatKm(way.km), Math.round(way.min)) : formatKm(toPickup)}</Text></Text>
              </View>
              <View style={{ flexDirection: "row", gap: 12, padding: 14, borderRadius: 18, backgroundColor: color.canvas }}>
                <View style={{ alignItems: "center", paddingTop: 5 }}>
                  <StopDot kind="pickup" />
                  <View style={{ width: 2, flex: 1, backgroundColor: color.border, marginVertical: 3 }} />
                  <StopDot kind="dropoff" />
                </View>
                <View style={{ flex: 1, gap: 10 }}>
                  <Text numberOfLines={2} style={type.bodyStrong}>{offer.pickup.address ?? tr("Điểm đón")}</Text>
                  <Text numberOfLines={2} style={type.bodyStrong}>{offerPlace(offer)?.address ?? tr("Điểm đến")}</Text>
                </View>
              </View>
              {isErrand(offer) ? <Text style={type.caption}>{tr("Chờ làm xong rồi trả xe về chỗ đón. Khách tự trả phí cho nơi làm.")}</Text> : null}
              {offer.errand_note ? <Note>{tr("Khách dặn: {0}", offer.errand_note)}</Note> : null}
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
      </Modal>

      <Modal visible={qrOpen} animationType="fade" onRequestClose={() => setQrOpen(false)}>
        <SafeAreaView style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: 20, padding: 24 }}>
          {qrToken ? <QRCode value={qrToken} size={260} /> : null}
          <Text selectable style={{ fontFamily: font.bold, fontSize: 18, letterSpacing: 0.8, textAlign: "center", color: color.ink }}>{qrToken?.slice(0, 16)}{"\n"}{qrToken?.slice(16)}</Text>
          <P muted>{tr("Đưa khách quét khi đã gặp khách và nhận chìa khoá. Không chụp hay gửi mã cho người khác.")}</P>
          <Pressable accessibilityRole="button" accessibilityLabel={tr("Đóng")} onPress={() => setQrOpen(false)} style={{ minHeight: 48, paddingHorizontal: 24, borderRadius: 24, backgroundColor: color.field, justifyContent: "center" }}>
            <Icon name="x" size={22} />
          </Pressable>
        </SafeAreaView>
      </Modal>
    </View>
  );
}

/** Chọn phạm vi ngay trên bản đồ: vòng tròn đổi theo từng mức nên thấy được nó ôm tới đâu. */
function RangePicker({ range, onPick, onDone, error }: { range: PickupRange; onPick: (km: number) => void; onDone: () => void; error: string | null }) {
  return (
    <>
      <View style={{ gap: 4 }}>
        <Text style={type.title}>{tr("Bạn đón khách xa tới đâu?")}</Text>
        <Text style={type.caption}>{range.radius_km > 5 ? tr("Phạm vi rộng thì nhiều lời mời hơn. Điểm đón xa hơn 5 km được cộng 20.000đ, bạn nhận 100%.") : tr("Chỉ nhận khách cách bạn dưới {0} km. Phạm vi hẹp thì ít lời mời hơn.", range.radius_km)}</Text>
      </View>
      <View accessibilityRole="radiogroup" style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
        {range.radii_km.map((km) => {
          const on = km === range.radius_km;
          return (
            <Pressable key={km} accessibilityRole="radio" accessibilityLabel={tr("Dưới {0} km", km)} accessibilityState={{ checked: on }} onPress={() => onPick(km)}
              style={{ flexBasis: "22%", flexGrow: 1, height: 56, borderRadius: 14, alignItems: "center", justifyContent: "center", backgroundColor: on ? color.ink : color.field }}>
              <Text style={{ fontFamily: font.regular, fontSize: 12, lineHeight: 15, color: on ? color.onInk : color.muted }}>{tr("Dưới")}</Text>
              <Text style={{ fontFamily: font.bold, fontSize: 17, lineHeight: 22, color: on ? color.onInk : color.text }}>{km} km</Text>
            </Pressable>
          );
        })}
      </View>
      {error ? <Note tone="danger">{error}</Note> : null}
      <Button title={tr("Xong")} onPress={onDone} />
    </>
  );
}
