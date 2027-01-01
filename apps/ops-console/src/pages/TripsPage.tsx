import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { useSearchParams } from "react-router-dom";
import { useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Messages, type ChatMessage } from "@/components/Messages";
import { TRIP_STATUS as TEN_TRANG_THAI, when } from "@/lib";
import { RouteMap } from "@/components/RouteMap";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";

function asList<T>(value: unknown): T[] {
  return Array.isArray(value) ? (value as T[]) : [];
}

interface OpsTrip {
  id: string;
  status: string;
  rider_id: string;
  driver_id: string | null;
  distance_km: string | null;
  final_fare: string | null;
  estimated_fare: string | null;
  driver_payout: string | null;
  requested_at: string | null;
  completed_at: string | null;
  cancelled_at?: string | null;
  cancellation_reason?: string | null;
  pickup_address?: string | null;
  dropoff_address?: string | null;
  service?: string;
  errand_type?: string | null;
  errand_note?: string | null;
  errand_overnight?: boolean;
  prepaid_at?: string | null;
  waiting_fee?: string;
  hire?: { minutes: number; price: string; overtime_minutes: number; overtime_fee: string } | null;
  stop_address?: string | null;
  pickup_lat?: number | null;
  pickup_lng?: number | null;
  dropoff_lat?: number | null;
  dropoff_lng?: number | null;
  vehicle_model?: string | null;
  vehicle_plate?: string | null;
  rider_name?: string | null;
  rider_phone_masked?: string | null;
  driver_name?: string | null;
  driver_phone_masked?: string | null;
}

interface NearbyDriver {
  driver_id: string;
  name: string | null;
  phone_masked: string | null;
  distance_km: string;
  old_app?: boolean;
}

interface GpsPoint {
  lat: number;
  lng: number;
  recorded_at: string;
}

const VIEC: Record<string, string> = { inspection: "Đăng kiểm", maintenance: "Bảo dưỡng", wash: "Rửa xe", charging: "Sạc điện" };

function errandLabel(t: OpsTrip): string | null {
  if (t.hire) return `Thuê ${t.hire.minutes / 60} giờ, kết thúc ở ${t.dropoff_lat === t.pickup_lat && t.dropoff_lng === t.pickup_lng ? "chỗ đón" : t.dropoff_address ?? "—"}`;
  if (t.service !== "errand") return null;
  return `${t.errand_overnight ? "Sạc qua đêm" : VIEC[t.errand_type ?? ""] ?? "Đưa xe đi việc"}: ${t.stop_address ?? "—"} (trả xe về chỗ đón)`;
}

const TRANG_THAI_XAU = ["cancelled_by_rider", "cancelled_by_driver", "no_driver_found"];

function vnd(value: string | null): string {
  if (!value) return "—";
  return `${Number(value).toLocaleString("vi-VN")}đ`;
}

interface Handover {
  phase: "pickup" | "dropoff";
  photo_urls: string[];
  odometer_km: number | null;
  fuel_level: string | null;
  belongings: string | null;
  note: string | null;
  submitted_at: string;
  rider_status: string;
  rider_note: string | null;
}

const RIDER_STATUS: Record<string, string> = { pending: "Khách chưa phản hồi", confirmed: "Khách đã xác nhận", disputed: "Khách khiếu nại" };

const DANG_TIM = ["matching", "no_driver_found"];
const HUY_DUOC = ["requested", "matching", "matched", "driver_arriving", "no_driver_found"];

