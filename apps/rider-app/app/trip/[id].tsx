import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Linking, Pressable, Share, Text, TextInput, View } from "react-native";
import { THANKS, mine,
  RideBack, atErrand, errandWait, headingTo, isErrand, isHourly, hoursName, useHire, workName, HireCard, tripPlace,
  Button, H1, Icon, Note, P, PayLine, TransferCard, PersonCard, Plate, QuickActions, ReasonSheet, RouteLines, SearchBar, SheetCard, TripMap, TripSheet, TripSteps,
  WAIT_FEE_PER_MINUTE, WAIT_FREE_MINUTES, billableWait, color, font, formatKm, formatTime, formatVnd, lz, parsePolyline, useLiveRoute, paidAmount, parseTs, pollDue, s, tap, tr, type, useRealtime,
  type Conversation, type Handover, type IconName, type LL, type Trip, type TripContact,
} from "@goan/mobile";
import { api } from "@/api";
import { bookAgain, chargeTonight } from "@/again";
import { isNight } from "@/booking";
import { ReviewCard } from "@/offers";
import { useRider } from "@/store";
import { useTripCard } from "@/tripCard";

const CANCEL_REASONS = lz(() => ([tr("Tài xế đến quá lâu"), tr("Tài xế rủ đi riêng ngoài app"), tr("Tôi đổi kế hoạch"), tr("Đặt nhầm điểm đón"), tr("Lý do khác")]));
const RATE_TAGS = lz(() => ([tr("Lái êm"), tr("Đúng giờ"), tr("Lịch sự"), tr("Thạo đường"), tr("Giữ xe cẩn thận")]));
const STAR_WORD = lz(() => ([tr("Rất tệ"), tr("Chưa tốt"), tr("Tạm được"), tr("Tốt"), tr("Rất tốt")]));

