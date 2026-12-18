/**
 * Cảnh báo SOS từ app khách và app tài xế.
 *
 * Quy trình người trực: nhận (để đồng nghiệp biết đã có người lo) → gọi người bấm SOS, gọi bên
 * còn lại của chuyến, gọi 113 nếu cần → đóng kèm ghi chú đã xử lý thế nào.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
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

const when = (iso: string) => new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
const ago = (iso: string) => {
  const m = Math.max(0, Math.round((Date.now() - new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`).getTime()) / 60000));
  return m < 1 ? "vừa xong" : m < 60 ? `${m} phút trước` : `${Math.floor(m / 60)} giờ trước`;
};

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
  const canHandle = can("support:ticket:write");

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
      <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
        <div className="segmented" role="group" aria-label="Lọc cảnh báo">
          <button aria-pressed={state === "active"} onClick={() => setState("active")}>Chưa đóng</button>
          <button aria-pressed={state === "all"} onClick={() => setState("all")}>Tất cả</button>
        </div>
        <span className="muted small">Tự làm mới mỗi 10 giây. Nguy hiểm tức thời: gọi 113 trước, ghi chú sau.</span>
      </div>
      <ErrorText>{error}</ErrorText>

      <div className="risk">
        <Card title={items ? `${items.length} cảnh báo` : "Đang tải…"}>
          {items && !items.length ? (
            <Empty>{state === "active" ? "Không có cảnh báo nào đang mở." : "Chưa có cảnh báo nào."}</Empty>
          ) : (
            <div className="risk-list" style={{ margin: "0 -20px -18px" }}>
              {items?.map((i) => (
                <button key={i.id} aria-current={i.id === selected} onClick={() => setSelected(i.id)}>
                  <span className="k">{ROLE[i.raised_by_role]} {i.raised_by_name ?? ""}</span>
                  <span className="s"><Badge kind={KIND[i.status]}>{STATE[i.status]}</Badge></span>
                  <span className="d">{ago(i.created_at)}{i.pickup_address ? ` · ${i.pickup_address}` : ""}</span>
                </button>
              ))}
            </div>
          )}
        </Card>

        <Card title={item ? `SOS từ ${ROLE[item.raised_by_role].toLowerCase()} · ${when(item.created_at)}` : "Chi tiết"}>
          {!item ? (
            <Empty>Chọn một cảnh báo ở danh sách bên trái.</Empty>
          ) : (
            <>
              {item.note ? <p style={{ marginTop: 0 }}>{item.note}</p> : null}
              <dl className="facts">
                <dt>Người bấm</dt>
                <dd>{item.raised_by_name ?? "—"} · <Phone v={item.raised_by_phone} /></dd>
                <dt>{item.raised_by_role === "rider" ? "Tài xế" : "Khách"}</dt>
                <dd>{item.other_party_name ?? "—"} · <Phone v={item.other_party_phone} /></dd>
                <dt>Người liên hệ khẩn cấp</dt>
                <dd><Phone v={item.emergency_phone} /></dd>
                <dt>Vị trí lúc bấm</dt>
                <dd>{item.lat != null && item.lng != null ? <a href={`https://maps.google.com/?q=${item.lat},${item.lng}`} target="_blank" rel="noreferrer">{item.lat.toFixed(5)}, {item.lng.toFixed(5)}</a> : "Không có"}</dd>
                <dt>Theo dõi trực tiếp</dt>
                <dd>{item.share_url ? <a href={item.share_url} target="_blank" rel="noreferrer">Mở bản đồ chuyến</a> : "—"}</dd>
                <dt>Chuyến</dt>
                <dd><span className="mono">{item.trip_id?.slice(0, 8) ?? "—"}</span> {item.pickup_address ?? ""}{item.dropoff_address ? ` → ${item.dropoff_address}` : ""}</dd>
                <dt>Trạng thái</dt>
                <dd><Badge kind={KIND[item.status]}>{STATE[item.status]}</Badge></dd>
                {item.handled_note ? (<><dt>Ghi chú xử lý</dt><dd>{item.handled_note}</dd></>) : null}
              </dl>
              {item.raised_by_phone?.includes("*") ? <p className="hint">Số điện thoại bị che vì tài khoản của bạn không có quyền xem dữ liệu cá nhân. Nhờ trưởng ca gọi lại.</p> : null}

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
                  <p className="hint">Đóng cần ghi rõ đã xử lý thế nào. Phiếu hỗ trợ khẩn đi kèm vẫn nằm ở mục Phiếu hỗ trợ.</p>
                </div>
              ) : null}
            </>
          )}
        </Card>
      </div>
    </>
  );
}
