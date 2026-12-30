import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "@/api/client";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { FormEnd, Pick } from "./company";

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
const asDate = (iso: string) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
const vnDate = (iso: string | null) => (iso ? asDate(iso).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric" }) : "—");
const toLocalInput = (iso: string | null) => (iso ? new Date(asDate(iso).getTime() + 7 * 3600_000).toISOString().slice(0, 16) : "");
const fromLocalInput = (v: string) => (v ? new Date(`${v}:00+07:00`).toISOString() : null);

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

function TableRow({ t, me, onAction }: { t: FareTable; me: Me | null; onAction: (t: FareTable, a: "publish" | "retire" | "delete" | "edit") => void }) {
  return (
    <tr>
      <td><b>{t.name}</b>{t.note ? <div className="small muted">{t.note}</div> : null}</td>
      <td className="num nowrap" data-l="Phần A"><b>{vnd(t.a_price)}</b><div className="small muted">{num(t.a_km)} km đầu</div></td>
      <td className="num nowrap" data-l="Phần B">
        <b>{vnd(t.b_price_per_km)}</b><div className="small muted">mỗi km sau</div>
        {t.b_until_km ? <div className="small muted">từ km {num(t.b_until_km)}: × {Number(t.b_factor).toLocaleString("vi-VN")}</div> : null}
      </td>
      <td className="small nowrap" data-l="Thời gian">{t.kind === "promo" ? <>{vnDate(t.starts_at)}<div>tới {vnDate(t.ends_at)}</div></> : "Không thời hạn"}</td>
      <td data-l="Trạng thái">
        {t.status === "draft" ? <Badge kind="muted">Nháp</Badge> : t.status === "retired" ? <Badge kind="muted">Đã dừng</Badge> : t.running_now ? <Badge kind="ok">Đang áp dụng</Badge> : <Badge kind="warn">{t.kind === "promo" ? "Đã lên lịch" : "Chờ Giá 1 kết thúc"}</Badge>}
      </td>
      <td><div className="actions">
        {me?.is_editor && t.status === "draft" ? <>
          <Button kind="primary" onClick={() => onAction(t, "publish")}>Xuất bản</Button>
          <Button onClick={() => onAction(t, "edit")}>Sửa</Button>
          <Button kind="danger" onClick={() => onAction(t, "delete")}>Xoá</Button>
        </> : null}
        {me?.is_editor && t.status === "active" && t.kind === "promo" ? <Button kind="danger" onClick={() => onAction(t, "retire")}>Dừng sớm</Button> : null}
      </div></td>
    </tr>
  );
}

export function PricingPage() {
  const ask = useAsk();
  const [tables, setTables] = useState<FareTable[] | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [editors, setEditors] = useState<Editor[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState<typeof BLANK | null>(null);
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

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!form || saving) return;
    setSaving(true);
    setFormError(null);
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
      setForm(null);
      await load();
    } catch (err) {
      setFormError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function act(t: FareTable, a: "publish" | "retire" | "delete" | "edit") {
    if (a === "edit") {
      setFormError(null);
      setEditing(t.id);
      setForm({ kind: t.kind, name: t.name, a_km: t.a_km, a_price: String(Number(t.a_price)), b_price_per_km: String(Number(t.b_price_per_km)), b_until_km: t.b_until_km ?? "", b_factor: t.b_factor, starts_at: toLocalInput(t.starts_at), ends_at: toLocalInput(t.ends_at), note: t.note ?? "" });
      return;
    }
    const question = a === "publish"
      ? (t.kind === "standard" ? `Xuất bản "${t.name}" làm Giá 2? Giá 2 hiện tại sẽ dừng ngay; chuyến đã đặt vẫn giữ giá cũ.` : `Xuất bản Giá 1 "${t.name}"? Trong thời gian này mọi chuyến tính theo bảng này và được áp voucher.`)
      : a === "retire" ? `Dừng sớm Giá 1 "${t.name}"? Hệ thống quay về Giá 2 ngay, voucher ngừng áp dụng.` : `Xoá bản nháp "${t.name}"?`;
    if ((await ask({ title: a === "publish" ? "Xuất bản bảng giá" : a === "retire" ? "Dừng bảng giá" : "Xoá bản nháp", body: question, confirm: a === "publish" ? "Xuất bản" : a === "retire" ? "Dừng" : "Xoá", danger: a !== "publish" })) === null) return;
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
    if ((await ask({ title: `Bỏ quyền sửa giá của ${ed.email}?`, confirm: "Bỏ quyền", danger: true })) === null) return;
    try {
      await api.delete(`/ops/pricing/editors/${ed.staff_id}`);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const compose = () => { setFormError(null); setEditing(null); setForm(BLANK); };
  const line = (t: FareTable) => <TableRow key={t.id} t={t} me={me} onAction={(x, a) => void act(x, a)} />;
  return (
    <>
      <Head note={me && !me.is_editor ? (me.can_manage_editors ? "Thêm tên bạn vào Người được sửa giá thì mới soạn được bảng giá" : "Bạn đang xem, cần Boss thêm tên vào danh sách mới sửa được giá") : undefined}>
        {me?.is_editor ? <Button kind="primary" onClick={compose}><Icon name="plus" />Soạn bảng giá</Button> : null}
      </Head>
      <ErrorText>{error}</ErrorText>
      <div className="stat-row">
        <div className="stat">
          <span className="stat-label">Đang áp dụng</span>
          <span className="stat-value">{tables === null ? "…" : running ? running.name : "Biểu giá cũ"}</span>
          <span className="stat-sub">{running ? (running.kind === "promo" ? `Giá 1, được áp voucher, tới ${vnDate(running.ends_at)}` : "Giá 2, không áp voucher") : "Chưa xuất bản bảng giá hai phần nào"}</span>
        </div>
        <div className="stat"><span className="stat-label">Giá 1 đã lên lịch</span><span className="stat-value">{promos.filter((p) => p.status === "active" && !p.running_now).length}</span></div>
        <div className="stat"><span className="stat-label">Bản nháp chưa xuất bản</span><span className="stat-value">{(tables ?? []).filter((t) => t.status === "draft").length}</span></div>
      </div>
      <div className="grid-2 kd-main">
        <Card title="Bảng giá">
          {!tables ? (error ? null : <Empty>Đang tải…</Empty>) : !tables.length ? (
            <Empty>Đang tính theo biểu giá cũ. Soạn bảng Giá 2 làm giá mặc định rồi xuất bản để thay, sau đó mới tới Giá 1 cho từng đợt khuyến mãi.{me?.is_editor ? <Button onClick={compose}>Soạn Giá 2</Button> : null}</Empty>
          ) : (
            <div className="table-wrap stack"><table>
              <thead><tr><th>Bảng giá</th><th className="num">Phần A</th><th className="num">Phần B</th><th>Thời gian</th><th>Trạng thái</th><th /></tr></thead>
              {standard.length ? <tbody><tr className="group"><th colSpan={6}>Giá 2, giá mặc định</th></tr>{standard.map(line)}</tbody> : null}
              {promos.length ? <tbody><tr className="group"><th colSpan={6}>Giá 1, chương trình có thời hạn, được áp voucher</th></tr>{promos.map(line)}</tbody> : null}
            </table></div>
          )}
        </Card>
        <Card title="Người được sửa giá">
          {editors.length ? (
            <div className="table-wrap"><table><tbody>
              {editors.map((e) => (
                <tr key={e.staff_id}>
                  <td><b>{e.full_name}</b><div className="small muted break">{e.email}</div><div className="small muted">Từ {vnDate(e.added_at)}</div></td>
                  <td>{me?.can_manage_editors ? <div className="actions"><Button kind="danger" onClick={() => void removeEditor(e)}>Bỏ</Button></div> : null}</td>
                </tr>
              ))}
            </tbody></table></div>
          ) : tables ? <p className="muted" style={{ margin: 0 }}>Chưa chỉ định ai.</p> : null}
          <p className="foot">Chỉ người có tên ở đây mới soạn, xuất bản bảng giá và duyệt voucher.</p>
          {me?.can_manage_editors ? (
            <form className="form-row" onSubmit={(e) => void addEditor(e)} style={{ marginTop: 12 }}>
              <label style={{ flex: 1 }}>Email nhân sự<input type="email" value={editorEmail} onChange={(e) => setEditorEmail(e.target.value)} required style={{ width: "100%" }} /></label>
              <Button type="submit">Thêm</Button>
            </form>
          ) : null}
        </Card>
      </div>
      {form ? (
        <Modal wide title={editing ? "Sửa bản nháp" : "Soạn bảng giá mới"} onClose={() => setForm(null)}>
          <form onSubmit={(e) => void save(e)}>
            <div className="form-2">
              <Pick label="Loại" value={form.kind} options={{ standard: "Giá 2, mặc định", promo: "Giá 1, có thời hạn, áp voucher" }} onChange={(kind) => setForm({ ...form, kind: kind as "standard" | "promo" })} />
              <label>Tên bảng<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Giá chuẩn 2027" required minLength={3} /></label>
              <label>Phần A: số km đầu<input type="number" step="0.1" min={0.1} value={form.a_km} onChange={(e) => setForm({ ...form, a_km: e.target.value })} required /></label>
              <label>Giá trọn gói phần A (đ)<input type="number" min={1} value={form.a_price} onChange={(e) => setForm({ ...form, a_price: e.target.value })} required /></label>
              <label>Phần B: đơn giá mỗi km sau (đ)<input type="number" min={1} value={form.b_price_per_km} onChange={(e) => setForm({ ...form, b_price_per_km: e.target.value })} required /></label>
              <label>Ghi chú<input value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} placeholder="Lý do đổi giá" /></label>
              <label>Đổi đơn giá từ km thứ, nếu có<input type="number" step="0.1" min={0.1} value={form.b_until_km} onChange={(e) => setForm({ ...form, b_until_km: e.target.value })} /></label>
              <label>Hệ số sau mốc<input type="number" step="0.01" min={0.1} max={3} value={form.b_factor} disabled={!form.b_until_km} onChange={(e) => setForm({ ...form, b_factor: e.target.value })} /></label>
              {form.kind === "promo" ? <>
                <label>Bắt đầu, giờ Việt Nam<input type="datetime-local" value={form.starts_at} onChange={(e) => setForm({ ...form, starts_at: e.target.value })} required /></label>
                <label>Kết thúc<input type="datetime-local" value={form.ends_at} onChange={(e) => setForm({ ...form, ends_at: e.target.value })} required /><span className="hint">Hết giờ, hệ thống tự quay về Giá 2.</span></label>
              </> : null}
            </div>
            <div className="table-wrap" style={{ margin: 0 }}><table>
              <thead><tr><th>Cước xem trước</th><th className="num">Giờ thường</th><th className="num">Giờ đêm (×1,2)</th><th className="num">Cao điểm (×1,35)</th></tr></thead>
              <tbody>{SAMPLE_KM.map((km) => <tr key={km}><td>{km} km</td>{[1, 1.2, 1.35].map((x) => <td key={x} className="num nowrap">{vnd(fare(form, km, x))}</td>)}</tr>)}</tbody>
            </table></div>
            <p className="hint">Cước xem trước chưa gồm phụ thu đón xa, phí chờ. Lưu nháp chưa đổi giá, phải bấm Xuất bản ở danh sách thì mới áp dụng.</p>
            <FormEnd busy={saving} error={formError ?? ""} onClose={() => setForm(null)} save="Lưu nháp" />
          </form>
        </Modal>
      ) : null}
    </>
  );
}
