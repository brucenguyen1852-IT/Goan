/**
 * Hồ sơ đăng ký tài xế. Không có nút "duyệt" thẳng: tài khoản chỉ hoạt động khi tài xế nhập mã
 * kích hoạt do nhân viên cấp tận tay tại văn phòng, sau khi đã:
 *   1. xem giấy tờ trong hồ sơ, 2. gọi video đối chiếu mặt với CCCD, 3. hẹn lịch lên văn phòng,
 *   4. chụp chân dung, đối chiếu giấy tờ qua VNeID, ký hợp đồng, lái thử (đủ mục bắt buộc mới cấp được mã).
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, request } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";

export interface Registration {
  id: string;
  status: "submitted" | "needs_changes" | "video_verified" | "appointment" | "activated" | "rejected";
  status_label: string;
  phone: string | null;
  full_name: string;
  email: string;
  national_id: string;
  date_of_birth: string | null;
  address: string | null;
  license_class: string;
  license_number: string;
  license_years: number;
  area: string;
  docs: Record<string, string>;
  staff_note: string | null;
  video_room_url: string | null;
  video_verified_at: string | null;
  appointment_at: string | null;
  office_portrait_url: string | null;
  office_portrait_at: string | null;
  office_portrait_confirmed_at: string | null;
  vneid_verified_at: string | null;
  license_expires_on: string | null;
  missing_steps: string[];
  checklist: Record<string, boolean>;
  checklist_items: Record<string, string>;
  checklist_required: string[];
  activated_at: string | null;
  created_at: string;
}

const KIND = { submitted: "warn", needs_changes: "muted", video_verified: "warn", appointment: "warn", activated: "ok", rejected: "bad" } as const;
const DOC = { id_front: "CCCD mặt trước", id_back: "CCCD mặt sau", license: "GPLX", selfie: "Chân dung" } as Record<string, string>;
const FILTERS = [
  { v: "", label: "Tất cả" },
  { v: "submitted", label: "Chờ gọi video" },
  { v: "appointment", label: "Đã hẹn văn phòng" },
  { v: "activated", label: "Đã kích hoạt" },
];
const iso = (s: string) => (s.endsWith("Z") || s.includes("+") ? s : `${s}Z`);
const when = (s: string) => new Date(iso(s)).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });

const day = (s: string) => (/^\d{4}-\d{2}-\d{2}$/.test(s) ? s.split("-").reverse().join("/") : s);
const CLASSES = ["B1", "B2", "B", "C1", "C", "D", "E", "FB2", "FC"];

/** Ảnh chụp tại văn phòng đặt cạnh ảnh hồ sơ để nhân viên so với người đang ngồi trước mặt. */
function Portrait({ item, busy, onUpload, onReview }: { item: Registration; busy: boolean; onUpload: (f: File) => void; onReview: (match: boolean) => void }) {
  const url = item.office_portrait_url;
  const ok = !!item.office_portrait_confirmed_at;
  return (
    <section aria-label="Ảnh chân dung tại văn phòng" style={{ display: "grid", gap: 8 }}>
      <strong>Ảnh chân dung tại văn phòng {ok ? <Badge kind="ok">Đã xác nhận</Badge> : url ? <Badge kind="warn">Chờ xác nhận</Badge> : <Badge kind="muted">Chưa chụp</Badge>}</strong>
      <p className="hint" style={{ margin: 0 }}>Tài xế chụp trong app, hoặc bạn chụp bằng máy văn phòng. Ảnh này dùng để kiểm tra khuôn mặt mỗi ca.</p>
      {url ? (
        <div style={{ display: "flex", gap: 10 }}>
          {[["Tại văn phòng", url], ["Trong hồ sơ", item.docs.selfie]].map(([label, src]) => src ? (
            <figure key={label} style={{ margin: 0, width: 150 }}>
              <img src={src} alt={`Chân dung ${label!.toLowerCase()}`} style={{ width: "100%", aspectRatio: "3 / 4", objectFit: "cover", borderRadius: 8, background: "#F2F4F7" }} />
              <figcaption className="small muted">{label}</figcaption>
            </figure>
          ) : null)}
        </div>
      ) : null}
      <div className="actions">
        {url && !ok ? <Button kind="primary" disabled={busy} onClick={() => onReview(true)}>Đúng người trước mặt</Button> : null}
        {url ? <Button disabled={busy} onClick={() => onReview(false)}>Bỏ ảnh, chụp lại</Button> : null}
      </div>
      <label>Chụp bằng máy văn phòng
        <input type="file" accept="image/*" capture="user" disabled={busy} onChange={(e) => { const f = e.target.files?.[0]; if (f) onUpload(f); e.target.value = ""; }} />
      </label>
    </section>
  );
}

