import { useEffect, useState } from "react";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { PhoneButton } from "@/components/PhoneButton";
import { TRIP_STATUS, vnd, when } from "@/lib";
import { useData, useSend } from "./company";

interface Customer {
  id: string;
  full_name: string;
  phone_masked: string | null;
  status: string;
  created_at: string;
  trips: number;
  spent: string;
  last_trip_at: string | null;
}
interface Detail extends Customer {
  vehicle: string | null;
  cancelled: number;
  invited: number;
  recent_trips: { id: string; status: string; requested_at: string | null; pickup_address: string | null; dropoff_address: string | null; fare: string | null; promo_code: string | null; hire_minutes: number | null }[];
  tickets: { id: string; code: string; subject: string; status: string; created_at: string }[];
}

const SEGMENT = { all: "Tất cả", active: "Đi trong 30 ngày", sleeping: "Lâu chưa đi", never: "Chưa đi lần nào", locked: "Đang khoá" };
const SORT = { recent: "Mới nhất", spent: "Chi nhiều nhất", trips: "Đi nhiều nhất" };
const TICKET: Record<string, string> = { new: "Mới", assigned: "Đã giao", waiting_customer: "Chờ khách", escalated: "Đã chuyển cấp", resolved: "Đã xử lý", closed: "Đã đóng" };
const PAGE = 50;

export function CustomersPage() {
  const [segment, setSegment] = useState<keyof typeof SEGMENT>("all");
  const [sort, setSort] = useState<keyof typeof SORT>("recent");
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => {
    const t = setTimeout(() => { setQ(text.trim()); setPage(0); }, 300);
    return () => clearTimeout(t);
  }, [text]);
  const { data, error, reload } = useData<{ total: number; items: Customer[] }>(`/ops/customers?${new URLSearchParams({ segment, sort, q, limit: String(PAGE), offset: String(page * PAGE) })}`);
  return (
    <>
      <Head note={data ? `${data.total.toLocaleString("vi-VN")} khách${q ? " khớp ô tìm" : segment === "all" ? "" : ` ở nhóm ${SEGMENT[segment]}`}` : ""} />
      <ErrorText>{error}</ErrorText>
      <Card>
        <div className="tools">
          <div className="tabs" role="group" aria-label="Nhóm khách">
            {Object.entries(SEGMENT).map(([k, v]) => <button key={k} type="button" aria-pressed={segment === k} onClick={() => { setSegment(k as keyof typeof SEGMENT); setPage(0); }}>{v}</button>)}
          </div>
          <div className="spacer" />
          <input type="search" aria-label="Tìm khách" placeholder="Tên hoặc số điện thoại" value={text} onChange={(e) => setText(e.target.value)} />
          <select aria-label="Xếp theo" value={sort} onChange={(e) => { setSort(e.target.value as keyof typeof SORT); setPage(0); }}>{Object.entries(SORT).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        </div>
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !data.items.length ? <Empty>{q ? "Không có khách nào khớp." : "Chưa có khách nào ở nhóm này."}</Empty> : (
          <div className="stack"><div className="table-wrap"><table>
            <thead><tr><th>Khách</th><th>Điện thoại</th><th className="num">Chuyến</th><th className="num">Đã chi</th><th>Lần đi gần nhất</th><th /></tr></thead>
            <tbody>{data.items.map((c) => (
              <tr key={c.id}>
                <td><b>{c.full_name}</b>{c.status === "active" ? null : <div><Badge kind="bad">Đang khoá</Badge></div>}<div className="small muted">Tham gia {when(c.created_at)}</div></td>
                <td data-l="Điện thoại"><PhoneButton userId={c.id} masked={c.phone_masked} /></td>
                <td className="num" data-l="Chuyến">{c.trips}</td>
                <td className="num nowrap" data-l="Đã chi">{vnd(c.spent)}</td>
                <td className="nowrap" data-l="Lần đi gần nhất">{c.last_trip_at ? when(c.last_trip_at) : <span className="muted">Chưa đi</span>}</td>
                <td><div className="actions one-line"><Button onClick={() => setOpen(c.id)}>Xem hồ sơ</Button></div></td>
              </tr>
            ))}</tbody>
          </table></div></div>
        )}
        {data && data.total > PAGE ? (
          <div className="pager">
            <span className="muted">{page * PAGE + 1} tới {Math.min(data.total, (page + 1) * PAGE)}</span>
            <Button disabled={!page} onClick={() => setPage(page - 1)}>Trang trước</Button>
            <Button disabled={(page + 1) * PAGE >= data.total} onClick={() => setPage(page + 1)}>Trang sau</Button>
          </div>
        ) : null}
      </Card>
      {open ? <CustomerBox id={open} onClose={() => setOpen(null)} onChange={reload} /> : null}
    </>
  );
}

