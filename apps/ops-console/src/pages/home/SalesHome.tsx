import { useState, type CSSProperties } from "react";
import { Link } from "react-router-dom";
import { Button, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAsk } from "@/components/Ask";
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
  const title = !leads.data ? (leads.error ? "Chưa tải được danh sách." : "Đang tải danh sách…") : due.length ? `Hôm nay gọi ${due.length} nơi, bắt đầu từ ${due[0]!.name}.` : open.length ? "Hôm nay không có nơi nào tới hẹn gọi." : "Chưa có nơi nào đang theo.";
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

  return (
    <div className="hm">
      <h1>{title}</h1>
      <ErrorText>{failed || leads.error}</ErrorText>
      {due.length ? (
        <div className="calls">
          {due.slice(0, 6).map((l) => (
            <article key={l.id} className="card call">
              <h2>{l.name}</h2>
              <p className="hint">{[KIND[l.kind], l.address].filter(Boolean).join(", ")}</p>
              {l.phone ? <a className="tel" href={`tel:${l.phone.replace(/[^\d+]/g, "")}`}>{l.phone}</a> : <p className="tel none">Chưa có số</p>}
              <p>{l.contact ? `${l.contact}. ` : ""}{l.source === "site" ? "Tự gửi phiếu từ website. " : ""}{l.note}</p>
              {l.next_on && daysLeft(l.next_on) < 0 ? <p className="late">Quá hẹn {-daysLeft(l.next_on)} ngày</p> : null}
              <div className="actions">
                <Button kind="primary" disabled={!!busy} onClick={() => void mark(l, "meeting")}>Hẹn gặp</Button>
                <Button disabled={!!busy} onClick={() => void mark(l, "contacted")}>Gọi lại sau</Button>
                <Button disabled={!!busy} onClick={() => void mark(l, "lost")}>Từ chối</Button>
              </div>
            </article>
          ))}
        </div>
      ) : leads.data ? <p className="card hm-none">{open.length ? `Đang theo ${open.length} nơi, ${next ? `nơi gần nhất tới hẹn ngày ${day(next)}` : "chưa nơi nào có ngày gọi lại"}.` : "Thêm 5 gara gần bạn để bắt đầu."} <Link to="/leads">Mở danh sách đang chào mời</Link></p> : null}
      {due.length > 6 ? <Link className="hm-more" to="/leads">Còn {due.length - 6} nơi nữa trong danh sách</Link> : null}
      <div className="two">
        <section>
          <h2>Nơi nào mang khách về, tháng {Number(period.slice(5))}</h2>
          <ErrorText>{places.error}</ErrorText>
          {places.data?.length ? (
            <ul className="ranks">
              {places.data.map((p, i) => <li key={`${p.name}${i}`} style={{ "--n": i } as CSSProperties}><span>{p.name}</span><i style={{ width: `${(p.trips / top) * 100}%` }} /><b>{p.trips} chuyến</b></li>)}
            </ul>
          ) : places.data ? <p className="hint">Tháng này chưa có chuyến nào từ mã QR của quán, gara. <Link to="/qr-points">Xem các mã đang dùng</Link></p> : null}
        </section>
        <aside className="card hm-box">
          <h2>Voucher đang chạy</h2>
          <ErrorText>{vouchers.error}</ErrorText>
          {running.slice(0, 6).map((v) => (
            <Link key={v.code} className="fund" to="/promotions"><span>{v.code}<small>{v.title}</small></span><b>{v.approval_status === "pending" ? "Chờ duyệt" : `${v.used.toLocaleString("vi-VN")} lượt`}</b></Link>
          ))}
          {vouchers.data && !running.length ? <p className="hint">Chưa có voucher nào. <Link to="/promotions">Tạo voucher</Link></p> : null}
        </aside>
      </div>
    </div>
  );
}
