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
  scans: number;
  trips: number;
  print_url: string;
  driver_id: string | null;
  driver_name: string | null;
  driver_phone: string | null;
  created_at: string;
}

const TYPE = { restaurant: "Quán", hotel: "Khách sạn", garage: "Gara", insurance: "Bảo hiểm" };
const STATUS = [["active", "Đang dùng"], ["stopped", "Đã ngừng"], ["all", "Tất cả"]] as const;
const PAGE = 100;
const count = (n: number) => n.toLocaleString("vi-VN");
const day = (iso: string) =>
  new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`).toLocaleDateString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" });

export function QrPointsPage() {
  const { can } = useAuth();
  const canEdit = can("partner:partner:write");
  const [status, setStatus] = useState<(typeof STATUS)[number][0]>("active");
  const [sort, setSort] = useState("newest");
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [items, setItems] = useState<QrPoint[] | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<{ id: string; name: string; address: string } | null>(null);
  const [busy, setBusy] = useState(false);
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

  async function save(p: QrPoint, change: Partial<Pick<QrPoint, "name" | "address" | "active">>) {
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
      <Card title={items ? `${count(total)} mã` : "Mã QR"}>
        {!items ? (error ? null : <Empty>Đang tải…</Empty>) : !items.length ? (
          <Empty>{q || status !== "active" ? "Không có mã nào khớp." : "Chưa có mã nào. Tài xế tạo mã trong app, mục Tài khoản."}</Empty>
        ) : (
          <Table head={["Nơi đặt", "Người đưa mã", "Lượt quét", "Chuyến xong", "Ngày tạo", "Trạng thái", ""]}>
            {items.map((p) => editing?.id === p.id ? (
              <tr key={p.id}>
                <td colSpan={7}>
                  <form className="form-row" aria-label={`Sửa ${p.name}`} onSubmit={(e) => { e.preventDefault(); void save(p, { name: editing.name, address: editing.address }); }}>
                    <label>Tên<input required minLength={2} maxLength={80} value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} /></label>
                    <label>Địa chỉ<input required minLength={3} maxLength={255} style={{ minWidth: 320 }} value={editing.address} onChange={(e) => setEditing({ ...editing, address: e.target.value })} /></label>
                    <Button type="submit" kind="primary" disabled={busy}>Lưu</Button>
                    <Button disabled={busy} onClick={() => setEditing(null)}>Bỏ</Button>
                  </form>
                </td>
              </tr>
            ) : (
              <tr key={p.id}>
                <td><strong>{p.name}</strong> <span className="small muted">{TYPE[p.type]}</span><div className="small muted">{p.address ?? "Chưa có địa chỉ"}</div></td>
                <td>{p.driver_id ? <>{p.driver_name ?? "Tài xế chưa có tên"}<div className="small muted">{p.driver_phone}</div></> : "GoAn ký"}</td>
                <td>{count(p.scans)}</td>
                <td>{count(p.trips)}</td>
                <td className="small">{day(p.created_at)}</td>
                <td><Badge kind={p.active ? "ok" : "muted"}>{p.active ? "Đang dùng" : "Đã ngừng"}</Badge></td>
                <td className="actions" style={{ flexWrap: "nowrap" }}>
                  {p.active ? <a href={p.print_url} target="_blank" rel="noreferrer">Tờ in</a> : null}
                  {p.lat !== null && p.lng !== null ? <a href={`https://www.google.com/maps?q=${p.lat},${p.lng}`} target="_blank" rel="noreferrer">Bản đồ</a> : null}
                  {canEdit ? <Button disabled={busy} onClick={() => setEditing({ id: p.id, name: p.name, address: p.address ?? "" })}>Sửa</Button> : null}
                  {canEdit ? (p.active ? <Button kind="danger" disabled={busy} onClick={() => stop(p)}>Ngừng</Button> : <Button disabled={busy} onClick={() => void save(p, { active: true })}>Bật lại</Button>) : null}
                </td>
              </tr>
            ))}
          </Table>
        )}
        {items && items.length < total ? <div className="actions" style={{ marginTop: 12 }}><Button onClick={() => void load(items.length)}>Xem thêm</Button></div> : null}
      </Card>
    </div>
  );
}
