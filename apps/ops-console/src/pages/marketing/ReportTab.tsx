import { useState } from "react";
import { Card, Empty, ErrorText, Table } from "@goan/ui";
import { vnd } from "@/lib";
import { MonthPick, today, useData } from "../company";
import { CHANNEL } from "./shared";

interface ChannelRow { channel: string | null; visits: number; downloads: number; heard: number; first_trips: number; spend: string; cost_per_customer: string | null }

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
      <div className="bar"><MonthPick value={period} onChange={setPeriod} /></div>
      <ErrorText>{error}</ErrorText>
      {!r && !error ? <Empty>Đang tải…</Empty> : null}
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
                <Table head={["Mã", "Chuyến", "Tổng cước", "Đã giảm", "Hoa hồng thu về"]}>
                  {r.vouchers.map((v) => <tr key={v.code}><td className="mono">{v.code}</td><td>{v.trips}</td><td className="nowrap">{vnd(v.fares)}</td><td className="nowrap">{vnd(v.discount)}</td><td className="nowrap">{vnd(v.commission)}</td></tr>)}
                </Table>
              )}
            </Card>
            <Card title="Quán, gara mang khách về">
              {!r.places.length ? <Empty>Chưa có chuyến nào từ mã QR.</Empty> : (
                <Table head={["Nơi", "Chuyến", "Lượt quét từ đầu"]}>
                  {r.places.map((p, i) => <tr key={`${p.name}-${i}`}><td>{p.name}</td><td>{p.trips}</td><td>{p.scans}</td></tr>)}
                </Table>
              )}
            </Card>
          </div>
          <p className="hint">Tiền quảng cáo lấy từ sổ thu chi, loại Quảng cáo, in ấn. Tháng nào chưa ghi sổ thì con số trên thấp hơn thật.</p>
        </>
      ) : null}
    </>
  );
}

const channelName = (key: string | null) => (key === null ? "Chưa rõ kênh" : key === "friend" ? "Bạn bè giới thiệu" : (CHANNEL[key] ?? key));

function Channels({ rows }: { rows: ChannelRow[] }) {
  const used = rows
    .filter((c) => c.visits || c.downloads || c.heard || c.first_trips || Number(c.spend))
    .sort((a, b) => Number(a.channel === null) - Number(b.channel === null) || b.first_trips - a.first_trips || b.heard - a.heard);
  return (
    <Card title="Từng kênh trong tháng">
      {!used.length ? <Empty>Tháng này chưa có lượt mở link, câu trả lời hay khoản quảng cáo nào.</Empty> : (
        <Table head={["Kênh", "Lượt mở link", "Bấm tải app", "Khách nói biết từ kênh", "Đi chuyến đầu", "Tiền đã chi", "Tiền cho một khách mới"]}>
          {used.map((c) => (
            <tr key={c.channel ?? ""}>
              <td className="nowrap"><b>{channelName(c.channel)}</b></td>
              <td>{c.visits.toLocaleString("vi-VN")}</td>
              <td>{c.downloads.toLocaleString("vi-VN")}</td>
              <td>{c.channel === null ? <span className="muted">{c.heard.toLocaleString("vi-VN")} người chưa trả lời</span> : c.heard.toLocaleString("vi-VN")}</td>
              <td>{c.first_trips.toLocaleString("vi-VN")}</td>
              <td className="nowrap">{vnd(c.spend)}</td>
              <td className="nowrap">{!Number(c.spend) || c.channel === null ? <span className="muted">Không tính</span> : c.cost_per_customer ? vnd(c.cost_per_customer) : <span className="muted">Chưa có khách</span>}</td>
            </tr>
          ))}
        </Table>
      )}
      <p className="hint mk-c-after">Mỗi cột đếm riêng, không phải cùng một nhóm người. Bấm tải app là bấm nút tải trên website, chưa chắc đã cài. Khách nói biết từ kênh là câu trả lời cho câu hỏi trong app, và cột đi chuyến đầu tính theo câu trả lời đó. Tiền cho một khách mới chỉ tính tiền quảng cáo đã ghi cho kênh, chưa gồm voucher.</p>
    </Card>
  );
}
