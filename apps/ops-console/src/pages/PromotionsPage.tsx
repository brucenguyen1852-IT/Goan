import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "@/api/client";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { FormEnd, Pick } from "./company";

interface OpsPromotion {
  id: string;
  code: string;
  title: string;
  description: string | null;
  percent_off: number | null;
  amount_off: string | null;
  max_discount: string | null;
  min_fare: string;
  starts_at: string | null;
  ends_at: string | null;
  first_trip_only: boolean;
  featured: boolean;
  is_active: boolean;
  total_limit: number | null;
  per_user_limit: number;
  used: number;
  level: number;
  purpose: string | null;
  conditions_note: string | null;
  a_price: string | null;
  b_price_per_km: string | null;
  min_distance_km: string | null;
  approval_status: "pending" | "approved" | "rejected";
  created_at: string | null;
  created_by: string | null;
  approved_by: string | null;
  approved_at: string | null;
  review_note: string | null;
  seen: string;
}
interface Me { is_editor: boolean; can_manage_vouchers: boolean }
interface FareTable { id: string; kind: string; name: string; status: string; starts_at: string | null; ends_at: string | null; running_now: boolean }

const vnd = (v: string | number | null) => (v === null ? "—" : `${Math.round(Number(v)).toLocaleString("vi-VN")}đ`);

const today = () => new Date(Date.now() + 7 * 3600_000).toISOString().slice(0, 10);
const addDay = (d: string, n: number) => new Date(new Date(`${d}T00:00:00Z`).getTime() + n * 86400_000).toISOString().slice(0, 10);
const at = (d: string, hm: string) => new Date(`${d}T${hm}:00+07:00`).toISOString();
const asDate = (iso: string) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
const vnDate = (iso: string) => asDate(iso).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" }).replace("-", "/");
const span = (from: string | null, to: string | null) => !from && !to ? "Không thời hạn" : `${from ? vnDate(from) : "Ngay"} tới ${to ? vnDate(to) : "khi ngừng"}`;
const liveNow = (p: OpsPromotion) => p.approval_status === "approved" && p.is_active && (!p.starts_at || asDate(p.starts_at) <= new Date()) && (!p.ends_at || asDate(p.ends_at) >= new Date());

const EMPTY = { code: "", title: "", description: "", kind: "amount", value: "", max_discount: "", a_price: "", b_price: "", min_fare: "", min_distance_km: "", day: "", until: "", from: "00:00", to: "23:59", total_limit: "", per_user_limit: "1", first_trip_only: false, featured: true, level: "1", purpose: "", conditions_note: "" };

const discountText = (p: OpsPromotion) =>
  p.a_price !== null || p.b_price_per_km !== null
    ? [p.a_price !== null ? `Km đầu ${vnd(p.a_price)}` : null, p.b_price_per_km !== null ? `km sau ${vnd(p.b_price_per_km)}/km` : null].filter(Boolean).join(", ")
    : p.percent_off ? `${p.percent_off}%${p.max_discount ? `, tối đa ${vnd(p.max_discount)}` : ""}` : vnd(p.amount_off);

function ApprovalBadge({ p }: { p: OpsPromotion }) {
  if (p.approval_status === "pending") return <Badge kind="warn">Chờ duyệt</Badge>;
  if (p.approval_status === "rejected") return <Badge kind="bad">Bị từ chối</Badge>;
  if (!p.is_active) return <Badge kind="muted">Đã ngừng</Badge>;
  return <Badge kind={liveNow(p) ? "ok" : "warn"}>{liveNow(p) ? "Đang chạy" : "Ngoài giờ chạy"}</Badge>;
}

