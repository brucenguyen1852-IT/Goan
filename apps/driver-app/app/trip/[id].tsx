import * as Location from "expo-location";
import { useKeepAwake } from "expo-keep-awake";
import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useEffect, useMemo, useState, useRef } from "react";
import { AppState, Linking, Text, TextInput, View } from "react-native";
import QRCode from "react-native-qrcode-svg";
import {
  RideBack, atErrand, errandWait, headingTo, isErrand, isHourly, serviceName, tripPlace, workName, HireCard,
  ApiError, BottomSheet, Button, DEMO, DRIVER_DEMO_START, H1, Icon, KV, Note, P, PayLine, TransferCard, PersonCard, QuickActions, ReasonSheet, RouteLines, SIM, Screen, SheetCard, SwipeBar, TRIP_DONE, TripMap, TripSheet, TripSteps,
  WAIT_FEE_PER_MINUTE, WAIT_FREE_MINUTES, billableWait, color, fetchRoute, font, formatKm, formatTime, formatVnd, useLiveRoute, haversineKm, lz, mine as pick, paidAmount, parsePolyline, parseTs, pollDue, resample, s, sendRealtime, tr, type, useRealtime,
  type CompleteTripResponse, type Conversation, type Handover, type LL, type Trip, type TripContact,
} from "@goan/mobile";
import { api } from "@/api";
import { reportSpot, startTripGps, stopTripGps } from "@/background";
import { useShift } from "@/shift";

const CANCEL_BEFORE = lz(() => ([tr("Tôi gặp sự cố, không tới được"), tr("Điểm đón quá xa"), tr("Không liên lạc được với khách"), tr("Lý do khác")]));
const CANCEL_AT_PICKUP = lz(() => ([tr("Khách không có mặt sau 10 phút"), tr("Khách say, không an toàn để chở"), tr("Xe của khách có vấn đề kỹ thuật"), tr("Lý do khác")]));

const UNPAID = lz(() => ([tr("Khách không chịu trả"), tr("Khách hẹn trả sau"), tr("Khách nói đã trả nhưng chưa thấy tiền"), tr("Lý do khác")]));

const FAR_REASONS = lz(() => ([tr("Khách đổi điểm đến"), tr("Khách xuống sớm"), tr("Ghim điểm đến trên bản đồ bị sai"), tr("Lý do khác")]));

export default function DriverTrip() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <TripRun key={id} id={id} />;
}

