import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "@/api/client";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { useAuth } from "@/auth/useAuth";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { FormEnd } from "./company";
import { PayBox } from "./money";

interface QrPoint {
  id: string;
  type: "restaurant" | "hotel" | "garage" | "insurance";
  name: string;
  address: string | null;
  lat: number | null;
  lng: number | null;
  active: boolean;
  has_portal: boolean;
  scans: number;
  trips: number;
  commission_rate: string;
  commission_owed: string;
  print_url: string;
  driver_id: string | null;
  driver_name: string | null;
  driver_phone: string | null;
  created_at: string;
}

const TYPE = { restaurant: "Quán", hotel: "Khách sạn", garage: "Gara", insurance: "Bảo hiểm" };
const STATUS = [["active", "Đang dùng"], ["stopped", "Đã ngừng"], ["all", "Tất cả"]] as const;
const PAGE = 100;
const leaky = (p: QrPoint) => p.active && p.scans >= 20 && p.trips < p.scans * 0.05;
const vnd = (v: string) => `${Math.round(Number(v)).toLocaleString("vi-VN")}đ`;
const count = (n: number) => n.toLocaleString("vi-VN");
const day = (iso: string) =>
  new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`).toLocaleDateString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" });

export function QrPointsPage() {
  const ask = useAsk();
  const { can } = useAuth();
  const canEdit = can("partner:partner:write");
  const canPay = can("finance:payout:create");
  const [status, setStatus] = useState<(typeof STATUS)[number][0]>("active");
  const [sort, setSort] = useState("newest");
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [paying, setPaying] = useState<QrPoint | null>(null);
  const [items, setItems] = useState<QrPoint[] | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<{ p: QrPoint; name: string; address: string; rate: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [link, setLink] = useState<{ name: string; url: string } | null>(null);
  const turn = useRef(0);

  const load = useCallback(async (offset = 0) => {
    const mine = ++turn.current;
    try {
      const params = new URLSearchParams({ status, sort, q, limit: String(PAGE), offset: String(offset) });
      const r = await api.get<{ items: QrPoint[]; total: number }>(`/ops/qr-points?${params}`);
      if (mine !== turn.current) return;
      setItems((old) => (offset && old ? [...old, ...r.items] : r.items));
      setTotal(r.total);
      setError(null);
    } catch (e) {
      if (mine === turn.current) setError((e as Error).message);
    }
  }, [status, sort, q]);
  useEffect(() => void load(), [load]);

  async function save(p: QrPoint, change: Partial<Pick<QrPoint, "name" | "address" | "active" | "commission_rate">>) {
    setBusy(true);
    try {
      await api.put(`/ops/qr-points/${p.id}`, { name: p.name, address: p.address ?? "", active: p.active, ...change });
      setEditing(null);
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function portal(p: QrPoint) {
    if (p.has_portal && (await ask({ title: "Cấp link mới?", body: `"${p.name}" đã có link xem số liệu. Cấp link mới thì link cũ hết dùng được.`, confirm: "Cấp link mới" })) === null) return;
    setBusy(true);
    try {
      const r = await api.post<{ url: string }>(`/ops/qr-points/${p.id}/portal`, {});
      setLink({ name: p.name, url: r.url });
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function stop(p: QrPoint) {
    if ((await ask({ title: `Ngừng mã ở "${p.name}"?`, body: `Khách quét tờ đã dán sẽ thấy mã đã ngừng dùng.${p.driver_id ? " Tài xế nhận được thông báo." : ""}`, confirm: "Ngừng mã", danger: true })) !== null) await save(p, { active: false });
  }

  return (
    <>
      <Head note={items ? `${count(total)} mã QR ${{ active: "đang dùng", stopped: "đã ngừng", all: "ở quán, gara" }[status]}${q ? `, khớp "${q}"` : ""}` : error ? "Chưa tải được mã QR" : "Đang tải…"} />
      {editing ? null : <ErrorText>{error}</ErrorText>}
      {link ? (
        <Card title={`Link số liệu cho ${link.name}`} action={<Button onClick={() => setLink(null)}>Đóng</Button>}>
          <p style={{ margin: "0 0 12px" }}>Gửi link này cho chủ quán. Mở ra là thấy lượt quét, số chuyến và hoa hồng, không cần đăng nhập. Link chỉ hiện một lần ở đây.</p>
          <div className="form-row">
            <input readOnly aria-label="Link số liệu" value={link.url} style={{ flex: "1 1 240px" }} onFocus={(e) => e.target.select()} />
            <Button kind="primary" onClick={() => void navigator.clipboard?.writeText(link.url)}>Chép</Button>
          </div>
        </Card>
      ) : null}
      <Card>
        <form className="tools" onSubmit={(e: FormEvent) => { e.preventDefault(); setQ(text.trim()); }}>
          <div className="segmented" role="group" aria-label="Lọc mã">
            {STATUS.map(([k, label]) => <button key={k} type="button" aria-pressed={status === k} onClick={() => setStatus(k)}>{label}</button>)}
          </div>
          <select aria-label="Sắp xếp" value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="newest">Mới tạo trước</option>
            <option value="scans">Quét nhiều nhất</option>
            <option value="trips">Nhiều chuyến nhất</option>
          </select>
          <div className="spacer" />
          <input type="search" aria-label="Tìm mã" placeholder="Tên quán, địa chỉ, tài xế" value={text} onChange={(e) => { setText(e.target.value); if (!e.target.value) setQ(""); }} />
          <Button type="submit">Tìm</Button>
        </form>
        {!items ? (error ? null : <Empty>Đang tải…</Empty>) : !items.length ? (
          <Empty>{q || status !== "active" ? "Không có mã nào khớp." : "Chưa có mã nào. Tài xế tạo mã trong app, mục Tài khoản, rồi dán ở quán hoặc gara. Lượt quét, số chuyến và hoa hồng phải trả hiện ở đây."}</Empty>
        ) : (
          <div className="table-wrap stack"><table>
            <thead><tr><th>Nơi đặt</th><th>Người đưa mã</th><th className="num">Kết quả</th><th className="num">Hoa hồng</th><th>Trạng thái</th><th /></tr></thead>
            <tbody>
            {items.map((p) => (
              <tr key={p.id}>
                <td><strong>{p.name}</strong> <span className="small muted">{TYPE[p.type]}</span><div className="small muted">{p.address ?? "Chưa có địa chỉ"}</div>
                  <div className="small" style={{ display: "flex", gap: 12 }}>
                    {p.active ? <a href={p.print_url} target="_blank" rel="noreferrer">Tờ in</a> : null}
                    {p.lat !== null && p.lng !== null ? <a href={`https://www.google.com/maps?q=${p.lat},${p.lng}`} target="_blank" rel="noreferrer">Bản đồ</a> : null}
                  </div>
                </td>
                <td data-l="Người đưa mã">{p.driver_id ? <>{p.driver_name ?? "Tài xế chưa có tên"}<div className="small muted">{p.driver_phone}</div></> : "GoAn ký"}<div className="small muted">{day(p.created_at)}</div></td>
                <td className="num nowrap" data-l="Kết quả">{count(p.trips)} chuyến<div className="small muted">{count(p.scans)} lượt quét</div>{leaky(p) ? <span title="Khách quét nhiều nhưng hầu như không đặt. Gọi hỏi quán xem khách có đang gọi riêng tài xế không."><Badge kind="warn">Nên gọi hỏi quán</Badge></span> : null}</td>
                <td className="num nowrap" data-l="Hoa hồng">{p.type !== "restaurant" ? "Không có" : <>{Number(p.commission_rate).toLocaleString("vi-VN")}%<div className="small muted">{Number(p.commission_owed) ? `Còn nợ ${vnd(p.commission_owed)}` : "Không nợ"}</div></>}</td>
                <td data-l="Trạng thái"><Badge kind={p.active ? "ok" : "muted"}>{p.active ? "Đang dùng" : "Đã ngừng"}</Badge></td>
                <td><div className="actions one-line">
                  {canPay && p.type === "restaurant" && Number(p.commission_owed) ? <Button kind="primary" disabled={busy} onClick={() => setPaying(p)}>Đã chuyển tiền</Button> : null}
                  {canEdit ? <Button disabled={busy} onClick={() => void portal(p)}>{p.has_portal ? "Cấp lại link" : "Link cho quán"}</Button> : null}
                  {canEdit ? <Button disabled={busy} onClick={() => setEditing({ p, name: p.name, address: p.address ?? "", rate: String(Number(p.commission_rate)) })}>Sửa</Button> : null}
                  {canEdit ? (p.active ? <Button kind="danger" disabled={busy} onClick={() => stop(p)}>Ngừng</Button> : <Button disabled={busy} onClick={() => void save(p, { active: true })}>Bật lại</Button>) : null}
                </div></td>
              </tr>
            ))}
            </tbody>
          </table></div>
        )}
        {items && items.length < total ? <button type="button" className="more" onClick={() => void load(items.length)}>Xem thêm</button> : null}
      </Card>
      {editing ? (
        <Modal title={`Sửa ${editing.p.name}`} onClose={() => setEditing(null)}>
          <form onSubmit={(e) => { e.preventDefault(); void save(editing.p, { name: editing.name, address: editing.address, ...(editing.p.type === "restaurant" ? { commission_rate: editing.rate } : {}) }); }}>
            <label>Tên<input required minLength={2} maxLength={80} value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} /></label>
            <label>Địa chỉ<input required minLength={3} maxLength={255} value={editing.address} onChange={(e) => setEditing({ ...editing, address: e.target.value })} /></label>
            {editing.p.type === "restaurant" ? <label>Hoa hồng, % cước<input required type="number" min={0} max={20} step={0.5} value={editing.rate} onChange={(e) => setEditing({ ...editing, rate: e.target.value })} /></label> : null}
            <FormEnd busy={busy} error={error ?? ""} onClose={() => setEditing(null)} />
          </form>
        </Modal>
      ) : null}
      {paying ? (
        <PayBox title={`Đã chuyển ${vnd(paying.commission_owed)} cho ${paying.name}?`} amount={paying.commission_owed} kinds={["bank", "cash"]} save="Đã chuyển" onClose={() => setPaying(null)}
          onSend={async (p, key) => { await api.post(`/ops/finance/partners/${paying.id}/commission-paid`, { amount: paying.commission_owed, fund_id: p.fund_id, paid_on: p.paid_on }, key); setPaying(null); await load(); }}>
          <p>Trang của quán sẽ ghi là đã trả, sổ có một phiếu chi hoa hồng.</p>
        </PayBox>
      ) : null}
    </>
  );
}