export default function TripScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const vehicle = useRider((st) => st.vehicle);
  const emergency = useRider((st) => st.emergency);
  const [trip, setTrip] = useState<Trip | null>(null);
  const [driver, setDriver] = useState<TripContact | null>(null);
  const [driverAt, setDriverAt] = useState<LL | null>(null);
  const [serverMin, setServerMin] = useState<number | null>(null);
  const [serverEta, setServerEta] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [netError, setNetError] = useState<string | null>(null);
  const [released, setReleased] = useState(false);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [reason, setReason] = useState<string | null>(null);
  const [stars, setStars] = useState(0);
  const [tags, setTags] = useState<string[]>([]);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [showPay, setShowPay] = useState(false);
  const [showQr, setShowQr] = useState(false);
  const [now, setNow] = useState(Date.now());
  const [noQr, setNoQr] = useState(false);
  const [handovers, setHandovers] = useState<Handover[]>([]);
  const [passenger, setPassenger] = useState<{ passenger_name: string | null; pin: string | null } | null>(null);
  const mounted = useRef(true);
  const loadedAt = useRef(0);
  const spotAt = useRef(0);

  const load = useCallback(async () => {
    const began = Date.now();
    try {
      const t = await api.get<Trip>(`/trips/${id}`);
      if (began < loadedAt.current) return;
      loadedAt.current = began;
      if (mounted.current) { setTrip(t); setNetError(null); }
      if (["driver_arriving", "in_progress"].includes(t.status) || (t.errand_overnight && t.completed_at)) {
        const h = await api.get<Handover[]>(`/trips/${id}/handover`).catch(() => null);
        if (!h) loadedAt.current = 0;
        else if (mounted.current) setHandovers(h);
      }
    } catch (e) {
      loadedAt.current = 0;
      if (mounted.current) setNetError((e as Error).message);
    }
  }, [id]);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const st = trip?.status;
  const searching = st === "matching" || st === "requested";
  const tracking = !!st && ["matched", "driver_arriving", "qr_verified", "in_progress"].includes(st);
  const ended = !!st && trip?.id === id && (st === "completed" || st === "rated" || st.startsWith("cancelled"));

  useEffect(() => {
    if (ended) return;
    const t = setInterval(() => { if (pollDue(loadedAt.current, searching ? 6000 : 20_000)) load(); }, searching ? 1500 : 4000);
    return () => clearInterval(t);
  }, [load, searching, ended]);

  useEffect(() => { setServerMin(null); setServerEta(null); }, [st, trip?.queued, trip?.driver_id, trip?.driver_arrived_at, trip?.errand_arrived_at, trip?.errand_left_at]);
  useEffect(() => {
    if (!tracking) return;
    const tick = () => {
      const began = Date.now();
      return api.get<{ lat: number | null; lng: number | null; eta_minutes?: number | null; eta_at?: number | null }>(`/trips/${id}/driver-location`)
        .then((p) => { if (began < spotAt.current) return; if (mounted.current) { setServerMin(p.eta_minutes ?? null); setServerEta(p.eta_at ?? null); } spotAt.current = began; if (mounted.current && p.lat != null && p.lng != null) setDriverAt({ lat: p.lat, lng: p.lng }); })
        .catch(() => { spotAt.current = 0; });
    };
    tick();
    const t = setInterval(() => { if (pollDue(spotAt.current, 15_000)) tick(); }, 3000);
    return () => clearInterval(t);
  }, [tracking, trip?.queued, trip?.driver_id, id]);
  useEffect(() => {
    if (!searching) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [searching]);
  useEffect(() => {
    if (searching || ended) return;
    const t = setInterval(() => setNow(Date.now()), 15000);
    return () => clearInterval(t);
  }, [searching, ended]);

  const driverId = trip?.driver_id;
  useEffect(() => {
    if (!driverId) { setDriver(null); setDriverAt(null); return; }
    setReleased(false);
    api.get<TripContact>(`/trips/${id}/contact`).then((c) => { if (mounted.current) setDriver(c); }).catch(() => undefined);
  }, [driverId, tracking, id]);

  const toPickup = (st === "matched" || st === "driver_arriving") && !trip?.driver_arrived_at;
  const onRoad = st === "in_progress" || st === "qr_verified";
  const planned = useMemo(() => (trip?.route_polyline ? { points: parsePolyline(trip.route_polyline), km: Number(trip.distance_km ?? 0), min: trip.duration_minutes ?? 1, road: true } : null), [trip?.route_polyline, trip?.distance_km, trip?.duration_minutes]);
  const goal = useMemo(() => (!trip ? null : toPickup ? { lat: trip.pickup_lat, lng: trip.pickup_lng } : onRoad && !atErrand(trip) && !isHourly(trip) ? headingTo(trip) : null), [trip?.id, toPickup, onRoad, trip?.errand_arrived_at, trip?.errand_left_at]);
  const live = useLiveRoute(goal ? driverAt : null, goal, onRoad && !isErrand(trip) ? planned : null);

  const hired = useHire(trip?.hire, Number(trip?.waiting_fee ?? 0));
  const extra = !!hired && (hired.over > 0 || Number(trip?.waiting_fee ?? 0) > 0);
  useTripCard(id, tracking, ended, [st, trip?.queued, trip?.driver_id, trip?.driver_arrived_at, trip?.qr_verified_at, trip?.errand_arrived_at, trip?.errand_left_at, trip?.amount_due, trip?.prepaid_at, hired && (hired.over || Math.ceil(hired.left / 5)), serverMin].join());

  const hasPassenger = !!trip?.passenger_phone;
  useEffect(() => {
    if (!hasPassenger) return;
    api.get<{ passenger_name: string | null; pin: string | null }>(`/trips/${id}/passenger`).then((p) => { if (mounted.current) setPassenger(p); }).catch(() => undefined);
  }, [hasPassenger, id]);

  useRealtime((m) => {
    if (m.trip_id !== id) return;
    if (m.type === "driver_location" && typeof m.lat === "number" && typeof m.lng === "number") {
      spotAt.current = Date.now();
      setServerMin(typeof m.eta_minutes === "number" ? m.eta_minutes : null);
      setServerEta(typeof m.eta_at === "number" ? m.eta_at : null);
      return setDriverAt({ lat: m.lat, lng: m.lng });
    }
    if ((m as { driver_released?: boolean }).driver_released) setReleased(true);
    load();
  });

  if (!trip || !st) return <View style={{ flex: 1, backgroundColor: color.canvas, padding: 20, paddingTop: 80 }}>{netError ? <Note tone="danger">{netError}</Note> : <P muted>{tr("Đang tải chuyến…")}</P>}</View>;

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
    try {
      const convs = await api.get<Conversation[]>("/chat/conversations");
      const c = convs.find((x) => x.trip_id === trip!.id);
      if (c) router.push(`/chat/${c.id}`);
      else setError(tr("Cuộc trò chuyện sẽ mở khi tài xế nhận chuyến."));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function shareTrip() {
    try {
      const { url } = await api.post<{ url: string }>(`/trips/${trip!.id}/share-link`);
      await Share.share({ message: tr("Theo dõi chuyến lái hộ GoAn của mình{0}: {1}", trip!.dropoff_address && !isHourly(trip) ? tr(" về {0}", trip!.dropoff_address) : "", url) });
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const arrived = st === "driver_arriving" && !!trip.driver_arrived_at;
  const coming = (st === "matched" || st === "driver_arriving") && !arrived;
  const riding = st === "in_progress" || st === "qr_verified";
  const done = st === "completed" || st === "rated";
  const settling = st === "in_progress" && trip.amount_due != null;
  const due = Number(trip.amount_due ?? 0);
  const byTransfer = trip.pay_with === "transfer";
  const forOther = !!trip.passenger_phone;
  const met = arrived && !!trip.qr_verified_at;
  const prepaying = met && trip.amount_due != null;
  const returnH = handovers.find((h) => h.phase === "dropoff");
  const pickupH = handovers.find((h) => h.phase === "pickup");
  const waitedMin = arrived && trip.driver_arrived_at ? Math.max(0, Math.floor((now - parseTs(trip.driver_arrived_at).getTime()) / 60000)) : 0;
  const searchedSec = trip.requested_at ? Math.max(0, Math.floor((now - parseTs(trip.requested_at).getTime()) / 1000)) : 0;
  const km = live?.km ?? null;
  const lands = serverEta && serverEta > now ? serverEta : null;
  const etaMin = trip.queued ? null : lands ? Math.max(1, Math.round((lands - now) / 60000)) : serverMin ?? live?.min ?? null;
  const arriveAt = etaMin != null ? formatTime(new Date(lands ?? now + etaMin * 60000).toISOString()) : "";
  const car = trip.vehicle_model ? { model: trip.vehicle_model, plate: trip.vehicle_plate } : vehicle ? { model: vehicle.model, plate: vehicle.plate } : null;

  const errand = isErrand(trip);
  const hourly = isHourly(trip);
  const overnight = !!trip.errand_overnight;
  const work = workName(trip);
  const working = atErrand(trip);
  const wait = errandWait(trip, now, parseTs);

  const title =
    searching ? tr("Đang tìm tài xế")
    : st === "no_driver_found" ? tr("Chưa tìm được tài xế")
    : trip.queued ? (serverMin != null ? tr("Tài xế tới sau khoảng {0} phút", serverMin) : tr("Tài xế sắp tới đón bạn"))
    : coming ? (etaMin != null ? tr("Tài xế tới sau {0} phút", etaMin) : tr("Tài xế đang đến"))
    : prepaying ? tr("Trả tiền rồi giao xe")
    : met ? tr("Đã xác nhận đúng tài xế")
    : arrived ? tr("Tài xế đã tới điểm đón")
    : settling ? (errand ? tr("Xe đã về với bạn") : hourly ? tr("Hết giờ thuê") : tr("Bạn và xe đã về tới nơi"))
    : riding && errand ? (working ? tr("Xe đang ở nơi {0}", work) : trip.errand_left_at ? tr("Đang đưa xe về") : tr("Đang đưa xe đi {0}", work))
    : riding && hourly ? tr("Đang thuê tài xế")
    : riding ? tr("Đang trên đường về")
    : st === "completed" ? tr("Cảm ơn bạn đã đi cùng GoAn")
    : st === "rated" ? mine(THANKS, trip?.id)
    : st === "cancelled_by_driver" ? tr("Tài xế đã huỷ chuyến") : tr("Đã huỷ chuyến");
  const sub =
    searching ? tr("Đã tìm {0}. Bạn có thể huỷ bất cứ lúc nào.", `${Math.floor(searchedSec / 60)}:${String(searchedSec % 60).padStart(2, "0")}`)
    : st === "no_driver_found" ? tr("Các tài xế gần đây đều đang bận. Bạn không mất phí.")
    : trip.queued ? tr("Tài xế đang trả khách ở gần bạn, xong là tới đón ngay.")
    : coming && km != null ? tr("Cách bạn {0}, tới lúc {1}", formatKm(km), arriveAt)
    : working && overnight ? tr("Đã ở trạm {0} phút.", wait.waited)
    : working ? (wait.fee > 0 ? tr("Đã chờ {0} phút, phí chờ hiện {1}.", wait.waited, formatVnd(wait.fee)) : tr("Đã chờ {0} phút. Giá đã gồm {1} phút.", wait.waited, wait.free))
    : settling ? (due > 0 ? tr("Trả tài xế xong là chuyến hoàn thành.") : tr("Ưu đãi đã trả hết chuyến này."))
    : riding && km != null ? tr("Còn {0}, khoảng {1} phút, tới lúc {2}", formatKm(km), etaMin ?? 0, arriveAt)
    : riding && hourly ? null
    : riding ? tr("Dự kiến {0}, khoảng {1} phút", formatKm(trip.distance_km), trip.duration_minutes ?? 0)
    : null;

  const canCancel = searching || coming || arrived || st === "no_driver_found";
  const footer = arrived && !met && !forOther ? <Button title={tr("Quét mã của tài xế")} onPress={() => router.push(`/scan/${trip.id}`)} />
    : st === "no_driver_found" ? <Button title={tr("Tìm lại")} loading={busy} onPress={() => run(() => api.post(`/trips/${trip.id}/retry-matching`))} />
    : st === "completed" ? <Button title={stars ? tr("Gửi đánh giá") : tr("Chọn số sao để đánh giá")} disabled={!stars} loading={busy} onPress={() => run(() => api.post(`/trips/${trip.id}/rate`, { stars, comment: [tags.join(", "), comment.trim()].filter(Boolean).join(". ") || null }))} />
    : st.startsWith("cancelled") || st === "rated" ? <Button title={tr("Về trang chủ")} onPress={() => router.replace("/(tabs)")} />
    : null;

  return (
    <View style={{ flex: 1, backgroundColor: color.canvas }}>
      <TripMap trip={trip} car={tracking ? driverAt : null} carTitle={tr("Tài xế")} focus={coming || arrived ? "pickup" : "route"} live={live} onBack={() => router.replace("/(tabs)")} />
      <TripSheet ratio={searching || st === "no_driver_found" ? 0.48 : done ? 0.68 : 0.58} footer={footer || canCancel ? <>{footer}{canCancel ? <Button variant="danger" title={tr("Huỷ chuyến")} onPress={() => setCancelOpen(true)} /> : null}</> : null}>
        <View style={{ gap: 4 }}>
          <H1>{title}</H1>
          {sub ? <Text style={type.caption}>{sub}</Text> : null}
        </View>
        {searching ? <SearchBar /> : null}
        {searching && released ? <Note>{tr("Tài xế vừa nhận không tới được. GoAn đang tìm người khác, bạn không cần đặt lại.")}</Note> : null}
        {tracking ? <TripSteps errand={errand} hourly={hourly} step={coming ? 0 : arrived ? 1 : trip.errand_left_at || settling ? 3 : 2} /> : null}

        {error ?? netError ? <Note tone="danger">{error ?? netError}</Note> : null}
        {riding && errand && !trip.errand_left_at ? <Note>{tr("Phí của gara hoặc trạm: bạn chuyển thẳng cho họ. Tài xế không ứng tiền thay bạn.")}</Note> : null}
        {st === "no_driver_found" && !errand && !hourly ? <RideBack title={tr("Đang vội?")} note={tr("Gọi taxi về trước, gửi xe lại quán. Đã uống thì đừng tự lái.")} /> : null}

        {riding && trip.hire ? <HireCard trip={trip} /> : null}
        {(settling || prepaying) && due > 0 ? <PayLine label={byTransfer && !noQr ? tr("Chuyển khoản cho tài xế") : tr("Trả tài xế tiền mặt")} amount={due} discount={trip.due_discount} /> : null}
        {(settling || prepaying) && due > 0 && (byTransfer || showQr) ? <TransferCard key={trip.amount_due} api={api} tripId={trip.id} role="rider" onMissing={setNoQr} /> : null}
        {(settling || prepaying) && due > 0 && !byTransfer && !showQr ? <Button variant="secondary" title={tr("Muốn chuyển khoản? Xem mã QR")} onPress={() => setShowQr(true)} /> : null}
        {trip.service === "ride" && !forOther && trip.dropoff_lat != null && isNight(new Date(now).getHours()) && (settling || (done && now - parseTs(trip.completed_at ?? "").getTime() < 3600_000))
          ? <LinkRow icon="moon" label={tr("Sạc xe qua đêm")} onPress={() => { chargeTonight(trip, driver?.name ?? null); router.push("/errand"); }} /> : null}

        {forOther && passenger?.pin && (searching || coming || arrived) && !met ? (
          <SheetCard style={{ gap: 4 }}>
            <Text style={type.caption}>{tr("Mã của {0}", trip.passenger_name ?? passenger.passenger_name ?? tr("người đi"))}</Text>
            <Text style={{ fontFamily: font.bold, fontSize: 30, letterSpacing: 8, color: color.text }}>{passenger.pin}</Text>
            <Button variant="secondary" title={tr("Nhắn mã cho {0}", trip.passenger_phone ?? "")} onPress={() => { Linking.openURL(`sms:${trip.passenger_phone}?body=${encodeURIComponent(tr("Mình đặt GoAn đưa bạn về. Khi gặp tài xế, đọc mã này: {0}", passenger.pin ?? ""))}`).catch(() => undefined); }} />
          </SheetCard>
        ) : null}

        {driver && (tracking || done) ? (
          <PersonCard who={driver} role="driver" tripId={trip.id} onChat={tracking ? openChat : undefined}>
            {tracking && car ? (
              <View style={{ flexDirection: "row", alignItems: "center", gap: 10, paddingTop: 12, borderTopWidth: 1, borderTopColor: color.line }}>
                <Icon name="car" size={20} color={color.muted} />
                <Text numberOfLines={1} style={[type.body, { flex: 1 }]}>{tr("Sẽ lái {0}", car.model)}</Text>
                {car.plate ? <Plate value={car.plate} /> : null}
              </View>
            ) : null}
          </PersonCard>
        ) : null}

        {arrived ? (
          <SheetCard style={{ gap: 6 }}>
            <Text style={type.bodyStrong}>{met ? (pickupH ? tr("Chờ tài xế báo đã nhận tiền") : tr("Tài xế đang chụp ảnh xe")) : forOther ? tr("Nhắc người đi đọc mã cho tài xế") : tr("Kiểm tra tài xế rồi quét mã")}</Text>
            <Text style={type.caption}>{met ? tr("Xong là chuyến bắt đầu.") : forOther ? tr("Đúng mã thì tài xế mới nhận xe được.") : tr("Mã khớp thì mới giao chìa khoá.")}</Text>
            {overnight || met ? null : <Text style={type.caption}>
              {waitedMin > WAIT_FREE_MINUTES
                ? tr("Đã chờ {0} phút, phí chờ hiện {1}.", waitedMin, formatVnd(billableWait(waitedMin) * WAIT_FEE_PER_MINUTE))
                : tr("Đã chờ {0} phút. Miễn phí {1} phút đầu, sau đó {2}/phút.", waitedMin, WAIT_FREE_MINUTES, formatVnd(WAIT_FEE_PER_MINUTE))}
            </Text>}
          </SheetCard>
        ) : null}

        {(arrived || riding) && pickupH ? <LinkRow icon="camera" label={tr("Ảnh xe lúc nhận, {0} ảnh", pickupH.photo_urls.length)} onPress={() => router.push({ pathname: "/handover/[id]", params: { id: trip.id } })} /> : null}
        {done && returnH ? <LinkRow icon="camera" label={tr("Ảnh xe và chìa khoá lúc trả")} onPress={() => router.push({ pathname: "/handover/[id]", params: { id: trip.id, phase: "dropoff" } })} /> : null}

        {tracking ? (
          <QuickActions items={[
            { icon: "share-2", label: tr("Chia sẻ chuyến"), onPress: shareTrip },
            ...(arrived || riding ? [{ icon: "sos" as const, label: "SOS", danger: true, onPress: () => router.push({ pathname: "/sos", params: { trip: trip.id, contact: emergency?.phone ?? "" } }) }] : []),
          ]} />
        ) : null}

        {st === "completed" ? (
          <SheetCard>
            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
              <Text style={type.bodyStrong}>{tr("Chuyến đi thế nào?")}</Text>
              {stars ? <Text style={type.caption}>{STAR_WORD[stars - 1]}</Text> : null}
            </View>
            <View accessibilityRole="radiogroup" style={{ flexDirection: "row", justifyContent: "space-between" }}>
              {[1, 2, 3, 4, 5].map((n) => (
                <Pressable key={n} accessibilityRole="radio" accessibilityLabel={tr("{0} sao", n)} accessibilityState={{ checked: stars === n }} onPress={() => { tap(); setStars(n); }} style={{ width: 52, height: 48, alignItems: "center", justifyContent: "center" }}>
                  <Icon name={n <= stars ? "star-solid" : "star"} size={36} color={n <= stars ? "#E09A1A" : color.disabled} />
                </Pressable>
              ))}
            </View>
            {stars ? (
              <>
                <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
                  {(stars >= 4 ? RATE_TAGS : []).map((t) => {
                    const on = tags.includes(t);
                    return (
                      <Pressable key={t} accessibilityRole="checkbox" accessibilityState={{ checked: on }} onPress={() => { tap(); setTags(on ? tags.filter((x) => x !== t) : [...tags, t]); }} style={{ minHeight: 38, paddingHorizontal: 14, borderRadius: 19, justifyContent: "center", borderWidth: 1, borderColor: on ? color.primary : color.disabled, backgroundColor: on ? color.primarySoft : color.paper }}>
                        <Text style={{ fontFamily: font.medium, fontSize: 14, color: on ? color.primaryDeep : color.text }}>{t}</Text>
                      </Pressable>
                    );
                  })}
                </View>
                <TextInput accessibilityLabel={tr("Góp ý thêm")} placeholder={stars >= 4 ? tr("Góp ý thêm (không bắt buộc)") : tr("Điều gì chưa ổn?")} placeholderTextColor={color.hint} value={comment} onChangeText={setComment} style={s.input} />
              </>
            ) : null}
          </SheetCard>
        ) : null}

        {done && trip.final_fare ? <PayLine label={tr("Tiền chuyến đi")} amount={paidAmount(trip)} discount={trip.discount_amount} /> : null}
        {done && !showPay && !trip.prepaid_at && paidAmount(trip) > 0 ? <Button variant="secondary" title={tr("Chưa trả? Xem mã chuyển khoản")} onPress={() => setShowPay(true)} /> : null}
        {done && showPay ? <TransferCard api={api} tripId={trip.id} role="rider" /> : null}

        {st === "rated" && driver?.name && !forOther ? (
          <SheetCard>
            <Text style={type.bodyStrong}>{tr("Muốn gặp lại {0}?", driver.name)}</Text>
            <P muted>{tr("Đặt trong app, {0} được mời trước mọi người.", driver.name)}</P>
            <Button variant="secondary" title={tr("Hẹn chuyến tới")} onPress={() => router.push(bookAgain(trip, driver.name!, true))} />
          </SheetCard>
        ) : null}
        {st === "rated" ? <ReviewCard /> : null}
        {!done ? <SheetCard><RouteLines from={trip.pickup_address ?? tr("Điểm đón")} to={tripPlace(trip) ?? tr("Điểm đến")} back={errand} /></SheetCard> : null}
        {!done && !settling && !prepaying && trip.estimated_fare && !extra ? (
          <View style={{ flexDirection: "row", justifyContent: "space-between", paddingHorizontal: 4 }}>
            <Text style={type.caption}>{trip.prepaid_at ? tr("Đã trả lúc giao xe") : overnight ? tr("Trả tài xế lúc giao xe") : errand ? tr("Trả tài xế khi nhận lại xe") : hourly ? tr("Giá gói {0}, trả khi hết giờ", hoursName(trip.hire?.minutes ?? 0)) : paidAmount(trip) > 0 ? tr("Cước ước tính, trả khi tới nơi") : tr("Bạn không phải trả tiền chuyến này")}</Text>
            <Text style={type.bodyStrong}>{formatVnd(hired ? Math.max(0, hired.total - Number(trip.discount_amount ?? 0)) : paidAmount(trip) + (working ? wait.fee : Number(trip.errand_wait_fee ?? 0)))}</Text>
          </View>
        ) : null}
        {st.startsWith("cancelled") && Number(trip.cancellation_fee) > 0 ? <P muted>{tr("Phí huỷ")} {formatVnd(trip.cancellation_fee)}</P> : null}
        {done && trip.errand_type === "inspection" ? <Button variant="secondary" title={tr("Cập nhật hạn đăng kiểm mới")} onPress={() => router.push("/vehicle")} /> : null}
        {done ? <Button variant="secondary" title={tr("Báo cáo sự cố")} onPress={() => router.push({ pathname: "/ticket-new", params: { trip: trip.id } })} /> : null}
      </TripSheet>
      <ReasonSheet open={cancelOpen} onClose={() => setCancelOpen(false)} title={tr("Huỷ chuyến?")} note={coming || arrived ? tr("Tài xế đang trên đường tới. Bạn không mất phí khi huỷ.") : tr("Bạn không mất phí khi huỷ.")}
        reasons={searching ? CANCEL_REASONS.slice(2) : CANCEL_REASONS} value={reason} onChange={setReason} keep={tr("Giữ chuyến")} confirm={tr("Huỷ chuyến")} busy={busy}
        onConfirm={() => run(async () => { if (reason === CANCEL_REASONS[1]) await api.post(`/trips/${trip.id}/report-private-deal`, {}).catch(() => undefined); await api.post(`/trips/${trip.id}/cancel`, { reason }, { idempotent: true }); setCancelOpen(false); })} />
    </View>
  );
}

function LinkRow({ icon, label, onPress }: { icon: IconName; label: string; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={({ pressed }) => ({ minHeight: 52, flexDirection: "row", alignItems: "center", gap: 12, borderRadius: 20, paddingHorizontal: 14, paddingVertical: 10, backgroundColor: color.paper, opacity: pressed ? 0.75 : 1 })}>
      <Icon name={icon} size={20} />
      <Text style={[type.bodyStrong, { flex: 1 }]}>{label}</Text>
      <Icon name="chevron-right" size={18} color={color.muted} />
    </Pressable>
  );
}