export function PromotionsPage() {
  const ask = useAsk();
  const [items, setItems] = useState<OpsPromotion[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [params, setParams] = useSearchParams();
  const [form, setForm] = useState<typeof EMPTY | null>(params.has("tao") ? EMPTY : null);
  useEffect(() => { if (params.has("tao")) setParams({}, { replace: true }); }, []);
  const [me, setMe] = useState<Me | null>(null);
  const [windows, setWindows] = useState<FareTable[] | null>([]);

  const load = useCallback(async () => {
    try {
      setItems(await api.get<OpsPromotion[]>("/ops/promotions"));
      const [m, t] = await Promise.all([api.get<Me>("/ops/pricing/me"), api.get<FareTable[]>("/ops/pricing/tables").catch(() => null)]);
      setMe(m);
      setWindows(t && t.filter((x) => x.status === "active"));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  useEffect(() => void load(), [load]);

  async function create(e: FormEvent) {
    e.preventDefault();
    if (!form || saving) return;
    setSaving(true);
    setFormError(null);
    try {
      await api.post("/ops/promotions", {
        code: form.code,
        title: form.title,
        description: form.description || null,
        percent_off: form.kind === "percent" ? Number(form.value) : null,
        amount_off: form.kind === "amount" ? form.value : null,
        max_discount: form.kind === "percent" && form.max_discount ? form.max_discount : null,
        a_price: form.kind === "price" && form.a_price ? form.a_price : null,
        b_price_per_km: form.kind === "price" && form.b_price ? form.b_price : null,
        min_fare: form.min_fare || "0",
        min_distance_km: form.min_distance_km || null,
        level: Number(form.level || "1"),
        purpose: form.purpose || null,
        conditions_note: form.conditions_note || null,
        starts_at: form.day ? at(form.day, form.from || "00:00") : null,
        ends_at: form.day || form.until ? at(form.until || form.day, form.to || "23:59") : null,
        featured: form.featured,
        total_limit: form.total_limit ? Number(form.total_limit) : null,
        per_user_limit: Number(form.per_user_limit || "1"),
        first_trip_only: form.first_trip_only,
      });
      setForm(null);
      await load();
    } catch (err) {
      setFormError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function setFeatured(code: string, featured: boolean) {
    try {
      await api.post(`/ops/promotions/${code}/featured`, { featured });
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function copyToTomorrow(p: OpsPromotion) {
    const base = p.starts_at ? new Date(new Date(p.starts_at).getTime() + 7 * 3600_000).toISOString().slice(0, 10) : today();
    const day = addDay(base, 1);
    const hm = (iso: string | null, d: string) => (iso ? new Date(new Date(iso).getTime() + 7 * 3600_000).toISOString().slice(11, 16) : d);
    const suggested = `${p.code.replace(/\d{4}$/, "")}${day.slice(8, 10)}${day.slice(5, 7)}`;
    const code = await ask({ title: `Chép ${p.code} sang ngày ${day.split("-").reverse().join("/")}`, confirm: "Tạo mã", field: { label: "Mã mới", type: "text", min: 3, value: suggested } });
    if (!code) return;
    try {
      await api.post(`/ops/promotions/${p.code}/copy`, { code, starts_at: at(day, hm(p.starts_at, "00:00")), ends_at: at(day, hm(p.ends_at, "23:59")) });
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function review(p: OpsPromotion, ok: boolean) {
    const note = await ask(ok ? { title: `Duyệt voucher ${p.code}?`, confirm: "Duyệt", field: { label: "Ghi chú, không bắt buộc" } } : { title: `Từ chối voucher ${p.code}?`, confirm: "Từ chối", danger: true, field: { label: "Lý do", min: 3 } });
    if (note === null) return;
    try {
      await api.post(`/ops/promotions/${p.code}/${ok ? "approve" : "reject"}`, { note: note || null, seen: p.seen });
      await load();
    } catch (err) {
      await load();
      setError((err as Error).message);
    }
  }

  async function remove(code: string) {
    if ((await ask({ title: `Xoá voucher ${code}?`, confirm: "Xoá", danger: true })) === null) return;
    try {
      await api.delete(`/ops/promotions/${code}`);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function deactivate(code: string) {
    if ((await ask({ title: `Ngừng mã ${code}?`, body: "Khách đã giữ mã cho chuyến đang chạy vẫn được giảm.", confirm: "Ngừng mã", danger: true })) === null) return;
    try {
      await api.post(`/ops/promotions/${code}/deactivate`, {});
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const all = items ?? [];
  const pending = all.filter((p) => p.approval_status === "pending");
  const rest = all.filter((p) => p.approval_status !== "pending");
  const shown = all.filter((p) => p.featured && liveNow(p));
  const promos = (windows ?? []).filter((w) => w.kind === "promo");
  const open = () => { setFormError(null); setForm(EMPTY); };

  const row = (p: OpsPromotion) => (
    <tr key={p.id}>
      <td><b>{p.code}</b><div>{discountText(p)}</div><div className="small muted">{p.title}</div>{p.approval_status === "pending" && p.description ? <div className="small muted">{p.description}</div> : null}</td>
      <td data-l="Điều kiện">
        {[`${p.per_user_limit} lượt mỗi khách`, Number(p.min_fare) > 0 ? `cước từ ${vnd(p.min_fare)}` : null, p.min_distance_km ? `từ ${Number(p.min_distance_km).toLocaleString("vi-VN")} km` : null, p.first_trip_only ? "chỉ chuyến đầu" : null].filter(Boolean).join(", ")}
        <div className="small muted">{span(p.starts_at, p.ends_at)}</div>
        {p.conditions_note ? <div className="small muted">{p.conditions_note}</div> : null}
      </td>
      <td className="num nowrap" data-l="Đã dùng">{p.used}{p.total_limit ? ` / ${p.total_limit}` : ""}</td>
      <td data-l="Trang chủ"><label className="inline"><input type="checkbox" aria-label={`Hiện ${p.code} ở trang chủ`} checked={p.featured} disabled={!p.is_active || !me?.can_manage_vouchers} onChange={(e) => void setFeatured(p.code, e.target.checked)} /></label></td>
      <td data-l="Trạng thái">
        <ApprovalBadge p={p} />
        {p.approval_status === "rejected" && p.review_note ? <div className="small muted">{p.review_note}</div> : null}
        <div className="small muted">Mức {p.level}{p.purpose ? `, ${p.purpose}` : ""}</div>
        <div className="small muted">{p.created_by?.split("@")[0] ?? "Hệ thống"} tạo{p.approved_by ? `, ${p.approved_by.split("@")[0]} ${p.approval_status === "rejected" ? "từ chối" : "duyệt"}` : ""}</div>
      </td>
      <td><div className="actions">
        {p.approval_status === "pending" && me?.is_editor ? <><Button kind="primary" onClick={() => void review(p, true)}>Duyệt</Button><Button kind="danger" onClick={() => void review(p, false)}>Từ chối</Button></> : null}
        {me?.can_manage_vouchers ? <Button onClick={() => void copyToTomorrow(p)}>Chép sang mai</Button> : null}
        {me?.can_manage_vouchers && p.is_active && p.approval_status === "approved" ? <Button kind="danger" onClick={() => void deactivate(p.code)}>Ngừng</Button> : null}
        {me?.can_manage_vouchers && p.approval_status !== "approved" ? <Button onClick={() => void remove(p.code)}>Xoá</Button> : null}
      </div></td>
    </tr>
  );

  return (
    <>
      <Head note={items ? `${all.filter(liveNow).length} mã đang chạy${pending.length ? `, ${pending.length} mã chờ duyệt` : ""}` : undefined}>
        {me?.can_manage_vouchers ? <Button kind="primary" onClick={open}><Icon name="plus" />Tạo voucher</Button> : null}
      </Head>
      <ErrorText>{error}</ErrorText>
      {all.length ? (
        <div className="stat-row">
          <div className="stat"><span className="stat-label">Đang chạy</span><span className="stat-value">{all.filter(liveNow).length}</span></div>
          <div className="stat"><span className="stat-label">Chờ duyệt</span><span className="stat-value">{pending.length}</span></div>
          <div className="stat"><span className="stat-label">Khách đang thấy ở trang chủ</span><span className="stat-value">{shown.length}</span></div>
          <div className="stat"><span className="stat-label">Lượt đã dùng</span><span className="stat-value">{all.reduce((n, p) => n + p.used, 0).toLocaleString("vi-VN")}</span></div>
        </div>
      ) : null}
      <div className="grid-2 kd-main kd-promo">
        <Card title="Mã voucher">
          {!items ? (error ? null : <Empty>Đang tải…</Empty>) : !items.length ? (
            <Empty>Chưa có mã nào. Tạo mã rồi gửi duyệt, người được sửa giá duyệt xong khách mới dùng được.{me?.can_manage_vouchers ? <Button onClick={open}>Tạo voucher đầu tiên</Button> : null}</Empty>
          ) : (
            <div className="table-wrap stack"><table>
              <thead><tr><th>Mã</th><th>Điều kiện</th><th className="num">Đã dùng</th><th>Trang chủ</th><th>Trạng thái</th><th /></tr></thead>
              {pending.length ? <tbody><tr className="group"><th colSpan={6}>{me?.is_editor ? "Chờ bạn duyệt" : "Đang chờ người sửa giá duyệt"}</th></tr>{pending.map(row)}</tbody> : null}
              {rest.length ? <tbody>{pending.length ? <tr className="group"><th colSpan={6}>Đã xét</th></tr> : null}{rest.map(row)}</tbody> : null}
            </table></div>
          )}
        </Card>
        <div className="col">
          <Card title="Lúc nào voucher được áp">
            {promos.length ? (
              <><div className="table-wrap"><table><tbody>
                {promos.map((w) => <tr key={w.id}><td><b>{w.name}</b><div className="small muted">{span(w.starts_at, w.ends_at)}</div></td><td className="num"><Badge kind={w.running_now ? "ok" : "warn"}>{w.running_now ? "Đang chạy" : "Sắp tới"}</Badge></td></tr>)}
              </tbody></table></div><p className="foot">Ngoài các giờ này đang tính Giá 2, voucher không áp được.</p></>
            ) : <p className="small" style={{ margin: 0 }}>{!windows ? "Chưa đọc được bảng giá nên không biết voucher áp được lúc nào. Tải lại trang để thử lại." : windows.length ? <>Chưa có Giá 1 nào. Lúc này đang tính Giá 2 nên voucher <b>không áp được</b>. Đặt giờ voucher trùng với một chương trình Giá 1.</> : "Chưa xuất bản bảng giá hai phần, nên voucher đã duyệt chạy theo thời gian của chính nó."}</p>}
          </Card>
          {shown.length ? (
            <Card title="Khách đang thấy ở trang chủ">
              <div className="table-wrap"><table><tbody>
                {shown.map((p) => <tr key={p.id}><td><b>{p.code}</b><div>{discountText(p)}</div><div className="small muted">{p.title}</div></td><td className="num nowrap small muted">{p.ends_at ? `Tới ${vnDate(p.ends_at)}` : "Không hạn"}{p.total_limit ? <div>Còn {p.total_limit - p.used} lượt</div> : null}</td></tr>)}
              </tbody></table></div>
            </Card>
          ) : null}
        </div>
      </div>
      {form ? (
        <Modal wide title="Tạo voucher" onClose={() => setForm(null)}>
          <form onSubmit={(e) => void create(e)}>
            <div className="form-2">
              <label>Mã<input placeholder="TET2027" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })} required minLength={3} /></label>
              <label>Tiêu đề khách thấy<input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required /></label>
              <label>Mô tả ngắn<input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label>
              <label>Mục đích, chỉ nội bộ thấy<input placeholder="Kích cầu Tết" value={form.purpose} onChange={(e) => setForm({ ...form, purpose: e.target.value })} /></label>
              <Pick label="Cách giảm" value={form.kind} options={{ amount: "Giảm số tiền", percent: "Giảm theo %", price: "Giá km đầu, km sau" }} onChange={(kind) => setForm({ ...form, kind })} />
              {form.kind === "price" ? <>
                <label>Giá km đầu, phần A (đ)<input type="number" min={0} value={form.a_price} onChange={(e) => setForm({ ...form, a_price: e.target.value })} /><span className="hint">Để trống thì giữ Giá 1.</span></label>
                <label>Giá mỗi km sau, phần B (đ)<input type="number" min={0} value={form.b_price} onChange={(e) => setForm({ ...form, b_price: e.target.value })} /><span className="hint">Để trống thì giữ Giá 1.</span></label>
              </> : <label>{form.kind === "percent" ? "Giảm bao nhiêu %" : "Số tiền giảm (đ)"}<input type="number" min={1} value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} required /></label>}
              {form.kind === "percent" ? <label>Giảm tối đa (đ)<input type="number" min={1} value={form.max_discount} onChange={(e) => setForm({ ...form, max_discount: e.target.value })} /></label> : null}
              <label>Cước tối thiểu (đ)<input type="number" min={0} value={form.min_fare} onChange={(e) => setForm({ ...form, min_fare: e.target.value })} /></label>
              <label>Quãng đường tối thiểu (km)<input type="number" step="0.1" min={0} value={form.min_distance_km} onChange={(e) => setForm({ ...form, min_distance_km: e.target.value })} /></label>
              <label>Tổng lượt<input placeholder="Không giới hạn" type="number" min={1} value={form.total_limit} onChange={(e) => setForm({ ...form, total_limit: e.target.value })} /></label>
              <label>Lượt mỗi khách<input type="number" min={1} value={form.per_user_limit} onChange={(e) => setForm({ ...form, per_user_limit: e.target.value })} /></label>
              <label>Điều kiện khác khách thấy<input value={form.conditions_note} onChange={(e) => setForm({ ...form, conditions_note: e.target.value })} /></label>
              <Pick label="Mức (level)" value={form.level} options={{ 1: "1", 2: "2", 3: "3", 4: "4", 5: "5" }} onChange={(level) => setForm({ ...form, level })} />
            </div>
            <div className="form-2">
              <label>Từ ngày<input type="date" value={form.day} onChange={(e) => setForm({ ...form, day: e.target.value })} /></label>
              <label>Từ giờ<input type="time" value={form.from} onChange={(e) => setForm({ ...form, from: e.target.value })} /></label>
              <label>Đến ngày<input type="date" min={form.day || today()} value={form.until} onChange={(e) => setForm({ ...form, until: e.target.value })} /></label>
              <label>Đến giờ<input type="time" value={form.to} onChange={(e) => setForm({ ...form, to: e.target.value })} /></label>
            </div>
            <div className="chips">
              <button type="button" onClick={() => setForm({ ...form, day: today(), until: "" })}>Hôm nay</button>
              <button type="button" onClick={() => setForm({ ...form, day: addDay(today(), 1), until: "" })}>Ngày mai</button>
            </div>
            <p className="hint">Trống Từ ngày thì mã chạy ngay khi được duyệt. Trống Đến ngày thì mã chỉ chạy trong ngày bắt đầu, không có ngày bắt đầu thì chạy tới khi bấm Ngừng.</p>
            <label className="inline"><input type="checkbox" checked={form.featured} onChange={(e) => setForm({ ...form, featured: e.target.checked })} />Hiện ở trang chủ app khách</label>
            <label className="inline"><input type="checkbox" checked={form.first_trip_only} onChange={(e) => setForm({ ...form, first_trip_only: e.target.checked })} />Chỉ chuyến đầu tiên</label>
            <FormEnd busy={saving} error={formError ?? ""} onClose={() => setForm(null)} save="Gửi duyệt" />
          </form>
        </Modal>
      ) : null}
    </>
  );
}
