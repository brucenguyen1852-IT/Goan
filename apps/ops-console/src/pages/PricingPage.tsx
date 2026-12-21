/**
 * Bảng giá hai phần.
 *
 * - Phần A: số km đầu tính trọn gói một giá.
 * - Phần B: đơn giá mỗi km sau; từ mốc km (nếu đặt) trở đi nhân thêm hệ số.
 * - Giá 2: giá mặc định, không thời hạn, không áp voucher.
 * - Giá 1: chương trình có thời hạn, trong thời gian đó mọi chuyến tính theo Giá 1 và được áp
 *   voucher; hết hạn tự quay về Giá 2.
 *
 * Sửa giá cần vai trò Quản lý giá VÀ có tên trong danh sách người được sửa giá (cuối trang).
 * Bảng đã xuất bản không sửa — muốn đổi giá thì soạn bảng mới; chuyến đã đặt giữ bảng cũ.
 */
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { api } from "@/api/client";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";

interface FareTable {
  id: string;
  kind: "standard" | "promo";
  name: string;
  a_km: string;
  a_price: string;
  b_price_per_km: string;
  b_until_km: string | null;
  b_factor: string;
  starts_at: string | null;
  ends_at: string | null;
  note: string | null;
  status: "draft" | "active" | "retired";
  created_at: string;
  published_at: string | null;
  running_now: boolean;
}
interface Me { is_editor: boolean; can_manage_editors: boolean; can_manage_vouchers: boolean }
interface Editor { staff_id: string; email: string; full_name: string; added_at: string }

