import { useEffect, useState } from "react";
import { api } from "@/api/client";
import { Card, Empty, ErrorText, Table } from "@goan/ui";
import { message } from "@/lib";

interface Row {
  tickets: number;
  dang_mo: number;
  phan_hoi_dau_phut: number | null;
  xu_ly_phut: number | null;
  ty_le_reopen: number;
  ty_le_dat_sla: number | null;
}

interface Stats extends Omit<Row, "tickets"> {
  tong_ticket: number;
  qua_han_chua_phan_hoi: number;
  agents: (Row & { agent_id: string; agent_name: string | null; da_ket_luan: number })[];
}

const time = (m: number | null) => (m === null ? "—" : m < 90 ? `${Math.round(m)} phút` : `${(m / 60).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} giờ`);
const pct = (v: number | null) => (v === null ? "—" : `${Math.round(v * 100)}%`);

export function SupportStats() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [days, setDays] = useState(30);
  const [error, setError] = useState("");
  useEffect(() => {
    api.get<Stats>(`/ops/support/stats?days=${days}`).then((s) => { setStats(s); setError(""); }).catch((e) => setError(message(e)));
  }, [days]);

  return (
    <Card title="Chất lượng hỗ trợ" action={
      <select aria-label="Khoảng thời gian" value={days} onChange={(e) => setDays(Number(e.target.value))}>
        <option value={7}>7 ngày</option>
        <option value={30}>30 ngày</option>
        <option value={90}>90 ngày</option>
      </select>
    }>
      <ErrorText>{error}</ErrorText>
      {!stats ? <Empty>Đang tải…</Empty> : (
        <>
          <dl className="meta">
            <div><dt>Tổng phiếu</dt><dd>{stats.tong_ticket}</dd></div>
            <div><dt>Đang mở</dt><dd>{stats.dang_mo}</dd></div>
            <div><dt>Quá hạn chưa trả lời</dt><dd>{stats.qua_han_chua_phan_hoi}</dd></div>
            <div><dt>Trả lời lần đầu sau</dt><dd>{time(stats.phan_hoi_dau_phut)}</dd></div>
            <div><dt>Xong một phiếu sau</dt><dd>{time(stats.xu_ly_phut)}</dd></div>
            <div><dt>Trả lời đúng hạn</dt><dd>{pct(stats.ty_le_dat_sla)}</dd></div>
            <div><dt>Bị mở lại</dt><dd>{pct(stats.ty_le_reopen)}</dd></div>
          </dl>
          {stats.agents.length ? (
            <Table head={["Người xử lý", "Phiếu", "Đang mở", "Đã đóng", "Trả lời lần đầu", "Xong phiếu", "Đúng hạn", "Bị mở lại"]}>
              {stats.agents.map((a) => (
                <tr key={a.agent_id}>
                  <td>{a.agent_name ?? "Chưa ai nhận"}</td>
                  <td>{a.tickets}</td>
                  <td>{a.dang_mo}</td>
                  <td>{a.da_ket_luan}</td>
                  <td>{time(a.phan_hoi_dau_phut)}</td>
                  <td>{time(a.xu_ly_phut)}</td>
                  <td>{pct(a.ty_le_dat_sla)}</td>
                  <td>{pct(a.ty_le_reopen)}</td>
                </tr>
              ))}
            </Table>
          ) : <Empty>Chưa có phiếu nào trong khoảng này.</Empty>}
        </>
      )}
    </Card>
  );
}
