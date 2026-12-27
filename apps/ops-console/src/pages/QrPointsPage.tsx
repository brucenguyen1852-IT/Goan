/**
 * Mã QR ở quán, gara. Phần lớn do tài xế tự tạo trong app: họ gõ tên và địa chỉ, mà hai dòng này hiện
 * trên trang mang tên GoAn, nên ở đây sửa được tên sai và ngừng được mã đặt bừa. Sửa tên không làm
 * đổi mã, tờ đã in vẫn dùng được.
 */
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";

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
/** Khách quét nhiều mà hầu như không ai đặt: nên gọi hỏi quán, có thể tài xế đang nhận khách riêng. */
const leaky = (p: QrPoint) => p.active && p.scans >= 20 && p.trips < p.scans * 0.05;
const vnd = (v: string) => `${Math.round(Number(v)).toLocaleString("vi-VN")}đ`;
const count = (n: number) => n.toLocaleString("vi-VN");
const day = (iso: string) =>
  new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`).toLocaleDateString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" });

export function QrPointsPage() {
  const { can } = useAuth();
  const canEdit = can("partner:partner:write");
  const canPay = can("finance:payout:create");
  const [status, setStatus] = useState<(typeof STATUS)[number][0]>("active");
  const [sort, setSort] = useState("newest");
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [items, setItems] = useState<QrPoint[] | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<{ id: string; name: string; address: string; rate: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [link, setLink] = useState<{ name: string; url: string } | null>(null);
  const turn = useRef(0);

  const load = useCallback(async (offset = 0) => {
    const mine = ++turn.current; // đổi bộ lọc nhanh: câu trả lời cũ về muộn không được đè câu mới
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

  /** Link chỉ hiện đúng lúc cấp: máy chủ giữ bản băm nên không xem lại được. */
  async function portal(p: QrPoint) {
    if (p.has_portal && !window.confirm(`"${p.name}" đã có link xem số liệu. Cấp link mới thì link cũ hết dùng được. Tiếp tục?`)) return;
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

  /** GoAn chuyển khoản tay cho quán; nút này chỉ ghi sổ, nên phải chuyển xong rồi mới bấm. */
  async function paid(p: QrPoint) {
    if (!window.confirm(`Bạn đã chuyển ${vnd(p.commission_owed)} cho "${p.name}"? Trang của quán sẽ ghi là đã trả.`)) return;
    setBusy(true);
    try {
      await api.post(`/ops/finance/partners/${p.id}/commission-paid`, { amount: p.commission_owed });
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function stop(p: QrPoint) {
    if (window.confirm(`Ngừng mã ở "${p.name}"? Khách quét tờ đã dán sẽ thấy mã đã ngừng dùng.${p.driver_id ? " Tài xế nhận được thông báo." : ""}`)) void save(p, { active: false });
  }

  return (
    <div className="page" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <form className="form-row" onSubmit={(e: FormEvent) => { e.preventDefault(); setQ(text.trim()); }}>
        <div className="segmented" role="group" aria-label="Lọc mã">
          {STATUS.map(([k, label]) => <button key={k} type="button" aria-pressed={status === k} onClick={() => setStatus(k)}>{label}</button>)}
        </div>
        <select aria-label="Sắp xếp" value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="newest">Mới tạo trước</option>
          <option value="scans">Quét nhiều nhất</option>
          <option value="trips">Nhiều chuyến nhất</option>
        </select>
        <input type="search" style={{ minWidth: 260 }} aria-label="Tìm mã" placeholder="Tên quán, địa chỉ, tài xế" value={text} onChange={(e) => { setText(e.target.value); if (!e.target.value) setQ(""); }} />
        <Button type="submit">Tìm</Button>
      </form>
      <ErrorText>{error}</ErrorText>
      {link ? (
        <Card title={`Link số liệu cho ${link.name}`} action={<Button onClick={() => setLink(null)}>Đóng</Button>}>
          <p style={{ marginTop: 0 }}>Gửi link này cho chủ quán. Mở ra là thấy lượt quét, số chuyến và hoa hồng, không cần đăng nhập. Link chỉ hiện một lần ở đây.</p>
          <div className="form-row">
            <input readOnly aria-label="Link số liệu" value={link.url} style={{ flex: 1, minWidth: 320 }} onFocus={(e) => e.target.select()} />
            <Button kind="primary" onClick={() => void navigator.clipboard?.writeText(link.url)}>Chép</Button>
          </div>
        </Card>
      ) : null}
      <Card title={items ? `${count(total)} mã` : "Mã QR"}>
        {!items ? (error ? null : <Empty>Đang tải…</Empty>) : !items.length ? (
          <Empty>{q || status !== "active" ? "Không có mã nào khớp." : "Chưa có mã nào. Tài xế tạo mã trong app, mục Tài khoản."}</Empty>
        ) : (
          <Table head={["Nơi đặt", "Người đưa mã", "Kết quả", "Hoa hồng", "Trạng thái", ""]}>
            {items.map((p) => editing?.id === p.id ? (
              <tr key={p.id}>
                <td colSpan={6}>
                  <form className="form-row" aria-label={`Sửa ${p.name}`} onSubmit={(e) => { e.preventDefault(); void save(p, { name: editing.name, address: editing.address, ...(p.type === "restaurant" ? { commission_rate: editing.rate } : {}) }); }}>
                    <label>Tên<input required minLength={2} maxLength={80} value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} /></label>
                    <label>Địa chỉ<input required minLength={3} maxLength={255} style={{ minWidth: 320 }} value={editing.address} onChange={(e) => setEditing({ ...editing, address: e.target.value })} /></label>
                    {p.type === "restaurant" ? <label>Hoa hồng (% cước)<input required type="number" min={0} max={20} step={0.5} style={{ width: 110 }} value={editing.rate} onChange={(e) => setEditing({ ...editing, rate: e.target.value })} /></label> : null}
                    <Button type="submit" kind="primary" disabled={busy}>Lưu</Button>
                    <Button disabled={busy} onClick={() => setEditing(null)}>Bỏ</Button>
                  </form>
                </td>
              </tr>
            ) : (
              <tr key={p.id}>
                <td><strong>{p.name}</strong> <span className="small muted">{TYPE[p.type]}</span><div className="small muted">{p.address ?? "Chưa có địa chỉ"}</div>
                  <div className="small" style={{ display: "flex", gap: 12 }}>
                    {p.active ? <a href={p.print_url} target="_blank" rel="noreferrer">Tờ in</a> : null}
                    {p.lat !== null && p.lng !== null ? <a href={`https://www.google.com/maps?q=${p.lat},${p.lng}`} target="_blank" rel="noreferrer">Bản đồ</a> : null}
                  </div>
                </td>
                <td>{p.driver_id ? <>{p.driver_name ?? "Tài xế chưa có tên"}<div className="small muted">{p.driver_phone}</div></> : "GoAn ký"}<div className="small muted">{day(p.created_at)}</div></td>
                <td style={{ whiteSpace: "nowrap" }}>{count(p.trips)} chuyến<div className="small muted">{count(p.scans)} lượt quét</div>{leaky(p) ? <span title="Khách quét nhiều nhưng hầu như không đặt. Gọi hỏi quán xem khách có đang gọi riêng tài xế không."><Badge kind="warn">Nên gọi hỏi quán</Badge></span> : null}</td>
                <td style={{ whiteSpace: "nowrap" }}>{p.type !== "restaurant" ? "Không có" : <>{Number(p.commission_rate).toLocaleString("vi-VN")}%<div className="small muted">{Number(p.commission_owed) ? `Còn nợ ${vnd(p.commission_owed)}` : "Không nợ"}</div>{canPay && Number(p.commission_owed) ? <Button disabled={busy} onClick={() => void paid(p)}>Đã chuyển tiền</Button> : null}</>}</td>
                <td><Badge kind={p.active ? "ok" : "muted"}>{p.active ? "Đang dùng" : "Đã ngừng"}</Badge></td>
                <td><div className="actions" style={{ whiteSpace: "nowrap" }}>
                  {canEdit ? <Button disabled={busy} onClick={() => void portal(p)}>{p.has_portal ? "Cấp lại link" : "Link cho quán"}</Button> : null}
                  {canEdit ? <Button disabled={busy} onClick={() => setEditing({ id: p.id, name: p.name, address: p.address ?? "", rate: String(Number(p.commission_rate)) })}>Sửa</Button> : null}
                  {canEdit ? (p.active ? <Button kind="danger" disabled={busy} onClick={() => stop(p)}>Ngừng</Button> : <Button disabled={busy} onClick={() => void save(p, { active: true })}>Bật lại</Button>) : null}
                </div></td>
              </tr>
            ))}
          </Table>
        )}
        {items && items.length < total ? <div className="actions" style={{ marginTop: 12 }}><Button onClick={() => void load(items.length)}>Xem thêm</Button></div> : null}
      </Card>
    </div>
  );
}
