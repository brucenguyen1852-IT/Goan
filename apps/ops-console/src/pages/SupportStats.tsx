import { useEffect, useState } from "react";
import { api } from "@/api/client";
import { Head } from "@/components/Head";
import { Button, Card, Empty, ErrorText } from "@goan/ui";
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

export function SupportStats({ onBack }: { onBack: () => void }) {
  const [stats, setStats] = useState<Stats | null>(null);
  const [days, setDays] = useState(30);
  const [error, setError] = useState("");
  useEffect(() => {
    api.get<Stats>(`/ops/support/stats?days=${days}`).then((s) => { setStats(s); setError(""); }).catch((e) => setError(message(e)));
  }, [days]);

  return (
    <>
      <Head note={`Chất lượng hỗ trợ trong ${days} ngày qua`}>
        <select aria-label="Khoảng thời gian" value={days} onChange={(e) => setDays(Number(e.target.value))}>
          <option value={7}>7 ngày</option>
          <option value={30}>30 ngày</option>
          <option value={90}>90 ngày</option>
        </select>
        <Button onClick={onBack}>Về hàng đợi</Button>
      </Head>
      <ErrorText>{error}</ErrorText>
      {stats ? (
        <div className="stat-row">
          <Stat label="Tổng phiếu" value={stats.tong_ticket} sub={`${stats.dang_mo} đang mở`} />
          <Stat label="Quá hạn chưa trả lời" value={stats.qua_han_chua_phan_hoi} bad={stats.qua_han_chua_phan_hoi > 0} />
          <Stat label="Trả lời lần đầu sau" value={time(stats.phan_hoi_dau_phut)} />
          <Stat label="Xong một phiếu sau" value={time(stats.xu_ly_phut)} />
          <Stat label="Trả lời đúng hạn" value={pct(stats.ty_le_dat_sla)} />
          <Stat label="Bị mở lại" value={pct(stats.ty_le_reopen)} />
        </div>
      ) : null}
      <Card title="Theo người xử lý">
        {!stats ? (error ? null : <Empty>Đang tải…</Empty>) : stats.agents.length ? (
            <div className="table-wrap"><table>
              <thead><tr><th>Người xử lý</th><th className="num">Phiếu</th><th className="num">Đang mở</th><th className="num">Đã đóng</th><th className="num">Trả lời lần đầu</th><th className="num">Xong phiếu</th><th className="num">Đúng hạn</th><th className="num">Bị mở lại</th></tr></thead>
              <tbody>{stats.agents.map((a) => (
                <tr key={a.agent_id}>
                  <td>{a.agent_name ?? "Chưa ai nhận"}</td>
                  <td className="num" data-l="Phiếu">{a.tickets}</td>
                  <td className="num" data-l="Đang mở">{a.dang_mo}</td>
                  <td className="num" data-l="Đã đóng">{a.da_ket_luan}</td>
                  <td className="num nowrap" data-l="Trả lời lần đầu">{time(a.phan_hoi_dau_phut)}</td>
                  <td className="num nowrap" data-l="Xong phiếu">{time(a.xu_ly_phut)}</td>
                  <td className="num" data-l="Đúng hạn">{pct(a.ty_le_dat_sla)}</td>
                  <td className="num" data-l="Bị mở lại">{pct(a.ty_le_reopen)}</td>
                </tr>
              ))}</tbody>
            </table></div>
          ) : <Empty>Chưa có phiếu nào trong khoảng này.</Empty>}
      </Card>
    </>
  );
}

function Stat({ label, value, sub, bad }: { label: string; value: string | number; sub?: string; bad?: boolean }) {
  return <div className="stat"><span className="stat-label">{label}</span><span className={bad ? "stat-value bad" : "stat-value"}>{value}</span>{sub ? <span className="stat-sub">{sub}</span> : null}</div>;
}