/**
 * Đối chiếu qua VNeID. Nhân viên gõ lại số đọc từ VNeID, KHÔNG điền sẵn từ hồ sơ: điền sẵn thì bấm
 * một cái là khớp với chính nó và bước này không còn kiểm tra gì.
 */
function VneidCheck({ item, busy, error, onSubmit }: { item: Registration; busy: boolean; error: string | null; onSubmit: (body: unknown) => void }) {
  const [redo, setRedo] = useState(false);
  const [f, setF] = useState({ qr: false, national_id: "", full_name: "", date_of_birth: "", license_number: "", license_class: "", forever: false, license_expires_on: "" });
  const set = (k: keyof typeof f, v: string | boolean) => setF((p) => ({ ...p, [k]: v }));
  if (item.vneid_verified_at && !redo) {
    return (
      <section aria-label="Đối chiếu VNeID" style={{ display: "grid", gap: 8 }}>
        <strong>Giấy tờ qua VNeID <Badge kind="ok">Đã khớp</Badge></strong>
        <div className="actions"><Button disabled={busy} onClick={() => setRedo(true)}>Đối chiếu lại</Button></div>
      </section>
    );
  }
  const ready = f.qr && /^\d{12}$/.test(f.national_id.replace(/\s/g, "")) && f.full_name.trim().length > 3 && f.date_of_birth && f.license_number.trim().length > 5 && f.license_class && (f.forever || f.license_expires_on);
  return (
    <form aria-label="Đối chiếu VNeID" style={{ display: "grid", gap: 10 }} onSubmit={(e) => {
      e.preventDefault();
      onSubmit({ qr_valid: true, national_id: f.national_id, full_name: f.full_name, date_of_birth: f.date_of_birth, license_number: f.license_number, license_class: f.license_class, license_expires_on: f.forever ? null : f.license_expires_on });
    }}>
      <strong>Giấy tờ qua VNeID <Badge kind="muted">Chưa đối chiếu</Badge></strong>
      <ol className="hint" style={{ margin: 0, paddingLeft: 18 }}>
        <li>Tài xế mở VNeID trên máy mình, hiện mã QR định danh.</li>
        <li>Bạn mở VNeID (mức 2) của mình, quét mã đó. Mã chỉ dùng được khoảng một phút, ảnh chụp cũ sẽ không qua.</li>
        <li>Tài xế mở CCCD và GPLX trong Ví giấy tờ. Gõ lại thông tin bạn đọc được vào đây.</li>
      </ol>
      <label style={{ display: "flex", flexDirection: "row", gap: 8, alignItems: "center", fontWeight: 400 }}>
        <input type="checkbox" checked={f.qr} onChange={(e) => set("qr", e.target.checked)} /> Tôi đã quét mã bằng VNeID và thấy đúng người này
      </label>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(190px, 1fr))", gap: 10 }}>
        <label>Số CCCD<input inputMode="numeric" autoComplete="off" value={f.national_id} onChange={(e) => set("national_id", e.target.value)} /></label>
        <label>Họ và tên<input autoComplete="off" value={f.full_name} onChange={(e) => set("full_name", e.target.value)} /></label>
        <label>Ngày sinh<input type="date" value={f.date_of_birth} onChange={(e) => set("date_of_birth", e.target.value)} /></label>
        <label>Số GPLX<input autoComplete="off" value={f.license_number} onChange={(e) => set("license_number", e.target.value)} /></label>
        <label>Hạng GPLX<select value={f.license_class} onChange={(e) => set("license_class", e.target.value)}><option value="">Chọn hạng</option>{CLASSES.map((c) => <option key={c}>{c}</option>)}</select></label>
        <label>GPLX có giá trị đến<input type="date" disabled={f.forever} value={f.forever ? "" : f.license_expires_on} onChange={(e) => set("license_expires_on", e.target.value)} /></label>
      </div>
      <label style={{ display: "flex", flexDirection: "row", gap: 8, alignItems: "center", fontWeight: 400 }}>
        <input type="checkbox" checked={f.forever} onChange={(e) => set("forever", e.target.checked)} /> GPLX không thời hạn
      </label>
      <div className="actions"><Button kind="primary" type="submit" disabled={busy || !ready}>So với hồ sơ</Button></div>
      <ErrorText>{error}</ErrorText>
    </form>
  );
}