export function TripsPage() {
  const { can } = useAuth();
  const [status, setStatus] = useState("");
  const [url] = useSearchParams();
  const linked = url.get("q") ?? "";
  const [search, setSearch] = useState(linked);
  const [query, setQuery] = useState(linked);
  const [rows, setRows] = useState<OpsTrip[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<OpsTrip | null>(null);

  const turn = useRef(0);
  const more = useRef(false);

  const params = useCallback((next?: string) => {
    const q = new URLSearchParams({ limit: "25" });
    if (status) q.set("status", status);
    if (query) q.set("q", query);
    if (next) q.set("cursor", next);
    return q;
  }, [status, query]);

  const load = useCallback(async () => {
    const mine = ++turn.current;
    try {
      const page = await api.get<{ items: OpsTrip[]; next_cursor: string | null }>(`/ops/trips?${params()}`);
      if (mine !== turn.current) return;
      setRows(asList<OpsTrip>(page.items));
      setCursor(page.next_cursor);
      if (linked.length > 30 && query === linked) setOpen((cur) => cur ?? page.items[0] ?? null);
      setError("");
    } catch (err) {
      if (mine === turn.current) setError(err instanceof Error ? err.message : "Không tải được danh sách chuyến");
    }
  }, [params, linked, query]);

  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    const t = setTimeout(() => setQuery(search.trim()), 350);
    return () => clearTimeout(t);
  }, [search]);

  async function loadMore() {
    if (!cursor || more.current) return;
    more.current = true;
    const mine = turn.current;
    try {
      const page = await api.get<{ items: OpsTrip[]; next_cursor: string | null }>(`/ops/trips?${params(cursor)}`);
      if (mine !== turn.current) return;
      setRows((prev) => [...prev, ...asList<OpsTrip>(page.items)]);
      setCursor(page.next_cursor);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải thêm được");
    } finally {
      more.current = false;
    }
  }

  return (
    <>
      {open && <TripPanel key={open.id} trip={open} canAssign={can("trip:trip:assign")} canCancel={can("trip:trip:cancel")} onClose={() => setOpen(null)} onChanged={(t) => { setOpen(t); void load(); }} />}
      <Head note={rows.length ? `${rows.length} chuyến${query || status ? " khớp" : ""}${cursor ? " mới nhất, bấm Tải thêm để xem cũ hơn" : ""}` : ""} />
      <ErrorText>{error}</ErrorText>
      <Card>
        <div className="tools">
          <input className="search long" type="search" aria-label="Tìm chuyến" placeholder="Số điện thoại, mã chuyến hoặc địa chỉ" value={search} onChange={(e) => setSearch(e.target.value)} />
          <select aria-label="Lọc trạng thái" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Tất cả trạng thái</option>
            {Object.entries(TEN_TRANG_THAI).filter(([k]) => k !== "qr_verified").map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        {rows.length === 0 ? (
          <Empty>{query || status ? "Không có chuyến nào khớp." : "Chưa có chuyến nào. Khách đặt trong app thì chuyến hiện ở đây, kèm bản đồ, tin nhắn và ảnh xe."}</Empty>
        ) : (
          <>
            <div className="stack"><div className="table-wrap"><table>
              <thead><tr><th>Mã</th><th>Trạng thái</th><th>Lộ trình</th><th>Khách</th><th>Tài xế</th><th className="num">Cước</th><th className="num">Lúc đặt</th><th /></tr></thead>
              <tbody>{rows.map((t) => (
                <tr key={t.id}>
                  <td className="mono nowrap">{t.id.slice(0, 8)}</td>
                  <td>
                    <TripBadge status={t.status} />
                  </td>
                  <td className="route-cell wrap">
                    <span>{t.pickup_address ?? "—"}</span>
                    <span>{errandLabel(t) ?? t.dropoff_address ?? "—"}</span>
                  </td>
                  <td className="nowrap" data-l="Khách"><Who name={t.rider_name} phone={t.rider_phone_masked} /></td>
                  <td className="nowrap" data-l="Tài xế"><Who name={t.driver_name} phone={t.driver_phone_masked} /></td>
                  <td className="num nowrap" data-l="Cước">{vnd(t.final_fare ?? t.estimated_fare)}</td>
                  <td className="num muted small nowrap" data-l="Lúc đặt">{when(t.requested_at)}</td>
                  <td><div className="actions one-line"><Button onClick={() => { setOpen(t); window.scrollTo({ top: 0 }); }}>Mở</Button></div></td>
                </tr>
              ))}</tbody>
            </table></div></div>
            {cursor && <button type="button" className="more" onClick={() => void loadMore()}>Tải thêm</button>}
          </>
        )}
      </Card>
    </>
  );
}

function TripBadge({ status }: { status: string }) {
  return <Badge kind={TRANG_THAI_XAU.includes(status) ? "bad" : ["completed", "rated"].includes(status) ? "ok" : "warn"}>{TEN_TRANG_THAI[status] ?? status}</Badge>;
}

function Who({ name, phone }: { name?: string | null; phone?: string | null }) {
  if (!name) return <span className="muted">—</span>;
  return <><div>{name}</div><div className="muted small">{phone}</div></>;
}

