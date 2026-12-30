import { useState, type CSSProperties } from "react";
import { Link } from "react-router-dom";
import { Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { toast } from "@/components/toast";
import { message, utc } from "@/lib";
import { day, daysLeft, today, useData } from "../company";

interface Lead { id: string; kind: string; name: string; contact: string | null; phone: string | null; address: string | null; stage: string; next_on: string | null; note: string | null; source: string; updated_at: string }
interface Place { name: string; trips: number; scans: number }
interface Voucher { code: string; title: string; is_active: boolean; approval_status: string; starts_at: string | null; ends_at: string | null; used: number }

const KIND: Record<string, string> = { restaurant: "Quán", garage: "Gara", hotel: "Khách sạn", company: "Công ty", other: "Khác" };
const plus = (n: number) => new Date(Date.parse(today()) + n * 86_400_000).toISOString().slice(0, 10);

export function SalesHome() {
  const ask = useAsk();
  const leads = useData<Lead[]>("/ops/company/leads");
  const [busy, setBusy] = useState("");
  const [failed, setFailed] = useState("");
  const period = today().slice(0, 7);
  const places = useData<Place[]>(`/ops/company/places?period=${period}`);
  const vouchers = useData<Voucher[]>("/ops/promotions");

  const open = (leads.data ?? []).filter((l) => l.stage !== "won" && l.stage !== "lost");
  const due = open
    .filter((l) => (l.next_on ? daysLeft(l.next_on) <= 0 : l.stage === "new"))
    .sort((a, b) => Number(b.source === "site" && !b.next_on) - Number(a.source === "site" && !a.next_on) || (a.next_on ?? "9").localeCompare(b.next_on ?? "9"));
  const next = open.map((l) => l.next_on).filter(Boolean).sort()[0];
  const top = Math.max(1, ...(places.data ?? []).map((p) => p.trips));
  const running = (vouchers.data ?? []).filter((v) => v.approval_status === "pending" || (v.approval_status === "approved" && v.is_active && (!v.ends_at || utc(v.ends_at) > new Date())));

  async function mark(l: Lead, stage: "meeting" | "contacted" | "lost") {
    let next_on: string | null = null;
    let note = l.note;
    if (stage === "lost") {
      const why = await ask({ title: `${l.name} từ chối?`, body: "Nơi này chuyển sang mục Từ chối, vẫn mở lại được.", confirm: "Ghi từ chối", field: { label: "Lý do, để lần sau biết", quick: ["Đã có bên khác", "Chưa cần", "Không gặp được chủ"] } });
      if (why === null) return;
      if (why) {
        const line = `Từ chối ngày ${day(today())}: ${why}`.slice(0, 1000);
        note = `${(l.note ?? "").slice(0, 999 - line.length)}\n${line}`.trim();
      }
    } else {
      next_on = await ask({ title: stage === "meeting" ? `Hẹn gặp ${l.name} ngày nào?` : `Gọi lại ${l.name} ngày nào?`, confirm: "Lưu", field: { label: "Ngày", type: "date", min: 10, from: today(), value: plus(stage === "meeting" ? 1 : 3) } });
      if (!next_on) return;
    }
    setBusy(l.id);
    setFailed("");
    try {
      await api.put(`/ops/company/leads/${l.id}`, { kind: l.kind, name: l.name, contact: l.contact, phone: l.phone, address: l.address, stage, next_on, note, seen: l.updated_at });
      toast(stage === "lost" ? "Đã ghi từ chối" : `Đã hẹn ngày ${day(next_on)}`);
      await leads.reload();
    } catch (e) {
      setFailed(message(e));
      void leads.reload();
    } finally {
      setBusy("");
    }
  }

  const month = Number(period.slice(5));
  const trips = (places.data ?? []).reduce((n, p) => n + p.trips, 0);
  return (
    <>
      <Head note={!leads.data ? (leads.error ? "Chưa tải được danh sách" : "Đang tải danh sách…") : due.length ? `Hôm nay gọi ${due.length} nơi, bắt đầu từ ${due[0]!.name}` : open.length ? `Hôm nay không có nơi nào tới hẹn${next ? `, gần nhất là ngày ${day(next)}` : ""}` : "Chưa theo nơi nào"}>
        <Link className="btn" to="/promotions?tao=1">Tạo voucher</Link>
        <Link className="btn btn-primary" to="/leads?them=1">Thêm nơi chào mời</Link>
      </Head>
      <ErrorText>{failed || leads.error || places.error || vouchers.error}</ErrorText>
      <div className="stat-row">
        <Link className="stat" to="/leads"><span className="stat-label">Cần gọi hôm nay</span><span className="stat-value">{leads.data ? due.length : "—"}</span></Link>
        <Link className="stat" to="/leads"><span className="stat-label">Đang theo</span><span className="stat-value">{leads.data ? open.length : "—"}</span></Link>
        <Link className="stat" to="/leads"><span className="stat-label">Đã đồng ý</span><span className="stat-value">{leads.data ? leads.data.filter((l) => l.stage === "won").length : "—"}</span></Link>
        <Link className="stat" to="/qr-points"><span className="stat-label">Chuyến từ quán tháng {month}</span><span className="stat-value">{places.data ? trips : "—"}</span></Link>
        <Link className="stat" to="/promotions"><span className="stat-label">Voucher đang chạy</span><span className="stat-value">{vouchers.data ? running.filter((v) => v.approval_status === "approved").length : "—"}</span></Link>
      </div>
      <div className="grid-2">
        <Card title="Cần gọi hôm nay" action={<Link to="/leads">Mở cả danh sách</Link>}>
          {due.length ? (
            <ul className="asks calls">
              {due.slice(0, 8).map((l) => (
                <li key={l.id}>
                  <div>
                    <b>{l.name}</b>
                    <p>{[KIND[l.kind], l.address, l.contact].filter(Boolean).join(", ")}</p>
                    {l.source === "site" || l.note ? <p className="muted">{l.source === "site" ? "Tự gửi phiếu từ website. " : ""}{l.note}</p> : null}
                  </div>
                  <span>{l.phone ? <a className="tel" href={`tel:${l.phone.replace(/[^\d+]/g, "")}`}>{l.phone}</a> : <span className="muted">Chưa có số</span>}{l.next_on && daysLeft(l.next_on) < 0 ? <small className="bad">Quá hẹn {-daysLeft(l.next_on)} ngày</small> : null}</span>
                  <span className="actions">
                    <Button disabled={!!busy} onClick={() => void mark(l, "lost")}>Từ chối</Button>
                    <Button disabled={!!busy} onClick={() => void mark(l, "contacted")}>Gọi lại sau</Button>
                    <Button kind="primary" disabled={!!busy} onClick={() => void mark(l, "meeting")}>Hẹn gặp</Button>
                  </span>
                </li>
              ))}
            </ul>
          ) : leads.data ? <Empty>{open.length ? `Đang theo ${open.length} nơi, ${next ? `nơi gần nhất tới hẹn ngày ${day(next)}` : "chưa nơi nào có ngày gọi lại"}.` : "Thêm 5 quán hoặc gara gần bạn để bắt đầu. Nơi nào tới ngày hẹn sẽ tự hiện ở đây kèm số điện thoại."}<Link className="btn" to="/leads">Mở danh sách chào mời</Link></Empty> : null}
          {due.length > 8 ? <Link className="more" to="/leads">Còn {due.length - 8} nơi nữa cần gọi</Link> : null}
        </Card>
        <div className="col">
          <Card title={`Nơi mang khách về, tháng ${month}`}>
            {places.data?.length ? (
              <ul className="ranks">
                {places.data.map((p, i) => <li key={`${p.name}${i}`} style={{ "--n": i } as CSSProperties}><span>{p.name}</span><i style={{ width: `${(p.trips / top) * 100}%` }} /><b>{p.trips} chuyến</b></li>)}
              </ul>
            ) : places.data ? <Empty>Tháng này chưa có chuyến nào từ mã QR của quán, gara.<Link className="btn" to="/qr-points">Xem các mã đang dùng</Link></Empty> : null}
          </Card>
          <Card title="Voucher" action={<Link to="/promotions">Quản lý</Link>}>
            {running.length ? (
              <ul className="rows">
                {running.slice(0, 6).map((v) => <li key={v.code}><Link to="/promotions"><span>{v.code}<small>{v.title}</small></span><b>{v.approval_status === "pending" ? "Chờ duyệt" : `${v.used.toLocaleString("vi-VN")} lượt`}</b></Link></li>)}
              </ul>
            ) : vouchers.data ? <Empty>Chưa có voucher nào đang chạy.</Empty> : null}
          </Card>
        </div>
      </div>
    </>
  );
}