export function RegistrationsPage() {
  const { can } = useAuth();
  const canAct = can("driver:profile:approve");
  const [filter, setFilter] = useState("submitted");
  const [items, setItems] = useState<Registration[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [appt, setAppt] = useState("");
  const [code, setCode] = useState<{ id: string; code: string; hours: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const rows = await api.get<Registration[]>(`/ops/driver-applications${filter ? `?status=${filter}` : ""}`);
      setItems(rows);
      setSelected((cur) => (cur && rows.some((r) => r.id === cur) ? cur : rows[0]?.id ?? null));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [filter]);
  useEffect(() => {
    void load();
    const t = setInterval(() => void load(), 20_000);
    return () => clearInterval(t);
  }, [load]);

  const item = useMemo(() => items?.find((i) => i.id === selected) ?? null, [items, selected]);
  useEffect(() => { setNote(""); setAppt(""); }, [selected]);

  async function post<T>(path: string, body?: unknown): Promise<T | null> {
    return act(() => api.post<T>(`/ops/driver-applications/${item!.id}/${path}`, body ?? {}));
  }

  async function act<T>(send: () => Promise<T>): Promise<T | null> {
    if (!item) return null;
    setBusy(true);
    setError(null);
    try {
      const r = await send();
      await load();
      return r;
    } catch (e) {
      setError((e as Error).message);
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function videoCall() {
    const r = await post<Registration>("video-call");
    if (r?.video_room_url) window.open(r.video_room_url, "_blank", "noopener");
  }

  async function toggle(key: string, on: boolean) {
    if (!item) return;
    await post("checklist", { items: { ...item.checklist, [key]: on } });
  }

  async function issue() {
    if (!item || !window.confirm(`Cấp mã kích hoạt cho ${item.full_name}? Chỉ cấp khi tài xế đang có mặt tại văn phòng. Mã cũ (nếu có) sẽ bị huỷ.`)) return;
    const r = await post<{ code: string; expires_in_hours: number }>("issue-code");
    if (r) setCode({ id: item.id, code: r.code, hours: r.expires_in_hours });
  }

  function uploadPortrait(file: File) {
    const form = new FormData();
    form.append("file", file);
    void act(() => request(`/ops/driver-applications/${item!.id}/portrait`, { method: "POST", body: form }));
  }

  const missing = item?.missing_steps ?? [];
  const atOffice = item && (item.status === "video_verified" || item.status === "appointment");

  return (
    <>
      <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
        <div className="segmented" role="group" aria-label="Lọc hồ sơ">
          {FILTERS.map((f) => <button key={f.v} aria-pressed={filter === f.v} onClick={() => setFilter(f.v)}>{f.label}</button>)}
        </div>
        <span className="muted small">Tài khoản tài xế chỉ hoạt động bằng mã kích hoạt cấp tận tay tại văn phòng.</span>
      </div>
      <ErrorText>{error}</ErrorText>

      {code ? (
        <Card title="Mã kích hoạt vừa cấp">
          <p style={{ margin: "0 0 8px" }}>Đọc hoặc viết mã này cho tài xế đang có mặt. Mã chỉ hiện một lần, dùng được một lần trong {code.hours} giờ.</p>
          <p className="mono" style={{ fontSize: 34, letterSpacing: 6, margin: "4px 0 12px", fontWeight: 600 }}>{code.code.slice(0, 4)} {code.code.slice(4)}</p>
          <Button onClick={() => setCode(null)}>Đã đưa mã, ẩn đi</Button>
        </Card>
      ) : null}

      <div className="risk">
        <Card title={items ? `${items.length} hồ sơ` : "Đang tải…"}>
          {items && !items.length ? (
            <Empty>Không có hồ sơ nào ở mục này.</Empty>
          ) : (
            <div className="risk-list" style={{ margin: "0 -20px -18px" }}>
              {items?.map((i) => (
                <button key={i.id} aria-current={i.id === selected} onClick={() => setSelected(i.id)}>
                  <span className="k">{i.full_name}</span>
                  <span className="s"><Badge kind={KIND[i.status]}>{i.status_label}</Badge></span>
                  <span className="d">{i.area} · GPLX {i.license_class} · gửi {when(i.created_at)}</span>
                </button>
              ))}
            </div>
          )}
        </Card>

        <Card title={item ? item.full_name : "Chi tiết"}>
          {!item ? (
            <Empty>Chọn một hồ sơ ở danh sách bên trái.</Empty>
          ) : (
            <>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))", gap: 10, marginBottom: 16 }}>
                {Object.entries(item.docs).map(([k, url]) => (
                  <a key={k} href={url} target="_blank" rel="noreferrer" style={{ display: "block", textDecoration: "none" }}>
                    <img src={url} alt={DOC[k] ?? k} style={{ width: "100%", aspectRatio: k === "selfie" ? "3 / 4" : "16 / 10", objectFit: "cover", borderRadius: 8, background: "#F2F4F7" }} />
                    <span className="small muted">{DOC[k] ?? k}</span>
                  </a>
                ))}
              </div>
              <dl className="facts">
                <dt>Trạng thái</dt><dd><Badge kind={KIND[item.status]}>{item.status_label}</Badge></dd>
                <dt>Điện thoại</dt><dd>{item.phone && !item.phone.includes("*") ? <a className="mono" href={`tel:${item.phone}`}>{item.phone}</a> : <span className="mono">{item.phone ?? "—"}</span>}</dd>
                <dt>Email</dt><dd>{item.email}</dd>
                <dt>CCCD</dt><dd className="mono">{item.national_id}</dd>
                <dt>GPLX</dt><dd>Hạng {item.license_class} · <span className="mono">{item.license_number}</span> · {item.license_years} năm cầm lái</dd>
                {item.date_of_birth ? (<><dt>Ngày sinh</dt><dd>{day(item.date_of_birth)}</dd></>) : null}
                {item.vneid_verified_at ? (<><dt>VNeID</dt><dd>Đã khớp lúc {when(item.vneid_verified_at)}. GPLX {item.license_expires_on ? `hạn đến ${day(item.license_expires_on)}` : "không thời hạn"}</dd></>) : null}
                <dt>Khu vực</dt><dd>{item.area}</dd>
                {item.video_verified_at ? (<><dt>Xác minh video</dt><dd>{when(item.video_verified_at)}</dd></>) : null}
                {item.appointment_at ? (<><dt>Hẹn văn phòng</dt><dd>{when(item.appointment_at)}</dd></>) : null}
                {item.activated_at ? (<><dt>Kích hoạt</dt><dd>{when(item.activated_at)}</dd></>) : null}
                {item.staff_note ? (<><dt>Ghi chú</dt><dd>{item.staff_note}</dd></>) : null}
              </dl>

              {canAct && item.status === "submitted" ? (
                <div className="decide">
                  <p className="hint" style={{ marginTop: 0 }}>Bước 2. Gọi video: app tài xế hiện nút Tham gia. Đối chiếu mặt với ảnh CCCD, yêu cầu cầm CCCD và GPLX bản gốc lên camera.</p>
                  <label>Ghi chú<textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Ví dụ: mặt khớp CCCD, GPLX còn hạn tới 2031" /></label>
                  <div className="actions">
                    <Button kind="primary" disabled={busy} onClick={() => void videoCall()}>{item.video_room_url ? "Gọi lại video" : "Gọi video xác minh"}</Button>
                    <Button disabled={busy} onClick={() => void post("video-verified", { note: note.trim() || null })}>Đã xác minh qua video</Button>
                  </div>
                </div>
              ) : null}

              {canAct && atOffice ? (
                <div className="decide">
                  <p className="hint" style={{ marginTop: 0 }}>Bước 3. Hẹn tài xế lên văn phòng (app tài xế nhận thông báo).</p>
                  <label>Giờ hẹn<input type="datetime-local" value={appt} onChange={(e) => setAppt(e.target.value)} /></label>
                  <div className="actions">
                    <Button disabled={busy || !appt} onClick={() => void post("appointment", { at: new Date(appt).toISOString(), note: note.trim() || null })}>Lưu lịch hẹn</Button>
                  </div>
                  <p className="hint">Bước 4. Làm thủ tục khi tài xế có mặt tại văn phòng.</p>
                  <Portrait item={item} busy={busy} onUpload={uploadPortrait} onReview={(match) => void post("portrait/review", { match })} />
                  <VneidCheck key={`${item.id}-${item.vneid_verified_at ?? ""}`} item={item} busy={busy} error={error} onSubmit={(body) => void post("vneid", body)} />
                  <div style={{ display: "grid", gap: 6, margin: "6px 0 12px" }}>
                    {Object.entries(item.checklist_items).map(([k, label]) => (
                      <label key={k} style={{ display: "flex", flexDirection: "row", gap: 8, alignItems: "center", fontWeight: 400 }}>
                        <input type="checkbox" checked={!!item.checklist[k]} disabled={busy} onChange={(e) => void toggle(k, e.target.checked)} />
                        {label}
                      </label>
                    ))}
                  </div>
                  <div className="actions">
                    <Button kind="primary" disabled={busy || missing.length > 0} onClick={() => void issue()}>Cấp mã kích hoạt</Button>
                  </div>
                  {missing.length ? <p className="hint">Còn thiếu: {missing.join("; ")}.</p> : null}
                </div>
              ) : null}

              {canAct && item.status !== "activated" && item.status !== "rejected" ? (
                <div className="decide">
                  <label>Lý do (gửi cho tài xế)<textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Ví dụ: ảnh CCCD mặt sau bị loá, chụp lại giúp" /></label>
                  <div className="actions">
                    <Button disabled={busy || note.trim().length < 5} onClick={() => void post("request-changes", { reason: note.trim() })}>Yêu cầu bổ sung</Button>
                    <Button disabled={busy || note.trim().length < 5} onClick={() => window.confirm("Từ chối hồ sơ này?") && void post("reject", { reason: note.trim() })}>Từ chối</Button>
                  </div>
                </div>
              ) : null}
            </>
          )}
        </Card>
      </div>
    </>
  );
}