function CustomerBox({ id, onClose, onChange }: { id: string; onClose: () => void; onChange: () => unknown }) {
  const { can } = useAuth();
  const ask = useAsk();
  const { data: c, error, reload } = useData<Detail>(`/ops/customers/${id}`);
  const { busy, error: failed, send } = useSend(() => Promise.all([reload(), onChange()]));

  async function toggle(d: Detail) {
    const lock = d.status === "active";
    const reason = await ask({
      title: lock ? `Khoá ${d.full_name}?` : `Mở khoá cho ${d.full_name}?`,
      body: lock ? "Khách không đăng nhập và đặt chuyến được nữa cho tới khi mở khoá." : "Khách đăng nhập và đặt chuyến lại được ngay.",
      confirm: lock ? "Khoá khách" : "Mở khoá",
      danger: lock,
      field: { label: "Lý do", min: 10, quick: lock ? ["Đe doạ hoặc hành hung tài xế", "Đặt chuyến giả nhiều lần", "Không trả tiền chuyến"] : ["Đã xác minh, khoá nhầm", "Khách đã trả đủ tiền"] },
    });
    if (reason) await send(() => api.post(`/ops/customers/${d.id}/${lock ? "lock" : "unlock"}`, { reason }));
  }

  return (
    <Modal title={c?.full_name ?? "Hồ sơ khách"} onClose={onClose} wide>
      <ErrorText>{error || failed}</ErrorText>
      {!c ? (error ? null : <Empty>Đang tải…</Empty>) : (
        <div className="profile">
          <dl className="meta">
            <div><dt>Điện thoại</dt><dd><PhoneButton userId={c.id} masked={c.phone_masked} /></dd></div>
            <div><dt>Xe</dt><dd>{c.vehicle ?? "Chưa khai"}</dd></div>
            <div><dt>Chuyến đã đi</dt><dd>{c.trips}</dd></div>
            <div><dt>Đã chi</dt><dd>{vnd(c.spent)}</dd></div>
            <div><dt>Chuyến huỷ, không có tài xế</dt><dd>{c.cancelled}</dd></div>
            <div><dt>Bạn đã giới thiệu</dt><dd>{c.invited}</dd></div>
          </dl>
          <h3>Chuyến gần đây</h3>
          {!c.recent_trips.length ? <p className="muted">Chưa đặt chuyến nào.</p> : (
            <div className="table-wrap"><table>
              <thead><tr><th>Lúc</th><th>Lộ trình</th><th>Trạng thái</th><th className="num">Cước</th></tr></thead>
              <tbody>{c.recent_trips.map((t) => (
                <tr key={t.id}>
                  <td className="nowrap">{when(t.requested_at)}</td>
                  <td className="route-cell"><span>{t.pickup_address}</span><span>{t.hire_minutes ? `Thuê ${t.hire_minutes / 60} giờ` : t.dropoff_address}</span></td>
                  <td>{TRIP_STATUS[t.status] ?? t.status}</td>
                  <td className="num nowrap">{vnd(t.fare)}{t.promo_code ? <div className="small muted">Mã {t.promo_code}</div> : null}</td>
                </tr>
              ))}</tbody>
            </table></div>
          )}
          <h3>Phiếu hỗ trợ</h3>
          {!c.tickets.length ? <p className="muted">Chưa gửi phiếu nào.</p> : (
            <ul className="plain">{c.tickets.map((t) => <li key={t.id}><b>{t.subject}</b> <span className="small muted">{t.code}, {TICKET[t.status] ?? t.status}, {when(t.created_at)}</span></li>)}</ul>
          )}
        </div>
      )}
      <footer>
        {c && can("user:account:lock") ? <Button kind={c.status === "active" ? "danger" : "default"} disabled={busy} onClick={() => void toggle(c)}>{c.status === "active" ? "Khoá khách" : "Mở khoá"}</Button> : null}
        <Button kind="primary" onClick={onClose}>Xong</Button>
      </footer>
    </Modal>
  );
}
