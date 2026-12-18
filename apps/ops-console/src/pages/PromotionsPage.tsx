/**
 * Pricing & Promo — mã khuyến mãi công khai (quyền `pricing:promo:write`).
 *
 * Phần giảm do nền tảng chịu: tài xế vẫn nhận đủ phần của mình trên cước gộp, đối soát ngày
 * trừ tổng tiền giảm khi so cước với tiền đã thu. Mã giới thiệu và voucher thưởng giới thiệu do
 * hệ thống tự sinh nên không hiện ở đây.
 *
 * Voucher hôm nay: mã gắn "Hiện ở trang chủ" và đang trong giờ áp dụng sẽ nằm ngay trang chủ app
 * khách. Đặt hằng ngày bằng cách tạo mã cho một ngày (giờ bắt đầu – kết thúc) hoặc nhân bản mã
 * hôm qua sang ngày mai.
 */
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "@/api/client";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";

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
}

const vnd = (v: string | number | null) => (v === null ? "—" : `${Math.round(Number(v)).toLocaleString("vi-VN")}đ`);

const today = () => new Date(Date.now() + 7 * 3600_000).toISOString().slice(0, 10); // ngày theo giờ Việt Nam
const addDay = (d: string, n: number) => new Date(new Date(`${d}T00:00:00Z`).getTime() + n * 86400_000).toISOString().slice(0, 10);
const at = (d: string, hm: string) => new Date(`${d}T${hm}:00+07:00`).toISOString();
const vnDate = (iso: string) => new Date(iso).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
const liveNow = (p: OpsPromotion) => p.is_active && (!p.starts_at || new Date(p.starts_at) <= new Date()) && (!p.ends_at || new Date(p.ends_at) >= new Date());

const EMPTY = { code: "", title: "", description: "", kind: "amount", value: "", max_discount: "", min_fare: "", day: "", from: "00:00", to: "23:59", total_limit: "", per_user_limit: "1", first_trip_only: false, featured: true };

