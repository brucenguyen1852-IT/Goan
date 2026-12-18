/**
 * Tổng quan: trả lời trong 5 giây "hôm nay chạy thế nào, có gì cần tôi xử lý ngay không".
 * Số liệu lấy từ /ops/overview, tự làm mới mỗi 30 giây.
 */
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Card, ErrorText } from "@goan/ui";

interface Overview {
  generated_at: string;
  trips_today: number;
  completed_today: number;
  cancelled_today: number;
  active_trips: number;
  gmv_today: string;
  discount_today: string;
  drivers_online: number;
  drivers_on_trip: number;
  drivers_pending_approval: number;
  risk_pending: number;
  risk_payout_holds: number;
  tickets_open: number;
  last_7_days: { day: string; trips: number; gmv: string }[];
  hourly_today: number[];
}

const vnd = (v: string | number) => `${Math.round(Number(v)).toLocaleString("vi-VN")}đ`;
const pct = (a: number, b: number) => (b ? `${Math.round((a / b) * 100)}%` : "—");
const weekday = (iso: string) => ["CN", "T2", "T3", "T4", "T5", "T6", "T7"][new Date(`${iso}T12:00:00+07:00`).getDay()];

export function OverviewPage() {
  const { can } = useAuth();
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const d = await api.get<Overview>("/ops/overview");
      if (!Array.isArray(d?.last_7_days)) throw new Error("Máy chủ chưa có số liệu tổng quan");
      setData(d);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  useEffect(() => {
    void load();
    const t = setInterval(load, 30_000);
    return () => clearInterval(t);
  }, [load]);

  if (!data) return error ? <ErrorText>{error}</ErrorText> : <div className="loading">Đang tải số liệu…</div>;

  const maxDay = Math.max(1, ...data.last_7_days.map((d) => d.trips));
  const maxHour = Math.max(1, ...data.hourly_today);
  const nowHour = Number(new Date().toLocaleString("en-US", { hour: "numeric", hour12: false, timeZone: "Asia/Ho_Chi_Minh" })) % 24;
  const todo = [
    { n: data.risk_pending, t: "Tín hiệu gian lận chờ xem", sub: data.risk_payout_holds ? `${data.risk_payout_holds} tài xế đang bị giữ tiền rút` : null, to: "/risk", perm: "risk:queue:read" },
    { n: data.drivers_pending_approval, t: "Hồ sơ tài xế chờ duyệt", sub: null, to: "/drivers", perm: "driver:profile:read" },
    { n: data.tickets_open, t: "Phiếu hỗ trợ chưa đóng", sub: null, to: "/triage", perm: "support:ticket:write" },
  ].filter((x) => can(x.perm));

  return (
    <>
      <ErrorText>{error}</ErrorText>
      <section className="hero">
        <div className="hero-main">
          <div>
            <div className="label">Doanh thu chuyến hôm nay</div>
            <div className="value">{vnd(data.gmv_today)}</div>
          </div>
          <div className="foot">
            <span><b>{data.completed_today}</b> chuyến xong</span>
            <span>Khuyến mãi <b>{vnd(data.discount_today)}</b></span>
          </div>
        </div>
        <div className="stat-row">
          <div className="stat">
            <span className="stat-value">{data.active_trips}</span>
            <span className="stat-label">Chuyến đang diễn ra</span>
            <span className="stat-sub">{data.trips_today} chuyến được đặt từ 0 giờ</span>
          </div>
          <div className="stat">
            <span className="stat-value">{data.drivers_online + data.drivers_on_trip}</span>
            <span className="stat-label">Tài xế đang mở app</span>
            <span className="stat-sub">{data.drivers_on_trip} đang chở khách, {data.drivers_online} đang rảnh</span>
          </div>
          <div className="stat">
            <span className="stat-value">{pct(data.completed_today, data.trips_today)}</span>
            <span className="stat-label">Tỉ lệ hoàn thành</span>
            <span className="stat-sub">{data.cancelled_today} chuyến bị huỷ hôm nay</span>
          </div>
          <div className={`stat${data.risk_pending ? " alert" : ""}`}>
            <span className="stat-value">{data.risk_pending}</span>
            <span className="stat-label">Nghi gian lận</span>
            <span className="stat-sub">{data.risk_pending ? "Cần người xem bằng chứng" : "Không có gì bất thường"}</span>
          </div>
        </div>
      </section>

      <div className="grid-2">
        <Card title="Chuyến hoàn thành 7 ngày">
          <div className="bars" role="img" aria-label="Số chuyến hoàn thành mỗi ngày trong 7 ngày">
            {data.last_7_days.map((d, i) => (
              <div key={d.day} className={`bar${i === data.last_7_days.length - 1 ? " today" : ""}`} title={`${d.day}: ${d.trips} chuyến, ${vnd(d.gmv)}`}>
                <b>{d.trips}</b>
                <i style={{ height: `${(d.trips / maxDay) * 100}%` }} />
                <span>{i === data.last_7_days.length - 1 ? "Hôm nay" : weekday(d.day)}</span>
              </div>
            ))}
          </div>
        </Card>
        <Card title="Việc cần xử lý">
          {todo.length ? (
            <ul className="todo">
              {todo.map((x) => (
                <li key={x.to}>
                  <span className={`n${x.n ? " hot" : ""}`}>{x.n}</span>
                  <span className="t">
                    {x.t}
                    {x.sub ? <div className="small muted">{x.sub}</div> : null}
                  </span>
                  <Link to={x.to}>Mở</Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Vai trò của bạn không có hàng chờ nào.</p>
          )}
        </Card>
      </div>

      <Card title="Lượt đặt chuyến theo giờ, hôm nay">
        <div className="spark" role="img" aria-label="Số chuyến được đặt theo từng giờ hôm nay">
          {data.hourly_today.map((n, h) => (
            <i key={h} className={h === nowHour ? "now" : ""} style={{ height: `${(n / maxHour) * 100}%` }} title={`${h} giờ: ${n} chuyến`} />
          ))}
        </div>
        <div className="spark-axis"><span>0 giờ</span><span>6</span><span>12</span><span>18</span><span>23 giờ</span></div>
      </Card>
      <p className="small muted">Cập nhật lúc {new Date(data.generated_at).toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })}, tự làm mới mỗi 30 giây.</p>
    </>
  );
}