function TripRun({ id }: { id: string }) {
  useKeepAwake();
  const router = useRouter();
  const qrToken = useShift((st) => st.qrToken);
  const [trip, setTrip] = useState<Trip | null>(null);
  const [here, setHere] = useState<{ lat: number; lng: number } | null>(null);
  const [summary, setSummary] = useState<CompleteTripResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [netError, setNetError] = useState<string | null>(null);
  const [tracksAlways, setTracksAlways] = useState(true);
  const [lost, setLost] = useState(false);
  const [farNote, setFarNote] = useState<string | null>(null);
  const [farReason, setFarReason] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [paid, setPaid] = useState(false);
  const [showQr, setShowQr] = useState(false);
  const [noQr, setNoQr] = useState(false);
  const [unpaidOpen, setUnpaidOpen] = useState(false);
  const [unpaid, setUnpaid] = useState<string | null>(null);
  const reported = useRef(false);
  const [owed, setOwed] = useState(false);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [reason, setReason] = useState<string | null>(null);
  const [handovers, setHandovers] = useState<Handover[]>([]);
  const [rider, setRider] = useState<TripContact | null>(null);
  const [pinOpen, setPinOpen] = useState(false);
  const [pin, setPin] = useState("");
  const [now, setNow] = useState(Date.now());
  const [next, setNext] = useState<Trip | null>(null);

  const loadedAt = useRef(0);
  const load = useCallback(async () => {
    const began = Date.now();
    try {
      const t = await api.get<Trip>(`/trips/${id}`);
      if (began < loadedAt.current) return;
      loadedAt.current = began;
      setTrip(t);
      setNetError(null);
      if (t.amount_due == null) setPaid(false);
      if (t.status === "driver_arriving" || (t.status === "in_progress" && t.errand_overnight)) {
        const h = await api.get<Handover[]>(`/trips/${id}/handover`).catch(() => null);
        if (h) setHandovers(h);
        else loadedAt.current = 0;
      }
      if (t.status === "in_progress") {
        const q = await api.get<Trip | null>("/trips/queued").catch(() => undefined);
        if (q !== undefined) setNext(q);
        else loadedAt.current = 0;
      }
    } catch (e) {
      loadedAt.current = 0;
      if (e instanceof ApiError && (e.status === 403 || e.status === 404)) {
        setLost(true);
        stopTripGps().catch(() => undefined);
      }
      setNetError((e as Error).message);
    }
  }, [id]);
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 15000);
    return () => clearInterval(t);
  }, []);

  const taking = useShift((st) => st.taking);
  useFocusEffect(useCallback(() => { if (!taking) load(); }, [load, taking]));
  const ended = !!trip && ["completed", "rated", "cancelled_by_rider", "cancelled_by_driver"].includes(trip.status);
  useEffect(() => {
    if (ended || lost) return;
    const t = setInterval(() => { if (pollDue(loadedAt.current, 20_000)) load(); }, 5000);
    return () => clearInterval(t);
  }, [load, ended, lost]);
  useRealtime((m) => { if (m.trip_id === id || (next && m.trip_id === next.id)) load(); });

  const mine = trip?.driver_id;
  useEffect(() => {
    if (mine) api.get<TripContact>(`/trips/${id}/contact`).then(setRider).catch(() => undefined);
  }, [mine, id]);

  const [sim, setSim] = useState<string | null>(null);
  const simming = useRef(false);
  const toPickup = (trip?.status === "matched" || trip?.status === "driver_arriving") && !trip.driver_arrived_at && !trip.queued;
  const onRoad = trip?.status === "in_progress" || trip?.status === "qr_verified";
  const planned = useMemo(() => (trip?.route_polyline ? { points: parsePolyline(trip.route_polyline), km: Number(trip.distance_km ?? 0), min: trip.duration_minutes ?? 1, road: true } : null), [trip?.route_polyline, trip?.distance_km, trip?.duration_minutes]);
  const goal = useMemo(() => (!trip ? null : toPickup ? { lat: trip.pickup_lat, lng: trip.pickup_lng } : onRoad && !atErrand(trip) && !isHourly(trip) ? headingTo(trip) : null), [trip?.id, toPickup, onRoad, trip?.errand_arrived_at, trip?.errand_left_at]);
  const live = useLiveRoute(goal ? here : null, goal, onRoad && !isErrand(trip) ? planned : null);
  useEffect(() => {
    if (DEMO) {
      api.get<{ lat: number | null; lng: number | null }>(`/trips/${id}/driver-location`)
        .then((p) => setHere((h) => h ?? (p.lat != null && p.lng != null ? { lat: p.lat, lng: p.lng } : { lat: DRIVER_DEMO_START.lat, lng: DRIVER_DEMO_START.lng })))
        .catch(() => setHere((h) => h ?? { lat: DRIVER_DEMO_START.lat, lng: DRIVER_DEMO_START.lng }));
      return;
    }
    let sub: Location.LocationSubscription | null = null;
    let gone = false;
    const watch = () => Location.watchPositionAsync({ accuracy: Location.Accuracy.BestForNavigation, timeInterval: 2000, distanceInterval: 3 }, (p) => { if (!simming.current) setHere({ lat: p.coords.latitude, lng: p.coords.longitude }); });
    Location.requestForegroundPermissionsAsync()
      .then((perm) => { if (perm.status !== "granted") throw new Error("denied"); return watch(); })
      .then((x) => { if (gone) x.remove(); else sub = x; })
      .catch(() => { if (!gone) setError(tr("Bật quyền vị trí cho GoAn trong Cài đặt để đón khách và kết thúc chuyến.")); });
    return () => { gone = true; sub?.remove(); };
  }, []);

  useEffect(() => {
    const live = (trip?.status === "in_progress" || trip?.status === "driver_arriving") && !trip.queued;
    const track = () => { if (trip && live && !simming.current) startTripGps(trip.id).then(setTracksAlways).catch(() => setTracksAlways(false)); };
    track();
    if (ended) stopTripGps().catch(() => undefined);
    const sub = AppState.addEventListener("change", (s) => { if (s === "active") track(); });
    return () => sub.remove();
  }, [trip?.status, trip?.id, trip?.queued]);

  const needCode = trip?.status === "driver_arriving" && !!trip.driver_arrived_at && !trip.qr_verified_at && !trip.passenger_phone;
  useEffect(() => {
    if (!needCode) return;
    let alive = true;
    let retry: ReturnType<typeof setTimeout> | undefined;
    const ask = () => api.get<{ qr_token: string }>(`/trips/${id}/meet-code`)
      .then((r) => { if (alive) useShift.getState().setQr(r.qr_token); })
      .catch(() => { if (alive) retry = setTimeout(ask, 4000); });
    ask();
    return () => { alive = false; clearTimeout(retry); };
  }, [needCode, id]);

  if (lost) {
    return (
      <Screen footer={<Button title={tr("Về ca làm")} onPress={() => router.replace("/(tabs)")} />}>
        <H1>{tr("Chuyến này không còn của bạn")}</H1>
        <P muted>{tr("GoAn đã chuyển chuyến cho tài xế khác. Bạn có thể nhận chuyến mới ngay.")}</P>
      </Screen>
    );
  }

  if (!trip) return <View style={{ flex: 1, padding: 20, paddingTop: 80 }}>{netError ? <Note tone="danger">{netError}</Note> : <P muted>{tr("Đang tải chuyến…")}</P>}</View>;

  const pickup = { lat: trip.pickup_lat, lng: trip.pickup_lng };
  const dropoff = headingTo(trip);
  const errand = isErrand(trip);
  const hourly = isHourly(trip);
  const overnight = !!trip.errand_overnight;
  const work = workName(trip);
  const working = atErrand(trip);
  const outbound = errand && !trip.errand_arrived_at;
  const wait = errandWait(trip, now, parseTs);
  const st = trip.status;
  const going = (st === "matched" || st === "driver_arriving") && !trip.driver_arrived_at;
  const waiting = st === "driver_arriving" && !!trip.driver_arrived_at;
  const target = going || waiting ? pickup : dropoff;
  const distM = here && target ? haversineKm(here, target) * 1000 : null;
  const pickupDone = handovers.some((h) => h.phase === "pickup");
  const returnDone = handovers.some((h) => h.phase === "dropoff");
  const met = waiting && !!trip.qr_verified_at;
  const prepaying = met && pickupDone && trip.amount_due != null;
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
    try {
      const convs = await api.get<Conversation[]>("/chat/conversations");
      const c = convs.find((x) => x.trip_id === trip!.id);
      if (c) router.push(`/chat/${c.id}`);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const post = (step: string) => run(async () => api.post(`/trips/${trip!.id}/${step}`, (await reportSpot(trip!.id, here, simming.current)) ?? {}));

  const settling = trip.status === "in_progress" && trip.amount_due != null;
  const due = Number(trip.amount_due ?? 0);
  const byTransfer = trip.pay_with === "transfer";

  async function settle(why: string | null) {
    await run(async () => {
      const spot = await reportSpot(trip!.id, here, simming.current);
      try {
        if (settling || trip!.prepaid_at) {
          const r = await api.post<CompleteTripResponse>(`/trips/${trip!.id}/complete`, { ...(spot ?? {}), far_reason: why }, { idempotent: true });
          setSummary(r);
          stopTripGps().catch(() => undefined);
          api.get<Trip | null>("/trips/driving").then(setNext).catch(() => undefined);
        } else {
          setTrip(await api.post<Trip>(`/trips/${trip!.id}/payment-due`, { ...(spot ?? {}), far_reason: why }));
        }
        setFarNote(null);
        setUnpaidOpen(false);
      } catch (e) {
        if (!(e instanceof ApiError) || e.code !== "far_from_dropoff") {
          setFarNote(null);
          throw e;
        }
        setFarReason(null);
        setFarNote(e.message);
      }
    });
  }

  async function finishUnpaid() {
    if (!reported.current) {
      setBusy(true);
      try {
        await api.post("/support/tickets", { subject: tr("Khách chưa trả tiền"), category: "payment", priority: "high", trip_id: trip!.id, body: `${unpaid}. ${tr("Số tiền {0}.", formatVnd(due))}` }, { idempotent: true });
        reported.current = true;
      } catch (e) {
        setUnpaidOpen(false);
        setBusy(false);
        return setError((e as Error).message);
      }
    }
    setOwed(true);
    setUnpaidOpen(false);
    await settle(null);
  }

  async function simulateDrive() {
    if (!target || !here || sim) return;
    setSim(going ? tr("Đang chạy tới điểm đón…") : tr("Đang chở khách về…"));
    simming.current = true;
    if (!DEMO) await stopTripGps().catch(() => undefined);
    let path: LL[] = live ? live.left.map((p) => ({ lat: p.latitude, lng: p.longitude })) : await fetchRoute(here, target);
    if (path.length < 2) path = await fetchRoute(here, target);
    path = [here, ...path, target];
    const km = path.slice(1).reduce((s, p, i) => s + haversineKm(path[i]!, p), 0);
    const steps = Math.min(40, Math.max(15, Math.round(km * 8)));
    for (const p of resample(path, steps)) {
      setHere(p);
      sendRealtime({ type: "location_update", lat: p.lat, lng: p.lng, trip_id: trip!.id });
      api.post("/drivers/me/location", p).catch(() => undefined);
      await api.post(`/trips/${trip!.id}/gps-ping`, p).catch(() => undefined);
      await new Promise((r) => setTimeout(r, 1000));
    }
    setSim(null);
  }

  function navigate() {
    if (!target) return;
    Linking.openURL(`https://www.google.com/maps/dir/?api=1&destination=${target.lat},${target.lng}&travelmode=driving`).catch(() => undefined);
  }

  async function cancel() {
    await run(async () => {
      const waiting = trip!.queued;
      const t = await api.post<Trip>(`/trips/${trip!.id}/cancel`, { reason }, { idempotent: true });
      setCancelOpen(false);
      if (t.status === "matching") {
        if (!waiting) await stopTripGps().catch(() => undefined);
        router.replace("/(tabs)");
      }
    });
  }

  if (summary) {
    const f = summary.fare;
    const riderPays = paidAmount(summary.trip);
    const overtime = Number(summary.trip.hire?.overtime_fee ?? 0);
    const waited = Number(f.waiting_fee ?? 0) - overtime;
    return (
      <Screen footer={next ? <Button title={tr("Đón khách tiếp theo")} onPress={() => router.replace(`/trip/${next.id}`)} /> : <Button title={tr("Tiếp tục nhận chuyến")} onPress={() => router.replace("/(tabs)")} />}>
        <H1>{owed ? tr("Đã kết thúc chuyến") : pick(TRIP_DONE, summary.trip.id)}</H1>
        <PayLine label={owed ? tr("Khách còn nợ") : riderPays > 0 ? tr("Đã thu của khách") : tr("Không thu tiền của khách")} amount={riderPays} />
        {owed ? <Note>{tr("GoAn đã nhận báo cáo và sẽ liên hệ khách. Bạn theo dõi trong mục Hỗ trợ.")}</Note> : null}
        {owed ? <TransferCard api={api} tripId={summary.trip.id} role="driver" onAddAccount={() => router.push("/bank")} /> : null}
        <SheetCard style={{ gap: 6 }}>
          <KV k={tr("Phần của bạn")} v={formatVnd(f.driver_payout)} />
          {Number(f.pickup_surcharge) > 0 ? <KV k={tr("Gồm phụ thu đón xa")} v={formatVnd(f.pickup_surcharge)} /> : null}
          {waited > 0 ? <KV k={tr("Gồm phí chờ")} v={formatVnd(waited)} /> : null}
          {overtime > 0 ? <KV k={tr("Gồm phí quá giờ")} v={formatVnd(overtime)} /> : null}
          <KV k={tr("Trích ký quỹ")} v={`−${formatVnd(summary.escrow_deducted)}`} />
          <KV k={tr("Thực nhận")} v={formatVnd(summary.driver_actual_payout)} total />
        </SheetCard>
        <P muted>{Number(summary.driver_actual_payout) > riderPays ? tr("GoAn trả bạn {0}, đã ghi vào ví.", formatVnd(Number(summary.driver_actual_payout) - riderPays)) : tr(owed ? "Phần nộp lại GoAn {0} vẫn ghi vào ví. GoAn xem lại khi xử lý báo cáo này." : "Bạn giữ toàn bộ tiền khách trả. Phần nộp lại GoAn {0} đã ghi vào ví.", formatVnd(Math.max(0, riderPays - Number(summary.driver_actual_payout))))}</P>
        {next ? <SheetCard><Text style={type.title}>{tr("Khách tiếp theo đang chờ bạn")}</Text><Text style={type.caption}>{next.pickup_address ?? tr("Điểm đón")}</Text></SheetCard> : <RideBack title={tr("Cần xe về?")} note={tr("Gọi xe ôm hoặc taxi về, hoặc bật nhận chuyến tiếp ngay tại đây.")} />}
        {summary.route_deviation_detected ? <Note tone="warning">{tr("Quãng đường dài hơn nhiều so với lộ trình gợi ý nên chuyến được chuyển kiểm tra. Bạn có thể giải trình trong mục Hỗ trợ.")}</Note> : null}
      </Screen>
    );
  }

  const riding = st === "in_progress" || st === "qr_verified";
  const near = distM != null && distM <= 300;
  const title = trip.queued ? tr("Chuyến tiếp theo của bạn")
    : going ? tr("Tới đón khách")
    : waiting ? (met ? (prepaying ? tr("Thu tiền trước khi nhận xe") : tr("Chụp ảnh xe trước khi lái")) : forOther ? tr("Nhập mã của người đi") : tr("Đưa mã cho khách quét"))
    : settling ? (paid || due <= 0 ? tr("Vuốt để hoàn thành chuyến") : tr("Thu tiền của khách"))
    : riding && errand ? (outbound ? tr("Đưa xe đi {0}", work) : working ? tr("Chờ {0} xong", work) : tr("Đưa xe về trả khách"))
    : riding && hourly ? serviceName(trip)
    : riding ? tr("Đưa khách về")
    : st === "cancelled_by_rider" ? tr("Khách đã huỷ chuyến") : st === "cancelled_by_driver" ? tr("Bạn đã huỷ chuyến") : tr("Chuyến đã kết thúc");
  const sub = trip.queued ? tr("Trả khách đang đi xong, chuyến này tự bắt đầu.")
    : waiting && overnight ? null
    : met ? (Number(trip.waiting_fee ?? 0) > 0 ? tr("Phí chờ {0}", formatVnd(trip.waiting_fee)) : null)
    : waiting
    ? (billableMin > 0 ? tr("Đã chờ {0} phút, phí chờ {1}", waitedMin, formatVnd(billableMin * WAIT_FEE_PER_MINUTE)) : tr("Đã chờ {0} phút. Miễn phí {1} phút đầu.", waitedMin, WAIT_FREE_MINUTES))
    : settling ? null
    : working && overnight ? tr("Đã ở trạm {0} phút.", wait.waited)
    : riding && hourly ? null
    : working ? (wait.fee > 0 ? tr("Đã chờ {0} phút, phí chờ {1}", wait.waited, formatVnd(wait.fee)) : tr("Đã chờ {0} phút. Giá đã gồm {1} phút.", wait.waited, wait.free))
    : !(going || riding) ? null : live ? tr("Còn {0}, khoảng {1} phút, tới lúc {2}", formatKm(live.km), live.min, formatTime(new Date(now + live.min * 60000).toISOString())) : distM != null ? tr("Còn {0}", formatKm(distM / 1000)) : null;
  const over = st.startsWith("cancelled") || st === "completed" || st === "rated";

  const footer = trip.queued ? <Button title={tr("Về chuyến đang chạy")} onPress={() => (router.canGoBack() ? router.back() : router.replace("/(tabs)"))} />
    : going ? <Button title={tr("Đã đến điểm đón")} loading={busy} onPress={() => post("arrived")} />
    : met && !pickupDone ? <Button title={tr("Chụp ảnh nhận xe")} onPress={() => router.push({ pathname: "/handover", params: { trip: trip.id, ...(overnight ? {} : { go: "1" }) } })} />
    : prepaying ? <SwipeBar title={tr("Vuốt khi đã nhận {0}", formatVnd(due))} loading={busy} onDone={() => run(() => api.post(`/trips/${trip.id}/prepaid`))} />
    : waiting && !met && forOther ? <Button title={tr("Nhập mã 4 số")} onPress={() => { setPin(""); setPinOpen(true); }} />
    : riding && outbound ? <Button title={tr("Đã tới nơi làm việc")} loading={busy} onPress={() => post("errand/arrived")} />
    : riding && working ? <Button title={tr("Xong việc, đưa xe về")} loading={busy} onPress={() => post("errand/done")} />
    : settling && (paid || due <= 0) ? <SwipeBar title={tr("Vuốt để hoàn thành")} loading={busy} onDone={() => settle(null)} />
    : settling ? (
      <>
        <Button title={tr("Khách đã trả {0}", formatVnd(due))} onPress={() => { setOwed(false); setPaid(true); }} />
        <Button variant="danger" title={tr("Khách chưa trả tiền")} onPress={() => { setUnpaid(null); setUnpaidOpen(true); }} />
      </>
    )
    : riding && overnight && !returnDone ? <Button title={tr("Chụp ảnh trả xe")} onPress={() => router.push({ pathname: "/handover", params: { trip: trip.id, phase: "dropoff" } })} />
    : riding && trip.prepaid_at ? <SwipeBar title={tr("Vuốt để hoàn thành")} loading={busy} onDone={() => settle(null)} />
    : riding ? <Button title={errand ? tr("Đã đưa xe về tới nơi") : hourly ? tr("Kết thúc, chốt tiền") : tr("Đã tới nơi")} loading={busy} onPress={() => settle(null)} />
    : over ? <Button title={tr("Về ca làm")} onPress={() => router.replace("/(tabs)")} /> : null;

  return (
    <View style={{ flex: 1, backgroundColor: color.canvas }}>
      <TripMap trip={trip} car={here} carTitle={tr("Bạn")} focus={going || waiting ? "pickup" : "route"} live={live} onBack={() => router.replace("/(tabs)")} />
      <TripSheet ratio={waiting ? 0.7 : 0.58} footer={<>{footer}{going || waiting ? <Button variant="danger" title={tr("Huỷ chuyến")} onPress={() => { setReason(null); setCancelOpen(true); }} /> : null}</>}>
        <View style={{ gap: 4 }}>
          <H1>{title}</H1>
          {sub ? <Text style={type.caption}>{sub}</Text> : null}
        </View>
        {!over && !trip.queued ? <TripSteps errand={errand} hourly={hourly} step={going ? 0 : waiting ? 1 : errand ? (trip.errand_left_at ? 3 : 2) : (near && !hourly) || settling ? 3 : 2} /> : null}
        {error ?? netError ? <Note tone="danger">{error ?? netError}</Note> : null}
        {!tracksAlways && (going || onRoad) ? (
          <>
            <Note tone="danger">{tr("Bật quyền vị trí \"Luôn cho phép\" cho GoAn, không thì mở bản đồ khác là ngừng ghi quãng đường và cước tính thiếu.")}</Note>
            <Button variant="secondary" title={tr("Mở Cài đặt")} onPress={() => { Linking.openSettings().catch(() => undefined); }} />
          </>
        ) : null}

        {waiting && !met && !forOther && !qrToken ? <Note>{tr("Đang lấy mã cho khách quét…")}</Note> : null}
        {waiting && !met && !forOther && qrToken ? (
          <SheetCard style={{ alignItems: "center", gap: 10, paddingVertical: 18 }}>
            <View style={{ padding: 10, borderRadius: 14, backgroundColor: "#FFFFFF" }}><QRCode value={qrToken} size={184} /></View>
            <Text selectable style={{ fontFamily: font.semibold, fontSize: 14, letterSpacing: 0.6, textAlign: "center", color: color.muted }}>{qrToken.slice(0, 16)}{"\n"}{qrToken.slice(16)}</Text>
            <Text style={[type.caption, { textAlign: "center" }]}>{tr("Khách quét đúng mới tới bước chụp ảnh xe.")}</Text>
          </SheetCard>
        ) : null}
        {(riding || st === "completed" || st === "rated") && trip.hire ? <HireCard trip={trip} /> : null}
        {settling || prepaying ? <PayLine label={due <= 0 ? tr("Không thu tiền của khách") : paid ? tr("Đã thu của khách") : byTransfer && !noQr ? tr("Khách chuyển khoản cho bạn") : tr("Thu tiền mặt của khách")} amount={due} discount={trip.due_discount} /> : null}
        {(settling || prepaying) && !paid && due > 0 && !byTransfer && !showQr ? <Button variant="secondary" title={tr("Khách muốn chuyển khoản")} onPress={() => setShowQr(true)} /> : null}
        {(settling || prepaying) && !paid && due > 0 && (byTransfer || showQr) ? <TransferCard key={trip.amount_due} api={api} tripId={trip.id} role="driver" onAddAccount={() => router.push("/bank")} onMissing={setNoQr} /> : null}
        {settling && due <= 0 ? <P muted>{tr("Ưu đãi đã trả hết chuyến này, bạn không cần thu tiền.")}</P> : null}
        {!over && trip.errand_note ? <Note>{tr("Khách dặn: {0}", trip.errand_note)}</Note> : null}
        {!over && trip.key_spot ? <Note>{tr("Để chìa khoá: {0}", trip.key_spot)}</Note> : null}
        {riding && (outbound || working) ? <P muted>{tr("Khách tự trả phí cho nơi làm, bạn không ứng tiền. Chỉ dùng xe cho đúng việc này.")}</P> : null}
        {met && !pickupDone ? <P muted>{tr("Bốn góc xe, đồng hồ km và mức xăng. Ảnh bảo vệ bạn nếu có tranh chấp về vết xước.")}</P> : null}

        {rider && !over ? (
          <PersonCard who={rider} role="rider" tripId={trip.id} onChat={openChat}>
            {trip.vehicle_model ? (
              <View style={{ flexDirection: "row", alignItems: "center", gap: 10, paddingTop: 12, borderTopWidth: 1, borderTopColor: color.line }}>
                <Icon name="car" size={20} color={color.muted} />
                <View style={{ flex: 1 }}>
                  <Text numberOfLines={1} style={type.bodyStrong}>{trip.vehicle_model}</Text>
                  <Text style={type.caption}>{trip.vehicle_gearbox === "manual" ? tr("Số sàn") : tr("Số tự động")}</Text>
                </View>
                {trip.vehicle_plate ? <View style={s.plate}><Text style={s.plateText}>{trip.vehicle_plate}</Text></View> : null}
              </View>
            ) : null}
          </PersonCard>
        ) : null}

        {!over ? (
          <QuickActions items={[
            ...(settling ? [{ icon: "rotate-ccw" as const, label: tr("Chưa tới, chạy tiếp"), onPress: () => run(() => api.del(`/trips/${trip.id}/payment-due`)) }] : []),
            ...((going && !trip.queued) || (riding && !working && !settling) ? [{ icon: "navigation" as const, label: hourly && riding ? tr("Chỉ đường về") : tr("Chỉ đường"), onPress: navigate }] : []),
            ...(prepaying ? [{ icon: "camera" as const, label: tr("Chụp lại ảnh"), onPress: () => router.push({ pathname: "/handover", params: { trip: trip.id } }) }] : []),
            { icon: "sos" as const, label: "SOS", danger: true, onPress: () => router.push({ pathname: "/sos", params: { trip: trip.id } }) },
          ]} />
        ) : null}
        {SIM && ((going && !trip.queued) || (riding && !working && !settling)) ? <Button variant="secondary" title={sim ?? (going ? tr("Giả lập chạy tới điểm đón") : tr("Giả lập chở khách tới nơi"))} disabled={!!sim} onPress={simulateDrive} /> : null}

        {next && riding ? (
          <SheetCard style={{ gap: 10 }}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
              <View style={{ flex: 1, gap: 2 }}>
                <Text style={type.bodyStrong}>{tr("Chuyến tiếp theo đã giữ")}</Text>
                <Text numberOfLines={2} style={type.caption}>{tr("Đón: {0}", next.pickup_address ?? tr("điểm đón"))}</Text>
              </View>
              <Button variant="secondary" title={tr("Xem")} onPress={() => router.push(`/trip/${next.id}`)} />
            </View>
          </SheetCard>
        ) : null}
        {!over ? <SheetCard><RouteLines from={trip.pickup_address ?? tr("Điểm đón")} to={tripPlace(trip) ?? tr("Điểm đến")} back={errand} /><Text style={type.caption}>{trip.prepaid_at ? tr("Khách đã trả trước") : overnight ? tr("Khách trả lúc giao xe") : (settling ? due : paidAmount(trip)) <= 0 ? tr("Ưu đãi trả hết chuyến này, bạn không cần thu tiền") : byTransfer && !noQr ? tr("Khách chuyển khoản khi tới nơi") : tr("Khách trả tiền mặt khi tới nơi")}</Text></SheetCard> : null}
        {riding && !settling && !near && (!errand || !!trip.errand_left_at) ? <P muted>{hourly ? tr("Bấm Kết thúc là dừng tính giờ. Dừng ở chỗ khác thì chọn lý do.") : tr("Kết thúc khi còn cách điểm đến dưới 300 m. Khách xuống chỗ khác thì vẫn bấm Đã tới nơi rồi chọn lý do.")}</P> : null}
        {st === "completed" || st === "rated" ? (
          <>
            <SheetCard><RouteLines from={trip.pickup_address ?? tr("Điểm đón")} to={tripPlace(trip) ?? tr("Điểm đến")} back={errand} /></SheetCard>
            <PayLine label={paidAmount(trip) > 0 ? tr("Thu của khách") : tr("Không thu tiền của khách")} amount={paidAmount(trip)} />
            {trip.prepaid_at || paidAmount(trip) <= 0 ? null : <TransferCard api={api} tripId={trip.id} role="driver" onAddAccount={() => router.push("/bank")} />}
          </>
        ) : null}
        {st === "cancelled_by_rider" && Number(trip.cancellation_fee) > 0 ? <P muted>{tr("Khách chịu phí huỷ")} {formatVnd(trip.cancellation_fee)}</P> : null}
      </TripSheet>

      <ReasonSheet open={cancelOpen} onClose={() => setCancelOpen(false)} title={tr("Huỷ chuyến?")}
        note={waiting ? tr("Gọi khách trước khi huỷ. Huỷ nhiều lần trong ngày sẽ bị xem xét.") : tr("Chuyến sẽ được chuyển cho tài xế khác. Huỷ nhiều lần trong ngày sẽ bị xem xét.")}
        reasons={waiting ? CANCEL_AT_PICKUP : CANCEL_BEFORE} value={reason} onChange={setReason} keep={tr("Giữ chuyến")} confirm={tr("Huỷ chuyến")} busy={busy} onConfirm={cancel} />
      <ReasonSheet open={!!farNote} onClose={() => setFarNote(null)} title={tr("Kết thúc ở đây?")}
        note={`${farNote ?? ""}. ${tr("Chọn lý do nếu khách đồng ý kết thúc ở đây. GoAn sẽ xem lại chuyến này trước khi bạn rút tiền.")}`}
        reasons={FAR_REASONS} value={farReason} onChange={setFarReason} keep={tr("Chạy tiếp")} confirm={tr("Kết thúc chuyến")} busy={busy} onConfirm={() => settle(farReason)} />
      <ReasonSheet open={unpaidOpen} onClose={() => setUnpaidOpen(false)} title={tr("Khách chưa trả tiền?")}
        note={tr("Chuyến vẫn kết thúc và GoAn nhận báo cáo để liên hệ khách. Chỉ chọn khi bạn chưa cầm được tiền.")}
        reasons={UNPAID} value={unpaid} onChange={setUnpaid} keep={tr("Quay lại thu tiền")} confirm={tr("Kết thúc và báo GoAn")} busy={busy} onConfirm={finishUnpaid} />
      <BottomSheet open={pinOpen} onClose={() => setPinOpen(false)} title={tr("Mã của người đi")} note={tr("Hỏi người đi mã 4 số trong tin nhắn GoAn. Nhập sai 5 lần thì chuyến bị khoá.")}>
        <TextInput value={pin} onChangeText={(v) => setPin(v.replace(/\D/g, "").slice(0, 4))} keyboardType="number-pad" autoFocus maxLength={4} accessibilityLabel={tr("Mã 4 số")}
          style={{ fontFamily: font.bold, fontSize: 40, letterSpacing: 18, textAlign: "center", paddingVertical: 12, borderRadius: 16, backgroundColor: color.field, color: color.text }} />
        {error ? <Note tone="danger">{error}</Note> : null}
        <Button title={tr("Xác nhận mã")} disabled={pin.length !== 4} loading={busy} onPress={() => run(async () => {
          await api.post(`/trips/${trip.id}/verify-pin`, { pin, ...((await reportSpot(trip.id, here, simming.current)) ?? {}) });
          setPinOpen(false);
        })} />
      </BottomSheet>
    </View>
  );
}
