import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { useAsk } from "@/components/Ask";
import { toast } from "@/components/toast";
import { useCounts } from "@/counts";
import { message, utc } from "@/lib";
import { LiveMap, type Car, type Kind, type LiveMapHandle, type Pin, type Spot } from "@/live/LiveMap";
import type { LngLat } from "@/live/gl";
import { useFleet, type FleetDriver, type FleetTrip, type Waiting } from "@/live/useFleet";
import type { SafetyAlert } from "./SafetyPage";

const KINDS: Record<Kind, string> = { cho: "Đang chở khách", don: "Đang tới đón", ranh: "Đang rảnh", mat: "Mất tín hiệu", sos: "SOS" };
const NOT_MET = ["matched", "driver_arriving"];
const TRACK_MS = 5000;

interface Track { trail: { lat: number; lng: number; at: string }[]; route: [number, number][]; target: "pickup" | "stop" | "dropoff" | null; remaining_km: string | null; eta_minutes: number | null }
interface People { rider_id: string; driver_id: string | null; rider_name: string | null; vehicle_model: string | null; vehicle_plate: string | null }
interface Nearby { driver_id: string; name: string | null; phone_masked: string | null; distance_km: string }

const km = (v: string | number) => `${Number(v).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} km`;
const clock = (ms: number) => { const s = Math.max(0, Math.floor(ms / 1000)); return s < 3600 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}` : `${Math.floor(s / 3600)} giờ ${Math.floor((s % 3600) / 60)} phút`; };
const since = (ms: number) => { const s = Math.max(0, Math.round(ms / 1000)); return s < 5 ? "vừa xong" : s < 90 ? `${s} giây trước` : s < 5400 ? `${Math.round(s / 60)} phút trước` : `${Math.round(s / 3600)} giờ trước`; };
const hour = (ms: number) => new Date(ms).toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit" });
const point = (lat: number | null, lng: number | null): LngLat | null => (lat == null || lng == null ? null : [lng, lat]);

function pinsOf(t: FleetTrip): Pin[] {
  const all = [["pickup", t.pickup_address ?? "Điểm đón", point(t.pickup_lat, t.pickup_lng)], ["stop", t.stop_address ?? "Điểm ghé", point(t.stop_lat, t.stop_lng)], ["dropoff", t.dropoff_address ?? "Điểm đến", t.service === "errand" || (t.hire && t.dropoff_lat === t.pickup_lat && t.dropoff_lng === t.pickup_lng) ? null : point(t.dropoff_lat, t.dropoff_lng)]] as const;
  return all.flatMap(([kind, label, at]) => (at ? [{ kind, label, at }] : []));
}

function useSos() {
  const { can } = useAuth();
  const allowed = can("safety:alert:handle");
  const [alerts, setAlerts] = useState<SafetyAlert[]>([]);
  const load = useCallback(() => (allowed ? api.get<SafetyAlert[]>("/ops/safety/alerts?state=active").then(setAlerts, () => undefined) : Promise.resolve()), [allowed]);
  useEffect(() => {
    void load();
    const t = setInterval(() => void load(), 5000);
    return () => clearInterval(t);
  }, [load]);
  return { alerts, load };
}

export function FleetPage() {
  const map = useRef<LiveMapHandle>(null);
  const { data, live, error, now, signalAt } = useFleet((m) => map.current?.move(m.driver_id, [m.lng, m.lat], Date.parse(m.at)));
  const { alerts, load: reloadSos } = useSos();
  const counts = useCounts();
  const [picked, setPicked] = useState<string | null>(null);
  const [freed, setFreed] = useState<string | null>(null);
  const [follow, setFollow] = useState(true);
  const [muted, setMuted] = useState<Kind[]>([]);
  const [track, setTrack] = useState<{ id: string; data: Track } | null>(null);
  const [sheet, setSheet] = useState(false);
  const [, tick] = useState(0);
  useEffect(() => {
    const t = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, []);

  const time = now();
  const lostAfter = (data?.signal_lost_after ?? 300) * 1000;
  const sosTrips = new Map(alerts.filter((a) => a.trip_id).map((a) => [a.trip_id!, a]));
  const kindOf = (d: FleetDriver): Kind => {
    if (d.trip && sosTrips.has(d.trip.id)) return "sos";
    if (!d.trip?.parked && time - signalAt(d) > lostAfter) return "mat";
    if (!d.trip) return "ranh";
    return NOT_MET.includes(d.trip.status) ? "don" : "cho";
  };
  const drivers = data?.drivers ?? [];
  const kinds = new Map(drivers.map((d) => [d.driver_id, kindOf(d)]));
  const carKey = drivers.map((d) => `${d.driver_id}${kinds.get(d.driver_id)}${d.lat}${d.lng}${d.position_at}`).join() + muted.join();
  const cars = useMemo<Car[]>(() => drivers.filter((d) => !muted.includes(kinds.get(d.driver_id)!) || kinds.get(d.driver_id) === "sos").map((d) => ({ id: d.driver_id, name: d.full_name_masked ?? "Tài xế", kind: kinds.get(d.driver_id)!, label: KINDS[kinds.get(d.driver_id)!], at: point(d.lat, d.lng), time: d.position_at ? Date.parse(d.position_at) : 0 })), [carKey]);
  const waiting = data?.waiting ?? [];
  const waitKey = waiting.map((w) => w.id).join();
  const spots = useMemo<Spot[]>(() => waiting.map((w) => ({ id: w.id, label: `${w.rider_name_masked ?? "Khách"} đang chờ tài xế ở ${w.pickup_address ?? "điểm đón"}`, at: [w.pickup_lng, w.pickup_lat] })), [waitKey]);

  const driver = drivers.find((d) => d.driver_id === picked) ?? null;
  const wait = waiting.find((w) => w.id === picked) ?? null;
  const trip = driver?.trip ?? null;
  const taker = driver ? undefined : drivers.find((d) => picked && d.trip?.id === picked && d.driver_id !== freed)?.driver_id;
  useEffect(() => { if (taker) setPicked(taker); }, [taker]);
  useEffect(() => { if (wait) setFreed(null); }, [wait]);

  useEffect(() => {
    if (!driver?.driver_id) return setTrack(null);
    const id = driver.driver_id;
    let alive = true;
    const load = () => api.get<Track>(`/ops/fleet/${id}/track`).then((t) => { if (alive) setTrack({ id, data: t }); }, () => undefined);
    void load();
    const t = setInterval(load, TRACK_MS);
    return () => { alive = false; clearInterval(t); };
  }, [driver?.driver_id, trip?.id, trip?.status]);

  const path = track && track.id === picked ? track.data : null;
  const route = useMemo<LngLat[]>(() => path?.route.map(([lat, lng]): LngLat => [lng, lat]) ?? [], [path]);
  const trail = useMemo<LngLat[]>(() => path?.trail.map((p): LngLat => [p.lng, p.lat]) ?? [], [path]);
  const pins = trip ? pinsOf(trip) : [];

  function pick(id: string | null) {
    setPicked(id);
    setFollow(true);
    setSheet(false);
    const d = drivers.find((x) => x.driver_id === id);
    const at = d ? point(d.lat, d.lng) : spots.find((s) => s.id === id)?.at;
    if (at) map.current?.centre(at);
  }

  const lost = drivers.filter((d) => d.trip && kinds.get(d.driver_id) === "mat");
  const todo = alerts.length + waiting.length + lost.length + (counts["/support"] ? 1 : 0);
  const tally = (k: Kind) => drivers.filter((d) => kinds.get(d.driver_id) === k).length;

  return (
    <div className={`lv${driver || wait ? " has-pick" : ""}${sheet ? " open" : ""}`}>
      <LiveMap ref={map} cars={cars} spots={spots} pins={pins} route={route} trail={trail} toPickup={path?.target === "pickup"} picked={picked} follow={follow} onPick={pick} onLoose={() => setFollow(false)} />

      <button type="button" className="lv-alarm" hidden={!alerts.length} onClick={() => { setPicked(null); setSheet(true); }}><span role="alert">{alerts.length ? `${alerts.length} cảnh báo SOS đang chờ xử lý` : ""}</span></button>

      <section className="lv-box lv-queue" aria-label="Cần xử lý">
        <button type="button" className="lv-grip" aria-expanded={sheet} onClick={() => setSheet(!sheet)}><b>Cần xử lý</b><span className="count">{todo}</span></button>
        <header><h2>Cần xử lý</h2><small className={live ? "lv-live" : ""}>{live ? "Vị trí tới tức thời" : "Đang nối lại, 5 giây hỏi một lần"}</small></header>
        <div className="lv-scroll">
          <ErrorText>{error}</ErrorText>
          {alerts.map((a) => {
            const d = drivers.find((x) => x.trip && x.trip.id === a.trip_id);
            const body = <><i className="t">{clock(time - utc(a.created_at).getTime())}</i><b>SOS từ {a.raised_by_role === "rider" ? "khách" : "tài xế"} {a.raised_by_name ?? ""}</b><small>{a.status === "open" ? "Chưa có người nhận" : "Đang có người xử lý"}</small></>;
            return d ? <button key={a.id} type="button" className="lv-row sos" onClick={() => pick(d.driver_id)}>{body}</button> : <Link key={a.id} to="/safety" className="lv-row sos">{body}</Link>;
          })}
          {waiting.map((w) => (
            <button key={w.id} type="button" className="lv-row" aria-current={w.id === picked} onClick={() => pick(w.id)}>
              <i className="t">{w.requested_at ? clock(time - utc(w.requested_at).getTime()) : ""}</i><b>{w.rider_name_masked ?? "Khách"} chờ tài xế</b><small>{w.hire_minutes ? `Thuê ${w.hire_minutes / 60} giờ, ` : ""}{w.pickup_address ?? "Chưa rõ địa chỉ"}</small>
            </button>
          ))}
          {lost.map((d) => (
            <button key={d.driver_id} type="button" className="lv-row" aria-current={d.driver_id === picked} onClick={() => pick(d.driver_id)}>
              <i className="t">{signalAt(d) ? clock(time - signalAt(d)) : ""}</i><b>{d.full_name_masked ?? "Tài xế"} mất tín hiệu</b><small>Đang có chuyến với {d.trip?.rider_name_masked ?? "khách"}</small>
            </button>
          ))}
          {counts["/support"] ? <Link to="/support" className="lv-row"><b>{counts["/support"]} phiếu hỗ trợ chờ trả lời</b><small>Mở hộp thư hỗ trợ</small></Link> : null}
          {data && !todo ? <p className="lv-none">Không có việc nào đang chờ.</p> : null}

          <h3>Tài xế đang trực</h3>
          {drivers.map((d) => {
            const k = kinds.get(d.driver_id)!;
            return (
              <button key={d.driver_id} type="button" className="lv-row lv-driver" aria-current={d.driver_id === picked} onClick={() => pick(d.driver_id)}>
                <i className="dot" data-kind={k} /><b>{d.full_name_masked ?? "Tài xế"}</b><small>{d.lat == null ? "Chưa có vị trí" : KINDS[k]}</small>
              </button>
            );
          })}
          {data && !drivers.length ? <p className="lv-none">Chưa có tài xế nào bật nhận chuyến.</p> : null}
        </div>
      </section>

      <div className="lv-box lv-kinds" role="group" aria-label="Lọc theo trạng thái">
        {(Object.keys(KINDS) as Kind[]).map((k) => (
          <button key={k} type="button" {...(k === "sos" ? { disabled: !tally(k), onClick: () => pick(drivers.find((d) => kinds.get(d.driver_id) === "sos")?.driver_id ?? null) } : { "aria-pressed": !muted.includes(k), onClick: () => setMuted((m) => (m.includes(k) ? m.filter((x) => x !== k) : [...m, k])) })}>
            <i className="dot" data-kind={k} /><b>{tally(k)}</b><span>{KINDS[k]}</span>
          </button>
        ))}
      </div>

      {driver ? (
        <DriverPanel key={driver.driver_id} driver={driver} kind={kinds.get(driver.driver_id)!} track={path} signal={signalAt(driver) ? time - signalAt(driver) : null} time={time} follow={follow} alert={trip ? sosTrips.get(trip.id) ?? null : null}
          onFollow={() => { const at = point(driver.lat, driver.lng); if (!follow && at) map.current?.centre(at); setFollow(!follow); }}
          onWhole={() => { setFollow(false); map.current?.frame([...route, ...pins.map((p) => p.at)]); }}
          onReleased={(id) => { setFreed(driver.driver_id); setPicked(id); }} onSos={reloadSos} onClose={() => setPicked(null)} />
      ) : wait ? <WaitPanel key={wait.id} wait={wait} time={time} onAssigned={(id) => setPicked(id)} onClose={() => setPicked(null)} /> : null}
    </div>
  );
}

function Panel({ title, sub, onClose, children }: { title: string; sub: ReactNode; onClose: () => void; children: ReactNode }) {
  return (
    <section className="lv-box lv-trip" aria-label={title}>
      <header><div><h2>{title}</h2><small>{sub}</small></div><button type="button" className="x" aria-label="Đóng" onClick={onClose}>×</button></header>
      {children}
    </section>
  );
}

function Call({ userId, who, trip }: { userId: string; who: string; trip: string }) {
  const [phone, setPhone] = useState("");
  const [error, setError] = useState("");
  async function reveal() {
    try {
      setPhone((await api.post<{ phone: string }>(`/ops/users/${userId}/reveal-pii`, { reason: `Gọi ${who} từ bản đồ trực ca${trip ? `, chuyến ${trip.slice(0, 8)}` : ""}` })).phone);
    } catch (e) {
      setError(message(e));
    }
  }
  if (phone) return <a className="btn btn-primary" href={`tel:${phone}`}>{phone}</a>;
  return <>{error ? <span className="small error">{error}</span> : null}<button type="button" className="btn" onClick={() => void reveal()}>Gọi {who}</button></>;
}

interface DriverPanelProps { driver: FleetDriver; kind: Kind; track: Track | null; signal: number | null; time: number; follow: boolean; alert: SafetyAlert | null; onFollow: () => void; onWhole: () => void; onReleased: (tripId: string) => void; onSos: () => Promise<unknown>; onClose: () => void }

function DriverPanel({ driver, kind, track, signal, time, follow, alert, onFollow, onWhole, onReleased, onSos, onClose }: DriverPanelProps) {
  const { can } = useAuth();
  const ask = useAsk();
  const [found, setFound] = useState<{ trip: string; people: People } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const trip = driver.trip;
  const seeTrip = can("trip:trip:read_all");
  const phones = can("pii:phone:read");
  useEffect(() => {
    const id = trip?.id;
    if (!id || !seeTrip) return;
    let alive = true;
    void api.get<{ items: People[] }>(`/ops/trips?q=${id}&limit=1`).then((r) => { if (alive && r.items[0]) setFound({ trip: id, people: r.items[0] }); }, () => undefined);
    return () => { alive = false; };
  }, [trip?.id, seeTrip]);
  const people = trip && found?.trip === trip.id ? found.people : null;

  async function run(job: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await job();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  async function release() {
    if (!trip) return;
    const reason = await ask({ title: "Đổi tài xế khác cho chuyến này?", body: "Tài xế hiện tại được báo và không bị tính là huỷ chuyến. Máy tìm người khác ngay, bạn cũng có thể tự gán.", confirm: "Đổi tài xế", danger: true, field: { label: "Lý do", min: 5, quick: ["Tài xế không tới được", "Khách yêu cầu đổi người", "Không liên lạc được tài xế"] } });
    if (reason) await run(async () => { await api.post(`/ops/trips/${trip.id}/desk-release`, { reason }); toast("Đã gỡ tài xế, đang tìm người khác"); onReleased(trip.id); });
  }

  const left = track?.remaining_km == null ? null : Number(track.remaining_km);
  const whole = trip?.distance_km ? Number(trip.distance_km) : 0;
  const done = left != null && whole && track?.target !== "pickup" ? Math.min(1, Math.max(0, 1 - left / whole)) : 0;
  const goal = track?.target === "pickup" ? "tới điểm đón" : track?.target === "stop" ? "tới điểm ghé" : "tới nơi";
  return (
    <Panel title={driver.full_name_masked ?? "Tài xế"} sub={<><i className="dot" data-kind={kind} /> {KINDS[kind]}, {signal == null ? "chưa có tín hiệu" : `tín hiệu ${since(signal)}`}</>} onClose={onClose}>
      {alert ? (
        <div className="lv-sos">
          <b>{alert.raised_by_role === "rider" ? "Khách" : "Tài xế"} bấm SOS lúc {hour(utc(alert.created_at).getTime())}</b>
          {alert.note ? <p>{alert.note}</p> : null}
          <div className="actions">
            {alert.status === "open" ? <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void run(async () => { await api.post(`/ops/safety/alerts/${alert.id}/acknowledge`, { note: null }); await onSos(); toast("Bạn đã nhận xử lý SOS này"); })}>Tôi nhận xử lý</button> : null}
            <Link className="btn" to="/safety">Mở cảnh báo</Link>
          </div>
        </div>
      ) : null}
      {trip ? (
        <>
          <ol className="lv-legs">
            <li data-at="pickup"><small>Đón {people?.rider_name ?? trip.rider_name_masked ?? "khách"}</small>{trip.pickup_address ?? "Chưa rõ địa chỉ"}</li>
            {trip.stop_address ? <li data-at="stop"><small>{trip.errand_overnight ? "Sạc qua đêm" : "Đưa xe đi việc"}</small>{trip.stop_address}</li> : null}
            {trip.service === "errand" ? <li data-at="dropoff"><small>Trả xe</small>Về lại chỗ đón</li> : <li data-at="dropoff"><small>{trip.hire ? `Thuê ${trip.hire.minutes / 60} giờ, kết thúc ở` : "Đến"}</small>{trip.dropoff_address ?? "Chưa rõ địa chỉ"}</li>}
          </ol>
          {trip.hire?.elapsed_seconds ? <p className="lv-line">Đã đi {clock(trip.hire.elapsed_seconds * 1000)}{trip.hire.overtime_minutes ? `, quá ${trip.hire.overtime_minutes} phút` : ""}</p> : null}
          {left != null ? (
            <div className="lv-eta">
              <p><b>{km(left)}</b> nữa {goal}{track?.eta_minutes != null ? <>, khoảng <b>{hour(time + track.eta_minutes * 60_000)}</b></> : null}</p>
              {done && trip.service !== "errand" ? <div className="lv-bar"><i style={{ transform: `scaleX(${done})` }} /></div> : null}
            </div>
          ) : null}
          {people?.vehicle_model ? <p className="lv-line">{people.vehicle_model}, {people.vehicle_plate ?? "chưa có biển số"}</p> : null}
        </>
      ) : <p className="lv-line">Đang chờ chuyến. Đã chạy {driver.total_trips.toLocaleString("vi-VN")} chuyến, khách chấm {Number(driver.rating_avg).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} sao.</p>}
      <ErrorText>{error}</ErrorText>
      <div className="actions lv-act">
        <button type="button" className="btn" aria-pressed={follow} onClick={onFollow}>{follow ? "Đang bám theo xe" : "Bám theo xe"}</button>
        {trip ? <button type="button" className="btn" onClick={onWhole}>Xem cả tuyến</button> : null}
        {phones ? <Call userId={driver.driver_id} who="tài xế" trip={trip?.id ?? ""} /> : null}
        {phones && people && trip ? <Call key={trip.id} userId={people.rider_id} who="khách" trip={trip.id} /> : null}
        {trip && NOT_MET.includes(trip.status) && can("trip:trip:assign") ? <button type="button" className="btn" disabled={busy} onClick={() => void release()}>Đổi tài xế</button> : null}
        {trip && seeTrip ? <Link className="btn" to={`/trips?q=${trip.id}`}>Mở chuyến</Link> : null}
      </div>
    </Panel>
  );
}

function WaitPanel({ wait, time, onAssigned, onClose }: { wait: Waiting; time: number; onAssigned: (driverId: string) => void; onClose: () => void }) {
  const { can } = useAuth();
  const ask = useAsk();
  const [near, setNear] = useState<Nearby[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const assign = can("trip:trip:assign");
  useEffect(() => {
    if (!assign) return;
    let alive = true;
    const load = () => api.get<Nearby[]>(`/ops/trips/${wait.id}/nearby-drivers`).then((r) => { if (alive) setNear(r); }, (e) => { if (alive) setError(message(e)); });
    void load();
    const t = setInterval(load, 10_000);
    return () => { alive = false; clearInterval(t); };
  }, [assign, wait.id]);
  async function give(d: Nearby) {
    const reason = await ask({ title: `Gán chuyến cho ${d.name ?? "tài xế này"}?`, body: "Tài xế và khách nhận thông báo ngay.", confirm: "Gán chuyến", field: { label: "Lý do", min: 5, quick: ["Khách gọi tổng đài", "Chờ quá lâu chưa ai nhận", "Tài xế trước không tới được"] } });
    if (!reason) return;
    setBusy(true);
    setError("");
    try {
      await api.post(`/ops/trips/${wait.id}/desk-assign`, { driver_id: d.driver_id, reason });
      toast(`Đã gán chuyến cho ${d.name ?? "tài xế"}`);
      onAssigned(d.driver_id);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Panel title={`${wait.rider_name_masked ?? "Khách"} chờ tài xế`} sub={wait.requested_at ? `Đã chờ ${clock(time - utc(wait.requested_at).getTime())}` : "Đang tìm tài xế"} onClose={onClose}>
      <ol className="lv-legs"><li data-at="pickup"><small>Đón ở</small>{wait.pickup_address ?? "Chưa rõ địa chỉ"}</li></ol>
      <ErrorText>{error}</ErrorText>
      {assign ? (
        <>
          <h3>Tài xế rảnh gần nhất</h3>
          {near === null && !error ? <p className="lv-line">Đang tìm…</p> : null}
          {near && !near.length ? <p className="lv-line">Không có tài xế nào rảnh trong 12 km.</p> : null}
          <ul className="lv-near">
            {near?.map((d) => <li key={d.driver_id}><span><b>{d.name ?? "Tài xế"}</b><small>Cách {km(d.distance_km)}</small></span><button type="button" className="btn btn-primary" disabled={busy} onClick={() => void give(d)}>Gán chuyến</button></li>)}
          </ul>
        </>
      ) : null}
      {can("trip:trip:read_all") ? <div className="actions lv-act"><Link className="btn" to={`/trips?q=${wait.id}`}>Mở chuyến</Link></div> : null}
    </Panel>
  );
}
