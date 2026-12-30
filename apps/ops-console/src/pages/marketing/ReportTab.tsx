import { useState } from "react";
import { Card, Empty, ErrorText } from "@goan/ui";
import { Head } from "@/components/Head";
import { vnd } from "@/lib";
import { MonthPick, today, useData } from "../company";
import { channelName, type ChannelRow } from "./shared";

interface Report {
  new_accounts: number;
  first_trips: number;
  returning: number;
  referred: number;
  site_leads: number;
  spend: string;
  discount: string;
  cost_per_customer: string | null;
  channels: ChannelRow[];
  vouchers: { code: string; trips: number; fares: string; discount: string; commission: string }[];
  places: { name: string; trips: number; scans: number }[];
}

export function ReportTab() {
  const [period, setPeriod] = useState(today().slice(0, 7));
  const { data: r, error } = useData<Report>(`/ops/company/marketing/report?period=${period}`);
  return (
    <>
      <Head><MonthPick value={period} onChange={setPeriod} /></Head>
      <ErrorText>{error}</ErrorText>
      {!r && !error ? <Card><Empty>Đang tải…</Empty></Card> : null}
      {r ? (
        <>
          <div className="stat-row">
            <div className="stat"><span className="stat-label">Khách đi chuyến đầu</span><span className="stat-value">{r.first_trips}</span><span className="stat-sub">{r.new_accounts} tài khoản mới, {r.referred} do bạn bè giới thiệu</span></div>
            <div className="stat"><span className="stat-label">Khách cũ đi lại</span><span className="stat-value">{r.returning}</span></div>
            <div className="stat"><span className="stat-label">Tiền để có một khách mới</span><span className="stat-value">{r.cost_per_customer ? vnd(r.cost_per_customer) : "Chưa tính được"}</span><span className="stat-sub">Quảng cáo {vnd(r.spend)}, voucher {vnd(r.discount)}</span></div>
            <div className="stat"><span className="stat-label">Quán, gara gửi từ website</span><span className="stat-value">{r.site_leads}</span></div>
          </div>
          <Channels rows={r.channels} />
          <div className="grid-2">
            <Card title="Voucher trong tháng">
              {!r.vouchers.length ? <Empty>Chưa chuyến nào dùng voucher.</Empty> : (
                <div className="table-wrap"><table>
                  <thead><tr><th>Mã</th><th className="num">Chuyến</th><th className="num">Tổng cước</th><th className="num">Đã giảm</th><th className="num">Hoa hồng thu về</th></tr></thead>
                  <tbody>{r.vouchers.map((v) => <tr key={v.code}><td className="mono">{v.code}</td><td className="num">{v.trips}</td><td className="num nowrap">{vnd(v.fares)}</td><td className="num nowrap">{vnd(v.discount)}</td><td className="num nowrap">{vnd(v.commission)}</td></tr>)}</tbody>
                </table></div>
              )}
            </Card>
            <Card title="Quán, gara mang khách về">
              {!r.places.length ? <Empty>Chưa có chuyến nào từ mã QR.</Empty> : (
                <div className="table-wrap"><table>
                  <thead><tr><th>Nơi</th><th className="num">Chuyến</th><th className="num">Lượt quét từ đầu</th></tr></thead>
                  <tbody>{r.places.map((p, i) => <tr key={`${p.name}-${i}`}><td>{p.name}</td><td className="num">{p.trips}</td><td className="num">{p.scans}</td></tr>)}</tbody>
                </table></div>
              )}
            </Card>
          </div>
        </>
      ) : null}
    </>
  );
}

const COLUMNS = ["Mở link", "Bấm tải app", "Khách nói biết từ kênh", "Đi chuyến đầu", "Đã chi", "Một khách mới tốn"];

function Channels({ rows }: { rows: ChannelRow[] }) {
  const used = rows
    .filter((c) => c.visits || c.downloads || c.heard || c.first_trips || Number(c.spend))
    .sort((a, b) => Number(a.channel === null) - Number(b.channel === null) || b.first_trips - a.first_trips || b.heard - a.heard);
  return (
    <Card title="Từng kênh trong tháng">
      {!used.length ? <Empty>Tháng này chưa có lượt mở link, câu trả lời hay khoản quảng cáo nào.</Empty> : (
        <div className="table-wrap stack"><table>
          <thead><tr><th>Kênh</th>{COLUMNS.map((c) => <th key={c} className="num">{c}</th>)}</tr></thead>
          <tbody>
          {used.map((c) => (
            <tr key={c.channel ?? ""}>
              <td className="nowrap"><b>{channelName(c.channel)}</b></td>
              <td className="num" data-l={COLUMNS[0]}>{c.visits.toLocaleString("vi-VN")}</td>
              <td className="num" data-l={COLUMNS[1]}>{c.downloads.toLocaleString("vi-VN")}</td>
              <td className="num" data-l={COLUMNS[2]}>{c.channel === null ? <span className="muted">{c.heard.toLocaleString("vi-VN")} người chưa trả lời</span> : c.heard.toLocaleString("vi-VN")}</td>
              <td className="num" data-l={COLUMNS[3]}>{c.first_trips.toLocaleString("vi-VN")}</td>
              <td className="num nowrap" data-l={COLUMNS[4]}>{vnd(c.spend)}</td>
              <td className="num nowrap" data-l={COLUMNS[5]}>{!Number(c.spend) || c.channel === null ? <span className="muted">Không tính</span> : c.cost_per_customer ? vnd(c.cost_per_customer) : <span className="muted">Chưa có khách</span>}</td>
            </tr>
          ))}
          </tbody>
        </table></div>
      )}
      <p className="foot">Mỗi cột đếm riêng, không phải cùng một nhóm người. Bấm tải app chưa chắc đã cài. Đi chuyến đầu tính theo kênh khách tự nói. Tiền của từng kênh lấy từ sổ thu chi, chưa gồm voucher; tháng chưa ghi đủ sổ thì số này thấp hơn thật.</p>
    </Card>
  );
}
