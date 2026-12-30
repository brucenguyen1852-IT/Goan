import { type CSSProperties } from "react";
import { Link } from "react-router-dom";
import { Card, Empty, ErrorText } from "@goan/ui";
import { vnd } from "@/lib";
import { today, useData } from "../company";
import { BASE, channelName, type ChannelRow } from "./shared";

const n = (v: number) => v.toLocaleString("vi-VN");

export function ChannelBars() {
  const period = today().slice(0, 7);
  const { data, error } = useData<{ channels: ChannelRow[] }>(`${BASE}/report?period=${period}`);
  const rows = (data?.channels ?? []).filter((c) => c.channel && (c.visits || c.downloads || c.first_trips)).sort((a, b) => b.first_trips - a.first_trips || b.downloads - a.downloads);
  const top = (key: "visits" | "downloads" | "first_trips") => Math.max(1, ...rows.map((r) => r[key]));
  const bar = (r: ChannelRow, key: "visits" | "downloads" | "first_trips", i: number, name: string) => (
    <span data-name={name}><i className={key} style={{ width: `${(r[key] / top(key)) * 70}%`, "--n": i } as CSSProperties} />{n(r[key])}</span>
  );
  return (
    <Card title={`Kênh nào ra khách thật, tháng ${Number(period.slice(5))}`} action={<Link to="?tab=report">Xem đủ số liệu</Link>}>
      <ErrorText>{error}</ErrorText>
      {rows.length ? (
        <div className="chs">
          <div className="ch head" aria-hidden="true"><span>Kênh</span><span>Mở link</span><span>Bấm tải app</span><span>Đi chuyến đầu</span><span>Một khách mới tốn</span></div>
          {rows.map((r, i) => (
            <div key={r.channel} className="ch">
              <b>{channelName(r.channel)}</b>
              {bar(r, "visits", i, "Mở link")}{bar(r, "downloads", i, "Bấm tải app")}{bar(r, "first_trips", i, "Đi chuyến đầu")}
              <span data-name="Một khách mới tốn">{Number(r.spend) ? (r.cost_per_customer ? vnd(r.cost_per_customer) : "Chưa có khách") : "Không tốn quảng cáo"}</span>
            </div>
          ))}
        </div>
      ) : data ? <Empty>Tháng này chưa có lượt mở link nào. Tạo link riêng cho từng tờ rơi, từng nhóm Facebook thì biết nơi nào ra khách.<Link className="btn" to="?tab=links">Tạo link</Link></Empty> : null}
    </Card>
  );
}