export function PromotionsPage() {
  const [items, setItems] = useState<OpsPromotion[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState(EMPTY);

  const load = useCallback(async () => {
    try {
      setItems(await api.get<OpsPromotion[]>("/ops/promotions"));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  useEffect(() => void load(), [load]);

  async function create(e: FormEvent) {
    e.preventDefault();
    try {
      await api.post("/ops/promotions", {
        code: form.code,
        title: form.title,
        description: form.description || null,
        percent_off: form.kind === "percent" ? Number(form.value) : null,
        amount_off: form.kind === "amount" ? form.value : null,
        max_discount: form.kind === "percent" && form.max_discount ? form.max_discount : null,
        min_fare: form.min_fare || "0",
        starts_at: form.day ? at(form.day, form.from || "00:00") : null,
        ends_at: form.day ? at(form.day, form.to || "23:59") : null,
        featured: form.featured,
        total_limit: form.total_limit ? Number(form.total_limit) : null,
        per_user_limit: Number(form.per_user_limit || "1"),
        first_trip_only: form.first_trip_only,
      });
      setForm(EMPTY);
      await load();
    } catch (err) {
      setError((err as Error).message);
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

  /** Nhân bản sang ngày mai: giữ mức giảm, giới hạn, giờ trong ngày; đổi mã. */
  async function copyToTomorrow(p: OpsPromotion) {
    const base = p.starts_at ? new Date(new Date(p.starts_at).getTime() + 7 * 3600_000).toISOString().slice(0, 10) : today();
    const day = addDay(base, 1);
    const hm = (iso: string | null, d: string) => (iso ? new Date(new Date(iso).getTime() + 7 * 3600_000).toISOString().slice(11, 16) : d);
    const suggested = `${p.code.replace(/\d{4}$/, "")}${day.slice(8, 10)}${day.slice(5, 7)}`;
    const code = window.prompt(`Mã mới cho ngày ${day.split("-").reverse().join("/")}:`, suggested);
    if (!code) return;
    try {
      await api.post(`/ops/promotions/${p.code}/copy`, { code, starts_at: at(day, hm(p.starts_at, "00:00")), ends_at: at(day, hm(p.ends_at, "23:59")) });
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function deactivate(code: string) {
    if (!window.confirm(`Ngừng mã ${code}? Khách đã giữ mã cho chuyến đang chạy vẫn được giảm.`)) return;
    try {
      await api.post(`/ops/promotions/${code}/deactivate`, {});
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <div className="page" style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {error && <ErrorText>{error}</ErrorText>}
      <Card title="Voucher hôm nay trên app khách">
        {!items ? <Empty>Đang tải…</Empty> : !items.filter((p) => p.featured && liveNow(p)).length ? (
          <Empty>Chưa có voucher nào hiện trên trang chủ lúc này. Tạo mã bên dưới và để chọn "Hiện ở trang chủ".</Empty>
        ) : (
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            {items.filter((p) => p.featured && liveNow(p)).map((p) => (
              <div key={p.id} style={{ border: "1px solid var(--line)", borderRadius: 12, padding: "12px 14px", minWidth: 220 }}>
                <strong>{p.percent_off ? `Giảm ${p.percent_off}%` : `Giảm ${vnd(p.amount_off)}`}</strong> · <span className="mono">{p.code}</span>
                <div className="small">{p.title}</div>
                <div className="small muted">{p.ends_at ? `Tới ${vnDate(p.ends_at)}` : "Không hạn"}{p.total_limit ? ` · còn ${p.total_limit - p.used} lượt` : ""}</div>
              </div>
            ))}
          </div>
        )}
      </Card>
      <Card title="Mã đang có">
        {!items ? (
          <Empty>Đang tải…</Empty>
        ) : !items.length ? (
          <Empty>Chưa có mã nào.</Empty>
        ) : (
          <Table head={["Mã", "Nội dung", "Mức giảm", "Điều kiện", "Thời gian", "Đã dùng", "Trang chủ", "Trạng thái", ""]}>
            {items.map((p) => (
              <tr key={p.id}>
                <td><strong>{p.code}</strong></td>
                <td>{p.title}</td>
                <td>{p.percent_off ? `${p.percent_off}%${p.max_discount ? `, tối đa ${vnd(p.max_discount)}` : ""}` : vnd(p.amount_off)}</td>
                <td>
                  {Number(p.min_fare) > 0 ? `Từ ${vnd(p.min_fare)}. ` : ""}
                  {p.first_trip_only ? "Chuyến đầu. " : ""}
                  {p.per_user_limit} lượt/khách
                </td>
                <td className="small">{p.starts_at ? vnDate(p.starts_at) : "Ngay"} → {p.ends_at ? vnDate(p.ends_at) : "không hạn"}</td>
                <td>{p.used}{p.total_limit ? ` / ${p.total_limit}` : ""}</td>
                <td><label style={{ fontWeight: 400 }}><input type="checkbox" checked={p.featured} disabled={!p.is_active} onChange={(e) => void setFeatured(p.code, e.target.checked)} /> Hiện</label></td>
                <td>{p.is_active ? <Badge kind={liveNow(p) ? "ok" : "warn"}>{liveNow(p) ? "Đang chạy" : "Chưa tới / hết giờ"}</Badge> : <Badge kind="muted">Đã ngừng</Badge>}</td>
                <td className="actions">
                  <Button onClick={() => void copyToTomorrow(p)}>Nhân bản sang ngày mai</Button>
                  {p.is_active && <Button kind="danger" onClick={() => deactivate(p.code)}>Ngừng</Button>}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      <Card title="Tạo mã mới">
        <form className="form-row" onSubmit={create}>
          <input placeholder="Mã (vd TET2027)" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })} required minLength={3} />
          <input placeholder="Tiêu đề hiện cho khách" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
          <input placeholder="Mô tả ngắn" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          <select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>
            <option value="amount">Giảm số tiền</option>
            <option value="percent">Giảm theo %</option>
          </select>
          <input placeholder={form.kind === "percent" ? "% giảm (1–100)" : "Số tiền giảm (đ)"} type="number" min={1} value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} required />
          {form.kind === "percent" && <input placeholder="Giảm tối đa (đ)" type="number" min={1} value={form.max_discount} onChange={(e) => setForm({ ...form, max_discount: e.target.value })} />}
          <input placeholder="Cước tối thiểu (đ)" type="number" min={0} value={form.min_fare} onChange={(e) => setForm({ ...form, min_fare: e.target.value })} />
          <input placeholder="Tổng lượt (trống = không giới hạn)" type="number" min={1} value={form.total_limit} onChange={(e) => setForm({ ...form, total_limit: e.target.value })} />
          <input placeholder="Lượt mỗi khách" type="number" min={1} value={form.per_user_limit} onChange={(e) => setForm({ ...form, per_user_limit: e.target.value })} />
          <label>Ngày áp dụng <input type="date" value={form.day} onChange={(e) => setForm({ ...form, day: e.target.value })} /></label>
          <Button onClick={() => setForm({ ...form, day: today() })}>Hôm nay</Button>
          <Button onClick={() => setForm({ ...form, day: addDay(today(), 1) })}>Ngày mai</Button>
          <label>Từ <input type="time" value={form.from} onChange={(e) => setForm({ ...form, from: e.target.value })} /></label>
          <label>Đến <input type="time" value={form.to} onChange={(e) => setForm({ ...form, to: e.target.value })} /></label>
          <label><input type="checkbox" checked={form.featured} onChange={(e) => setForm({ ...form, featured: e.target.checked })} /> Hiện ở trang chủ app khách</label>
          <label><input type="checkbox" checked={form.first_trip_only} onChange={(e) => setForm({ ...form, first_trip_only: e.target.checked })} /> Chỉ chuyến đầu tiên</label>
          <Button type="submit" kind="primary">Tạo mã</Button>
        </form>
      </Card>
    </div>
  );
}