const vnd = (v: string | number | null | undefined) => (v === null || v === undefined || v === "" ? "—" : `${Math.round(Number(v)).toLocaleString("vi-VN")}đ`);
const num = (v: string | null) => (v === null ? "—" : Number(v).toLocaleString("vi-VN"));
/** Máy chủ dev (SQLite) trả giờ không kèm múi — coi là UTC, như Postgres trả thật. */
const asDate = (iso: string) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
const vnDate = (iso: string | null) => (iso ? asDate(iso).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric" }) : "—");
const toLocalInput = (iso: string | null) => (iso ? new Date(asDate(iso).getTime() + 7 * 3600_000).toISOString().slice(0, 16) : "");
const fromLocalInput = (v: string) => (v ? new Date(`${v}:00+07:00`).toISOString() : null);

/** Cùng công thức với máy chủ, chỉ để xem trước khi gõ. Số chốt luôn do máy chủ tính. */
function fare(t: { a_km: string; a_price: string; b_price_per_km: string; b_until_km: string; b_factor: string }, km: number, factor: number) {
  const aKm = Number(t.a_km), a = Number(t.a_price), b = Number(t.b_price_per_km), until = t.b_until_km ? Number(t.b_until_km) : null, f = Number(t.b_factor || "1");
  if (!aKm || !a || !b) return null;
  const over = Math.max(km - aKm, 0);
  const normal = until === null ? over : Math.min(over, Math.max(until - aKm, 0));
  const beyond = over - normal;
  return Math.round(a * factor) + Math.round((b * normal + b * f * beyond) * factor);
}

const BLANK = { kind: "standard" as "standard" | "promo", name: "", a_km: "2", a_price: "", b_price_per_km: "", b_until_km: "", b_factor: "1", starts_at: "", ends_at: "", note: "" };
const SAMPLE_KM = [2, 5, 10, 20, 40];

function TableCard({ t, me, onAction }: { t: FareTable; me: Me | null; onAction: (t: FareTable, a: "publish" | "retire" | "delete" | "edit") => void }) {
  return (
    <tr>
      <td>
        <strong>{t.name}</strong>
        <div className="small muted">{t.kind === "promo" ? "Giá 1" : "Giá 2"}{t.note ? ` · ${t.note}` : ""}</div>
      </td>
      <td>{num(t.a_km)} km đầu: <strong>{vnd(t.a_price)}</strong></td>
      <td>
        {vnd(t.b_price_per_km)}/km
        {t.b_until_km ? <div className="small muted">từ km {num(t.b_until_km)}: × {Number(t.b_factor).toLocaleString("vi-VN")}</div> : null}
      </td>
      <td className="small">{t.kind === "promo" ? `${vnDate(t.starts_at)} → ${vnDate(t.ends_at)}` : "Không thời hạn"}</td>
      <td>
        {t.status === "draft" ? <Badge kind="muted">Nháp</Badge> : t.status === "retired" ? <Badge kind="muted">Đã dừng</Badge> : t.running_now ? <Badge kind="ok">Đang áp dụng</Badge> : <Badge kind="warn">{t.kind === "promo" ? "Đã lên lịch" : "Chờ Giá 1 kết thúc"}</Badge>}
      </td>
      <td className="actions">
        {me?.is_editor && t.status === "draft" && <>
          <Button onClick={() => onAction(t, "edit")}>Sửa</Button>
          <Button kind="primary" onClick={() => onAction(t, "publish")}>Xuất bản</Button>
          <Button kind="danger" onClick={() => onAction(t, "delete")}>Xoá</Button>
        </>}
        {me?.is_editor && t.status === "active" && t.kind === "promo" && <Button kind="danger" onClick={() => onAction(t, "retire")}>Dừng sớm</Button>}
      </td>
    </tr>
  );
}

export function PricingPage() {
  const [tables, setTables] = useState<FareTable[] | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [editors, setEditors] = useState<Editor[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState(BLANK);
  const [editing, setEditing] = useState<string | null>(null);
  const [editorEmail, setEditorEmail] = useState("");

  const load = useCallback(async () => {
    try {
      const [t, m, e] = await Promise.all([
        api.get<FareTable[]>("/ops/pricing/tables"),
        api.get<Me>("/ops/pricing/me"),
        api.get<Editor[]>("/ops/pricing/editors"),
      ]);
      setTables(t);
      setMe(m);
      setEditors(e);
      setError(null);
    } catch (err) {
      setError((err as Error).message);
    }
  }, []);
  useEffect(() => void load(), [load]);

  const running = tables?.find((t) => t.running_now) ?? null;
  const standard = tables?.filter((t) => t.kind === "standard") ?? [];
  const promos = tables?.filter((t) => t.kind === "promo") ?? [];
  const preview = useMemo(() => SAMPLE_KM.map((km) => ({ km, normal: fare(form, km, 1), night: fare(form, km, 1.2), peak: fare(form, km, 1.35) })), [form]);

  async function save(e: FormEvent) {
    e.preventDefault();
    const body = {
      kind: form.kind,
      name: form.name,
      a_km: form.a_km,
      a_price: form.a_price,
      b_price_per_km: form.b_price_per_km,
      b_until_km: form.b_until_km || null,
      b_factor: form.b_until_km ? form.b_factor || "1" : "1",
      starts_at: form.kind === "promo" ? fromLocalInput(form.starts_at) : null,
      ends_at: form.kind === "promo" ? fromLocalInput(form.ends_at) : null,
      note: form.note || null,
    };
    try {
      if (editing) await api.put(`/ops/pricing/tables/${editing}`, body);
      else await api.post("/ops/pricing/tables", body);
      setForm(BLANK);
      setEditing(null);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function act(t: FareTable, a: "publish" | "retire" | "delete" | "edit") {
    if (a === "edit") {
      setEditing(t.id);
      setForm({ kind: t.kind, name: t.name, a_km: t.a_km, a_price: String(Number(t.a_price)), b_price_per_km: String(Number(t.b_price_per_km)), b_until_km: t.b_until_km ?? "", b_factor: t.b_factor, starts_at: toLocalInput(t.starts_at), ends_at: toLocalInput(t.ends_at), note: t.note ?? "" });
      window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
      return;
    }
    const ask = a === "publish"
      ? (t.kind === "standard" ? `Xuất bản "${t.name}" làm Giá 2? Giá 2 hiện tại sẽ dừng ngay; chuyến đã đặt vẫn giữ giá cũ.` : `Xuất bản Giá 1 "${t.name}"? Trong thời gian này mọi chuyến tính theo bảng này và được áp voucher.`)
      : a === "retire" ? `Dừng sớm Giá 1 "${t.name}"? Hệ thống quay về Giá 2 ngay, voucher ngừng áp dụng.` : `Xoá bản nháp "${t.name}"?`;
    if (!window.confirm(ask)) return;
    try {
      if (a === "delete") await api.delete(`/ops/pricing/tables/${t.id}`);
      else await api.post(`/ops/pricing/tables/${t.id}/${a}`, {});
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function addEditor(e: FormEvent) {
    e.preventDefault();
    try {
      await api.post("/ops/pricing/editors", { email: editorEmail });
      setEditorEmail("");
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function removeEditor(ed: Editor) {
    if (!window.confirm(`Bỏ quyền sửa giá của ${ed.email}?`)) return;
    try {
      await api.delete(`/ops/pricing/editors/${ed.staff_id}`);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const head = ["Bảng giá", "Phần A", "Phần B", "Thời gian", "Trạng thái", ""];
  return (
    <div className="page" style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {error && <ErrorText>{error}</ErrorText>}
      {me && !me.is_editor && (
        <div className="notice">Bạn đang xem. Muốn soạn và xuất bản bảng giá, cần quản trị hệ thống thêm tên bạn vào danh sách người được sửa giá.</div>
      )}

      <div className="stat-row">
        <div className="stat">
          <span className="stat-label">Đang áp dụng</span>
          <span className="stat-value">{tables === null ? "…" : running ? running.name : "Biểu giá cũ"}</span>
          <span className="stat-sub">{running ? (running.kind === "promo" ? `Giá 1 · được áp voucher · tới ${vnDate(running.ends_at)}` : "Giá 2 · không áp voucher") : "Chưa xuất bản bảng giá hai phần nào"}</span>
        </div>
        <div className="stat">
          <span className="stat-label">Giá 1 sắp tới</span>
          <span className="stat-value">{promos.filter((p) => p.status === "active" && !p.running_now).length}</span>
          <span className="stat-sub">chương trình đã lên lịch</span>
        </div>
        <div className="stat">
          <span className="stat-label">Người được sửa giá</span>
          <span className="stat-value">{editors.length}</span>
          <span className="stat-sub">{editors.map((e) => e.full_name).join(", ") || "Chưa chỉ định ai"}</span>
        </div>
      </div>

      <Card title="Giá 2 — giá mặc định">
        {!tables ? <Empty>Đang tải…</Empty> : !standard.length ? <Empty>Chưa có. Soạn bảng Giá 2 ở dưới rồi xuất bản để thay biểu giá cũ.</Empty> : (
          <Table head={head}>{standard.map((t) => <TableCard key={t.id} t={t} me={me} onAction={act} />)}</Table>
        )}
      </Card>

      <Card title="Giá 1 — chương trình có thời hạn, được áp voucher">
        {!tables ? <Empty>Đang tải…</Empty> : !promos.length ? <Empty>Chưa có chương trình Giá 1 nào.</Empty> : (
          <Table head={head}>{promos.map((t) => <TableCard key={t.id} t={t} me={me} onAction={act} />)}</Table>
        )}
      </Card>

      {me?.is_editor && (
        <Card title={editing ? "Sửa bản nháp" : "Soạn bảng giá mới"}>
          <form onSubmit={save} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div className="form-row">
              <label>Loại
                <select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as "standard" | "promo" })}>
                  <option value="standard">Giá 2 — mặc định</option>
                  <option value="promo">Giá 1 — có thời hạn, áp voucher</option>
                </select>
              </label>
              <label>Tên bảng <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="vd Giá chuẩn 2027" required minLength={3} /></label>
              <label>Ghi chú <input value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} placeholder="Lý do đổi giá" /></label>
            </div>
            <div className="form-row">
              <label>Phần A: số km đầu <input type="number" step="0.1" min={0.1} value={form.a_km} onChange={(e) => setForm({ ...form, a_km: e.target.value })} required /></label>
              <label>Giá trọn gói phần A (đ) <input type="number" min={1} value={form.a_price} onChange={(e) => setForm({ ...form, a_price: e.target.value })} required /></label>
              <label>Phần B: đơn giá mỗi km sau (đ) <input type="number" min={1} value={form.b_price_per_km} onChange={(e) => setForm({ ...form, b_price_per_km: e.target.value })} required /></label>
              <label>Từ km thứ (để trống nếu không) <input type="number" step="0.1" min={0.1} value={form.b_until_km} onChange={(e) => setForm({ ...form, b_until_km: e.target.value })} /></label>
              <label>Hệ số sau mốc <input type="number" step="0.01" min={0.1} max={3} value={form.b_factor} disabled={!form.b_until_km} onChange={(e) => setForm({ ...form, b_factor: e.target.value })} /></label>
            </div>
            {form.kind === "promo" && (
              <div className="form-row">
                <label>Bắt đầu <input type="datetime-local" value={form.starts_at} onChange={(e) => setForm({ ...form, starts_at: e.target.value })} required /></label>
                <label>Kết thúc <input type="datetime-local" value={form.ends_at} onChange={(e) => setForm({ ...form, ends_at: e.target.value })} required /></label>
                <span className="small muted">Giờ Việt Nam. Hết giờ, hệ thống tự quay về Giá 2.</span>
              </div>
            )}
            <div>
              <div className="small muted" style={{ marginBottom: 6 }}>Xem trước cước (chưa gồm phụ thu đón xa, phí chờ)</div>
              <Table head={["Quãng đường", "Giờ thường", "Giờ đêm (×1,2)", "Cao điểm (×1,35)"]}>
                {preview.map((r) => (
                  <tr key={r.km}><td>{r.km} km</td><td>{vnd(r.normal)}</td><td>{vnd(r.night)}</td><td>{vnd(r.peak)}</td></tr>
                ))}
              </Table>
            </div>
            <div className="form-row">
              <Button type="submit" kind="primary">{editing ? "Lưu bản nháp" : "Lưu nháp"}</Button>
              {editing && <Button onClick={() => { setEditing(null); setForm(BLANK); }}>Huỷ sửa</Button>}
              <span className="small muted">Lưu nháp chưa ảnh hưởng gì. Bấm "Xuất bản" ở bảng phía trên để áp dụng.</span>
            </div>
          </form>
        </Card>
      )}

      <Card title="Người được sửa giá">
        <p className="small muted" style={{ marginTop: 0 }}>Phải có vai trò Quản lý giá và có tên ở đây mới soạn, xuất bản bảng giá và duyệt voucher của Marketing.</p>
        {!editors.length ? <Empty>Chưa chỉ định ai.</Empty> : (
          <Table head={["Họ tên", "Email", "Từ ngày", ""]}>
            {editors.map((e) => (
              <tr key={e.staff_id}>
                <td>{e.full_name}</td>
                <td className="mono">{e.email}</td>
                <td className="small">{vnDate(e.added_at)}</td>
                <td className="actions">{me?.can_manage_editors && <Button kind="danger" onClick={() => void removeEditor(e)}>Bỏ</Button>}</td>
              </tr>
            ))}
          </Table>
        )}
        {me?.can_manage_editors && (
          <form className="form-row" onSubmit={addEditor} style={{ marginTop: 12 }}>
            <input type="email" placeholder="Email nhân sự (đã có vai trò Quản lý giá)" value={editorEmail} onChange={(e) => setEditorEmail(e.target.value)} required style={{ minWidth: 320 }} />
            <Button type="submit" kind="primary">Thêm</Button>
          </form>
        )}
      </Card>
    </div>
  );
}
