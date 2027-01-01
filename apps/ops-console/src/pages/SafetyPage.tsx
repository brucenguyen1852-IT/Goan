import { Link } from "react-router-dom";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Head } from "@/components/Head";
import { ago, when } from "@/lib";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";

export interface SafetyAlert {
  id: string;
  status: "open" | "acknowledged" | "resolved";
  created_at: string;
  acknowledged_at: string | null;
  resolved_at: string | null;
  trip_id: string | null;
  trip_status: string | null;
  pickup_address: string | null;
  dropoff_address: string | null;
  hire_minutes: number | null;
  raised_by_role: "rider" | "driver";
  raised_by_name: string | null;
  raised_by_phone: string | null;
  other_party_name: string | null;
  other_party_phone: string | null;
  lat: number | null;
  lng: number | null;
  note: string | null;
  emergency_phone: string | null;
  handled_note: string | null;
  share_url: string | null;
}

const STATE = { open: "Chưa có người nhận", acknowledged: "Đang xử lý", resolved: "Đã đóng" } as const;
const KIND = { open: "bad", acknowledged: "warn", resolved: "ok" } as const;
const ROLE = { rider: "Khách", driver: "Tài xế" } as const;

function Phone({ v }: { v: string | null }) {
  if (!v) return <>—</>;
  return v.includes("*") ? <span className="mono">{v}</span> : <a className="mono" href={`tel:${v}`}>{v}</a>;
}

export function SafetyPage() {
  const { can } = useAuth();
  const [state, setState] = useState<"active" | "all">("active");
  const [items, setItems] = useState<SafetyAlert[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canHandle = can("safety:alert:handle");

  const load = useCallback(async () => {
    try {
      const rows = await api.get<SafetyAlert[]>(`/ops/safety/alerts?state=${state}`);
      setItems(rows);
      setSelected((cur) => (cur && rows.some((r) => r.id === cur) ? cur : rows[0]?.id ?? null));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [state]);
  useEffect(() => {
    void load();
    const t = setInterval(() => void load(), 10_000);
    return () => clearInterval(t);
  }, [load]);

  useEffect(() => setNote(""), [selected]);

  const item = useMemo(() => items?.find((i) => i.id === selected) ?? null, [items, selected]);

  async function act(path: "acknowledge" | "resolve") {
    if (!item) return;
    setBusy(true);
    try {
      await api.post(`/ops/safety/alerts/${item.id}/${path}`, { note: note.trim() || null });
      setNote("");
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Head note={<b className="bad-text">Nguy hiểm tức thời: gọi 113 trước, ghi chú sau</b>} />
      <ErrorText>{error}</ErrorText>
      <Card>
        <div className="tools">
          <div className="segmented" role="group" aria-label="Lọc cảnh báo">
            <button type="button" aria-pressed={state === "active"} onClick={() => setState("active")}>Chưa đóng</button>
            <button type="button" aria-pressed={state === "all"} onClick={() => setState("all")}>Tất cả</button>
          </div>
          <span className="muted small">{items ? `${items.length} cảnh báo` : "Đang tải…"}</span>
        </div>
        <div className="review">
          <section className="inbox-list" aria-label="Danh sách cảnh báo">
            <div className="inbox-rows">
              {items && !items.length ? <p className="quiet">{state === "active" ? "Không có cảnh báo nào đang mở." : "Chưa có cảnh báo nào."}</p> : items?.map((i) => (
                <button key={i.id} type="button" className="ticket" aria-current={i.id === selected} onClick={() => setSelected(i.id)}>
                  <span className="ticket-top"><b>{ROLE[i.raised_by_role]} {i.raised_by_name ?? ""}</b><span className="small muted">{ago(i.created_at)}</span></span>
                  {i.pickup_address ? <span className="ticket-last">{i.pickup_address}</span> : null}
                  <span className="ticket-foot"><Badge kind={KIND[i.status]}>{STATE[i.status]}</Badge></span>
                </button>
              ))}
            </div>
          </section>

          {!item ? (
            <section className="inbox-empty"><Empty>{items ? "Khách hoặc tài xế bấm SOS thì cảnh báo hiện ở đây trong 10 giây, kèm số điện thoại, vị trí và link theo dõi chuyến." : "Đang tải…"}</Empty></section>
          ) : (
            <section className="case" aria-label="Chi tiết cảnh báo">
              <header className="case-head">
                <h2>SOS từ {ROLE[item.raised_by_role].toLowerCase()}, {when(item.created_at)}</h2>
                <Badge kind={KIND[item.status]}>{STATE[item.status]}</Badge>
              </header>
              {item.note ? <p className="case-note">{item.note}</p> : null}
              <dl className="facts">
                <dt>Người bấm</dt>
                <dd>{item.raised_by_name ?? "—"} <Phone v={item.raised_by_phone} /></dd>
                <dt>{item.raised_by_role === "rider" ? "Tài xế" : "Khách"}</dt>
                <dd>{item.other_party_name ?? "—"} <Phone v={item.other_party_phone} /></dd>
                <dt>Người liên hệ khẩn cấp</dt>
                <dd><Phone v={item.emergency_phone} /></dd>
                <dt>Vị trí lúc bấm</dt>
                <dd>{item.lat != null && item.lng != null ? <a href={`https://maps.google.com/?q=${item.lat},${item.lng}`} target="_blank" rel="noreferrer">{item.lat.toFixed(5)}, {item.lng.toFixed(5)}</a> : "Không có"}</dd>
                <dt>Theo dõi trực tiếp</dt>
                <dd>{item.share_url ? <a href={item.share_url} target="_blank" rel="noreferrer">Mở bản đồ chuyến</a> : "—"}</dd>
                <dt>Chuyến</dt>
                <dd>{item.trip_id ? <Link to={`/trips?q=${item.trip_id}`}>Mở chuyến</Link> : "—"} {item.pickup_address ?? ""}{item.hire_minutes ? `, thuê ${item.hire_minutes / 60} giờ` : item.dropoff_address ? ` đến ${item.dropoff_address}` : ""}</dd>
                {item.handled_note ? (<><dt>Ghi chú xử lý</dt><dd>{item.handled_note}</dd></>) : null}
              </dl>
              {item.raised_by_phone?.includes("*") ? <p className="hint">Số điện thoại bị che vì tài khoản của bạn không có quyền xem số điện thoại. Nhờ Boss gọi lại.</p> : null}

              {item.status !== "resolved" && canHandle ? (
                <div className="decide">
                  <label>
                    Ghi chú
                    <textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Ví dụ: đã gọi khách lúc 23:14, khách an toàn, tài xế đã đưa về nhà" />
                  </label>
                  <div className="actions">
                    {item.status === "open" ? <Button kind="primary" disabled={busy} onClick={() => void act("acknowledge")}>Tôi nhận xử lý</Button> : null}
                    <Button disabled={busy || note.trim().length < 5} onClick={() => void act("resolve")}>Đóng cảnh báo</Button>
                  </div>
                  <p className="hint">Đóng cần ghi rõ đã xử lý thế nào. Phiếu hỗ trợ khẩn đi kèm vẫn nằm ở mục Hỗ trợ.</p>
                </div>
              ) : null}
            </section>
          )}
        </div>
      </Card>
    </>
  );
}