function TripPanel({ trip, canAssign, canCancel, onClose, onChanged }: { trip: OpsTrip; canAssign: boolean; canCancel: boolean; onClose: () => void; onChanged: (t: OpsTrip) => void }) {
  const ask = useAsk();
  const { can } = useAuth();
  const [gps, setGps] = useState<GpsPoint[]>([]);
  const [talk, setTalk] = useState<ChatMessage[] | null | undefined>(undefined);
  const [handover, setHandover] = useState<Handover[]>([]);
  const [drivers, setDrivers] = useState<NearbyDriver[] | null>(null);
  const [picked, setPicked] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const assignable = canAssign && DANG_TIM.includes(trip.status);
  const cancellable = canCancel && HUY_DUOC.includes(trip.status);

  useEffect(() => {
    api.get<GpsPoint[]>(`/ops/trips/${trip.id}/gps`).then((p) => setGps(asList<GpsPoint>(p))).catch(() => setGps([]));
    api.get<Handover[]>(`/ops/safety/trips/${trip.id}/handover`).then((h) => setHandover(asList<Handover>(h))).catch(() => setHandover([]));
  }, [trip.id, trip.status]);
  useEffect(() => {
    if (assignable) api.get<NearbyDriver[]>(`/ops/trips/${trip.id}/nearby-drivers`).then((d) => setDrivers(asList<NearbyDriver>(d))).catch(() => setDrivers([]));
  }, [assignable, trip.id]);

  async function act(path: string, body: Record<string, string>) {
    setBusy(true);
    setError("");
    try {
      onChanged(await api.post<OpsTrip>(`/ops/trips/${trip.id}/${path}`, body));
      setReason("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thực hiện được");
    } finally {
      setBusy(false);
    }
  }

  async function readTalk() {
    setTalk(null);
    try {
      const found = await api.get<{ id: string; kind: string }[]>(`/ops/chat/search?trip_id=${trip.id}`);
      const c = found.find((x) => x.kind === "trip") ?? found[0];
      setTalk(c ? await api.get<ChatMessage[]>(`/ops/chat/conversations/${c.id}/messages`) : []);
    } catch (err) {
      setTalk(undefined);
      setError(err instanceof Error ? err.message : "Không đọc được tin nhắn");
    }
  }

  const at = (lat?: number | null, lng?: number | null) => (lat != null && lng != null ? { lat, lng } : null);
  const ready = reason.trim().length >= 5;
  return (
    <Card title={`Chuyến ${trip.id.slice(0, 8)}`} action={<Button onClick={onClose}>Đóng</Button>}>
      <div className="trip-panel">
        <div>
          <dl className="facts">
            <dt>Trạng thái</dt><dd><TripBadge status={trip.status} /></dd>
            <dt>Đón</dt><dd>{trip.pickup_address ?? "—"}</dd>
            <dt>Đến</dt><dd>{errandLabel(trip) ?? trip.dropoff_address ?? "—"}</dd>
            {trip.errand_note ? <><dt>Khách dặn</dt><dd>{trip.errand_note}</dd></> : null}
            <dt>Khách</dt><dd>{trip.rider_name ?? "—"} <span className="muted">{trip.rider_phone_masked}</span></dd>
            <dt>Tài xế</dt><dd>{trip.driver_name ?? "—"} <span className="muted">{trip.driver_phone_masked}</span></dd>
            <dt>Xe</dt><dd>{trip.vehicle_model ? `${trip.vehicle_model}, ${trip.vehicle_plate ?? "chưa có biển số"}` : "—"}</dd>
            <dt>Cước</dt><dd>{vnd(trip.final_fare ?? trip.estimated_fare)}{trip.final_fare ? "" : " (ước tính)"}{trip.driver_payout ? `, tài xế nhận ${vnd(trip.driver_payout)}` : ""}</dd>
            {trip.hire ? <><dt>Gói</dt><dd>{vnd(trip.hire.price)}{trip.hire.overtime_minutes ? `, quá ${trip.hire.overtime_minutes} phút thêm ${vnd(trip.hire.overtime_fee)}` : ""}{Number(trip.waiting_fee ?? 0) > 0 ? `, chờ ở điểm đón thêm ${vnd(trip.waiting_fee ?? null)}` : ""}</dd></> : null}
            {trip.errand_overnight ? <><dt>Trả trước</dt><dd>{trip.prepaid_at ? when(trip.prepaid_at) : "Chưa"}</dd></> : null}
            <dt>Quãng đường</dt><dd>{trip.distance_km ? `${Number(trip.distance_km).toLocaleString("vi-VN")} km` : "—"}</dd>
            <dt>Lúc đặt</dt><dd>{when(trip.requested_at)}</dd>
            {trip.completed_at ? <><dt>Lúc xong</dt><dd>{when(trip.completed_at)}</dd></> : null}
            {trip.cancelled_at ? <><dt>Lúc huỷ</dt><dd>{when(trip.cancelled_at)}</dd></> : null}
            {trip.cancellation_reason ? (<><dt>Lý do huỷ</dt><dd>{trip.cancellation_reason}</dd></>) : null}
          </dl>
          {(assignable || cancellable) && (
            <div className="trip-act">
              {assignable && (
                drivers === null ? <p className="muted small">Đang tìm tài xế rảnh gần điểm đón…</p>
                : drivers.length === 0 ? <p className="muted small">Không có tài xế nào đang rảnh trong 12 km.</p>
                : (
                  <>
                  <select aria-label="Chọn tài xế" value={picked} onChange={(e) => setPicked(e.target.value)}>
                    <option value="">Chọn tài xế để gán</option>
                    {drivers.map((d) => <option key={d.driver_id} value={d.driver_id} disabled={d.old_app}>{`${d.name ?? "Tài xế"} (${d.phone_masked}), cách ${Number(d.distance_km).toLocaleString("vi-VN")} km${d.old_app ? ", app bản cũ" : ""}`}</option>)}
                  </select>
                  {drivers.some((d) => d.old_app) ? <p className="muted small">App bản cũ chưa chạy được thuê theo giờ và sạc qua đêm nên không gán được. Nhờ tài xế cập nhật rồi mở lại app.</p> : null}
                  </>
                )
              )}
              <input aria-label="Lý do" placeholder="Lý do, ví dụ: khách gọi tổng đài" value={reason} onChange={(e) => setReason(e.target.value)} />
              <div className="actions">
                {assignable && <Button kind="primary" disabled={busy || !ready || !picked} onClick={() => void act("desk-assign", { driver_id: picked, reason: reason.trim() })}>Gán tài xế</Button>}
                {cancellable && <Button kind="danger" disabled={busy || !ready} onClick={async () => { if ((await ask({ title: "Huỷ chuyến này thay khách?", body: "Khách và tài xế nhận thông báo ngay.", confirm: "Huỷ chuyến", danger: true })) !== null) void act("desk-cancel", { reason: reason.trim() }); }}>Huỷ hộ khách</Button>}
              </div>
              <ErrorText>{error}</ErrorText>
            </div>
          )}
        </div>
        <div>
          <RouteMap points={gps} pickup={at(trip.pickup_lat, trip.pickup_lng)} dropoff={at(trip.dropoff_lat, trip.dropoff_lng)} />
          <p className="foot">{gps.length ? `${gps.length} điểm GPS, từ ${when(gps[0]!.recorded_at)} tới ${when(gps[gps.length - 1]!.recorded_at)}` : "Chưa có điểm GPS nào."}</p>
        </div>
      </div>
      {can("support:conversation:read_all") ? (
        <section className="part">
          <h3>Tin nhắn khách và tài xế</h3>
          {talk === undefined ? <Button onClick={() => void readTalk()}>Xem tin nhắn</Button> : <Messages items={talk} right={(m) => m.sender_user_id === trip.driver_id} />}
        </section>
      ) : null}
      {handover.map((h) => (
        <section key={h.phase} className="part">
          <h3>
            {h.phase === "pickup" ? "Ảnh lúc nhận xe" : "Ảnh lúc trả xe"}, {when(h.submitted_at)}{" "}
            <Badge kind={h.rider_status === "disputed" ? "bad" : h.rider_status === "confirmed" ? "ok" : "muted"}>{RIDER_STATUS[h.rider_status] ?? h.rider_status}</Badge>
          </h3>
          <div className="handover-photos">
            {h.photo_urls.map((u) => (
              <a key={u} href={u} target="_blank" rel="noreferrer"><img src={u} alt="Ảnh xe" loading="lazy" /></a>
            ))}
          </div>
          <dl className="facts">
            <dt>Số km</dt><dd>{h.odometer_km?.toLocaleString("vi-VN") ?? "—"}</dd>
            <dt>Mức xăng</dt><dd>{h.fuel_level ?? "—"}</dd>
            <dt>Đồ trong xe</dt><dd>{h.belongings ?? "—"}</dd>
            <dt>Ghi chú tài xế</dt><dd>{h.note ?? "—"}</dd>
            {h.rider_note ? (<><dt>Khách phản hồi</dt><dd>{h.rider_note}</dd></>) : null}
          </dl>
        </section>
      ))}
    </Card>
  );
}
