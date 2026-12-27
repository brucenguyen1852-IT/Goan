/**
 * Kiểm soát gian lận: hàng chờ tín hiệu nghi ngờ do hệ thống tự phát hiện.
 *
 * Hệ thống không tự phạt. Người duyệt xem bằng chứng rồi chọn:
 * - Xác nhận vi phạm: tài xế bị tính một lần vi phạm (đủ 3 lần thì khoá), mở lại rút tiền.
 * - Bỏ qua: không phải gian lận, mở lại rút tiền.
 * Lý do là bắt buộc và được lưu cùng quyết định.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";

interface RiskItem {
  id: string;
  kind: string;
  kind_label: string;
  reason: string;
  score: number;
  status: string;
  created_at: string;
  driver_id: string;
  driver_name: string | null;
  driver_phone: string | null;
  driver_strikes: number;
  occurrences: number;
  hold_payout: boolean;
  trip_ids: string[];
  evidence: Record<string, unknown>;
  photos?: { label: string; url: string }[];
}

const EVIDENCE_LABEL: Record<string, string> = {
  match_score: "Điểm so khuôn mặt",
  threshold: "Ngưỡng coi là khớp",
  jump_m: "Quãng nhảy vị trí (m)",
  speed_kmh: "Tốc độ suy ra (km/h)",
  distance_m: "Khoảng cách khách – tài xế (m)",
  claimed_km: "Khai cách điểm đón (km)",
  gps_km: "Theo GPS thực tế (km)",
  pair_trips_24h: "Số chuyến cùng cặp trong 24 giờ",
  cancellations_24h: "Số chuyến đã huỷ trong 24 giờ",
  first_trip_riders_24h: "Khách mới dùng mã chuyến đầu (24 giờ)",
  rider_id: "Mã khách",
  message: "Tài xế đã nhắn",
  rider_note: "Khách kể",
  venue: "Quán báo",
  venue_note: "Quán kể",
  also: "Dấu hiệu khác cùng lúc",
  reason_given: "Lý do tài xế ghi",
  decision: "Quyết định",
};

const STATUSES = [
  { v: "pending", label: "Chờ xem" },
  { v: "confirmed", label: "Đã xác nhận" },
  { v: "cleared", label: "Đã bỏ qua" },
];

const when = (iso: string) => new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });

function Score({ v }: { v: number }) {
  return (
    <span className={`score${v >= 0.7 ? " high" : ""}`} title={`Mức nghi ngờ ${Math.round(v * 100)}%`}>
      <i style={{ width: `${Math.round(v * 100)}%` }} />
    </span>
  );
}

function show(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "object") {
    const d = v as Record<string, unknown>;
    if ("note" in d) return `${d.confirmed ? "Xác nhận" : "Bỏ qua"} bởi ${d.by ?? "?"}: ${d.note}`;
    return JSON.stringify(v);
  }
  return String(v);
}

export function RiskPage() {
  const { can } = useAuth();
  const [status, setStatus] = useState("pending");
  const [items, setItems] = useState<RiskItem[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canDecide = can("risk:penalty:approve");

  const load = useCallback(async () => {
    try {
      const rows = await api.get<RiskItem[]>(`/ops/risk/queue?status=${status}`);
      setItems(rows);
      setSelected((cur) => (cur && rows.some((r) => r.id === cur) ? cur : rows[0]?.id ?? null));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [status]);
  useEffect(() => void load(), [load]);

  const item = useMemo(() => items?.find((i) => i.id === selected) ?? null, [items, selected]);

  async function decide(confirmed: boolean) {
    if (!item) return;
    setBusy(true);
    try {
      await api.post(`/ops/risk/queue/${item.id}/decide`, { confirmed, note });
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
        <div className="segmented" role="group" aria-label="Lọc theo trạng thái">
          {STATUSES.map((s) => (
            <button key={s.v} aria-pressed={status === s.v} onClick={() => setStatus(s.v)}>{s.label}</button>
          ))}
        </div>
        <span className="muted small">
          Hệ thống không tự phạt. Mỗi lần xác nhận tính một lần vi phạm; đủ 3 lần tài khoản bị khoá. Riêng tráo người lái thì khoá ngay.
        </span>
      </div>
      <ErrorText>{error}</ErrorText>

      <div className="risk">
        <Card title={items ? `${items.length} mục` : "Đang tải…"}>
          {items && !items.length ? (
            <Empty>{status === "pending" ? "Không có tín hiệu nào cần xem." : "Chưa có mục nào."}</Empty>
          ) : (
            <div className="risk-list" style={{ margin: "0 -20px -18px" }}>
              {items?.map((i) => (
                <button key={i.id} aria-current={i.id === selected} onClick={() => setSelected(i.id)}>
                  <span className="k">{i.kind_label}</span>
                  <span className="s"><Score v={i.score} /></span>
                  <span className="d">
                    {i.driver_name ?? "Tài xế"} · {when(i.created_at)}
                    {i.occurrences > 1 ? ` · lặp ${i.occurrences} lần` : ""}
                    {i.hold_payout ? " · đang giữ tiền" : ""}
                  </span>
                </button>
              ))}
            </div>
          )}
        </Card>

        <Card title={item ? item.kind_label : "Chi tiết"}>
          {!item ? (
            <Empty>Chọn một mục ở danh sách bên trái.</Empty>
          ) : (
            <>
              <p style={{ marginTop: 0 }}>{item.reason}</p>
              {item.photos?.length ? (
                <div style={{ display: "flex", gap: 12, flexWrap: "wrap", marginBottom: 16 }}>
                  {item.photos.map((p) => (
                    <a key={p.label} href={p.url} target="_blank" rel="noreferrer" style={{ width: 200, textDecoration: "none" }}>
                      <img src={p.url} alt={p.label} style={{ width: "100%", aspectRatio: "3 / 4", objectFit: "cover", borderRadius: 8, background: "var(--sunken)" }} />
                      <span className="small muted">{p.label}</span>
                    </a>
                  ))}
                </div>
              ) : null}
              <dl className="facts">
                <dt>Tài xế</dt>
                <dd>{item.driver_name ?? "—"} <span className="muted">{item.driver_phone}</span></dd>
                <dt>Vi phạm đã xác nhận</dt>
                <dd>{item.driver_strikes}/3</dd>
                <dt>Mức nghi ngờ</dt>
                <dd><Score v={item.score} /> {Math.round(item.score * 100)}%</dd>
                <dt>Tiền rút</dt>
                <dd>{item.hold_payout ? <Badge kind="warn">Đang giữ chờ quyết định</Badge> : <Badge kind="ok">Không giữ</Badge>}</dd>
                <dt>Số lần lặp lại</dt>
                <dd>{item.occurrences}</dd>
                {Object.entries(item.evidence).map(([k, v]) => (
                  <div key={k} style={{ display: "contents" }}>
                    <dt>{EVIDENCE_LABEL[k] ?? k}</dt>
                    <dd className={k.endsWith("_id") ? "mono" : ""}>{show(v)}</dd>
                  </div>
                ))}
                <dt>Chuyến liên quan</dt>
                <dd className="mono">{item.trip_ids.length ? item.trip_ids.map((t) => t.slice(0, 8)).join(", ") : "—"}</dd>
              </dl>

              {item.status === "pending" && canDecide ? (
                <div className="decide">
                  <label>
                    Lý do quyết định
                    <textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Ví dụ: đã xem lộ trình, vị trí nhảy từ Hải Châu sang Hoà Vang trong 4 giây" />
                  </label>
                  <div className="actions">
                    <Button kind="danger" disabled={busy || note.trim().length < 5} onClick={() => void decide(true)}>Xác nhận vi phạm</Button>
                    <Button disabled={busy || note.trim().length < 5} onClick={() => void decide(false)}>Không phải gian lận</Button>
                  </div>
                  <p className="hint">
                    {item.kind === "driver_swap"
                      ? "Xác nhận là khoá tài khoản ngay và giữ ký quỹ. Bỏ qua thì ảnh selfie bị xoá, tài xế nhận chuyến lại được và 24 giờ tới không bị hỏi lại."
                      : "Cả hai lựa chọn đều mở lại rút tiền cho tài xế với mục này."}
                  </p>
                </div>
              ) : item.status === "pending" ? (
                <p className="hint">Bạn xem được bằng chứng nhưng quyết định cần người có quyền duyệt phạt.</p>
              ) : null}
            </>
          )}
        </Card>
      </div>
    </>
  );
}
