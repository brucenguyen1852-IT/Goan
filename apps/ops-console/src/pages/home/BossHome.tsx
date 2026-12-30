import { useEffect, useState, type CSSProperties } from "react";
import { Link } from "react-router-dom";
import { Button, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { useAsk } from "@/components/Ask";
import { toast } from "@/components/toast";
import { useCounts } from "@/counts";
import { ago, message, vnd } from "@/lib";
import { calm } from "@/live/gl";
import { roomsFor, type RoomId } from "@/rooms";
import { today, useData } from "../company";
import { PayBox } from "../money";
import { DecideBox } from "../RequestsPage";
import { approveCampaign, type Campaign } from "../marketing/CampaignsTab";

interface Night { day: string; trips: number; kept: string }
interface Item { kind: "payslip" | "campaign" | "voucher" | "payout" | "request"; id: string; title: string; detail: string; amount: string | null; at: string; seen: string | null; blocked: string | null }
interface Waiting { code: string; label: string; count: number; to: string }
interface Month { total_income: string; total_expense: string; profit: string }
interface Now { active_trips: number; drivers_online: number; drivers_on_trip: number }

const VOICE: Record<Item["kind"], { room: string; yes: string; done: string; no?: string }> = {
  payslip: { room: "Kế toán lập", yes: "Đã chuyển lương", done: "Đã ghi phiếu chi lương" },
  campaign: { room: "Marketing soạn", yes: "Duyệt gửi", done: "", no: "Trả lại" },
  voucher: { room: "Kinh doanh trình", yes: "Duyệt", done: "Đã duyệt voucher", no: "Trả lại" },
  payout: { room: "Hệ thống mở", yes: "Mở phiếu", done: "" },
  request: { room: "Đề xuất nội bộ", yes: "Xem và duyệt", done: "", no: "Không duyệt" },
};
const dm = (iso: string) => iso.split("-").reverse().slice(0, 2).join("/");
const weekday = (iso: string) => ["Chủ nhật", "Thứ hai", "Thứ ba", "Thứ tư", "Thứ năm", "Thứ sáu", "Thứ bảy"][new Date(iso).getUTCDay()]!;

function headline(nights: Night[]) {
  const now = nights[nights.length - 1];
  const before = nights[nights.length - 2];
  if (!now || !before) return "Chưa có số liệu chuyến.";
  const hour = Number(new Date().toLocaleTimeString("en-GB", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit" }));
  const n = hour >= 6 && hour < 18 ? before : now;
  const when = n === now ? "Hôm nay tới giờ" : "Hôm qua";
  if (n.trips && Number(n.kept) < 0) return `${when} ${n.trips} chuyến, GoAn phải bù thêm ${vnd(-Number(n.kept))} vì voucher nhiều hơn hoa hồng.`;
  return n.trips ? `${when} ${n.trips} chuyến, GoAn giữ lại ${vnd(n.kept)} sau khi trả tài xế và bù voucher.` : `${when} chưa có chuyến nào xong.`;
}

const thisMonth = () => today().slice(0, 7);

export function BossHome() {
  const month = useData<Month>(`/ops/company/report?period=${thisMonth()}`);
  const waiting = useData<Waiting[]>("/ops/company/today");
  const nights = useData<Night[]>("/ops/company/nights?days=14");
  const now = useData<Now>("/ops/overview");
  useEffect(() => {
    const t = setInterval(() => { void nights.reload(); void now.reload(); }, 60_000);
    return () => clearInterval(t);
  }, [nights.reload, now.reload]);
  const rows = nights.data ?? [];
  const top = Math.max(1, ...rows.map((n) => n.trips));
  const best = rows.reduce<Night | null>((a, n) => (n.trips > (a?.trips ?? 0) ? n : a), null);
  return (
    <div className="hm two">
      <section>
        <h1>{nights.data ? headline(rows) : nights.error ? "Chưa tải được số liệu chuyến." : "Đang tải số liệu…"}</h1>
        <ErrorText>{nights.error || now.error}</ErrorText>
        {now.data ? <p className="hm-now">Ngay lúc này {now.data.active_trips} chuyến đang chạy, {now.data.drivers_online + now.data.drivers_on_trip} tài xế mở app, {now.data.drivers_online} người đang rảnh.</p> : null}
        <div className="nights">
          {rows.map((n, i) => (
            <div key={n.day} tabIndex={0} className={i === rows.length - 1 ? "now" : ""} style={{ "--n": i } as CSSProperties} aria-label={`${weekday(n.day)} ${dm(n.day)}: ${n.trips} chuyến, GoAn giữ ${vnd(n.kept)}`} title={`${weekday(n.day)} ${dm(n.day)}: ${n.trips} chuyến, GoAn giữ ${vnd(n.kept)}`}>
              <b>{n.trips}</b><i style={{ height: `${(n.trips / top) * 72}%` }} /><span>{Number(n.day.slice(8))}</span>
            </div>
          ))}
        </div>
        <p className="hint">Số chuyến mỗi ngày, tính từ 6 giờ sáng tới 6 giờ sáng hôm sau, 14 ngày gần nhất.{best ? ` Cao nhất là ${weekday(best.day).toLowerCase()} ${dm(best.day)} với ${best.trips} chuyến.` : ""}</p>
        <Inbox onDone={() => { void month.reload(); void waiting.reload(); }} />
      </section>
      <aside><Blocked waiting={waiting.data ?? []} /><MonthSoFar data={month.data} error={month.error} /></aside>
    </div>
  );
}

function Inbox({ onDone }: { onDone: () => void }) {
  const ask = useAsk();
  const { data, error, reload } = useData<Item[]>("/ops/company/inbox");
  const [gone, setGone] = useState<string[]>([]);
  const [busy, setBusy] = useState("");
  const [failed, setFailed] = useState("");
  const [box, setBox] = useState<Item | null>(null);
  useEffect(() => {
    const t = setInterval(() => void reload(), 30_000);
    return () => clearInterval(t);
  }, [reload]);
  useEffect(() => setGone([]), [data]);
  const rows = data ?? [];
  const left = rows.filter((x) => !gone.includes(x.kind + x.id)).length;

  function leave(x: Item) {
    setBox(null);
    setGone((g) => [...g, x.kind + x.id]);
    onDone();
    setTimeout(() => void reload(), calm() ? 0 : 420);
  }

  async function decide(x: Item, yes: boolean) {
    if (yes && (x.kind === "payslip" || x.kind === "request")) return setBox(x);
    const url = x.kind === "campaign" ? `/ops/company/marketing/campaigns/${x.id}` : x.kind === "voucher" ? `/ops/promotions/${x.id}` : `/ops/company/requests/${x.id}`;
    let body: unknown;
    if (!yes) {
      const why = await ask({ title: `${VOICE[x.kind].no}: ${x.title}`, body: x.kind === "request" ? "Người đề xuất thấy lời nhắn này." : "Người soạn thấy lời nhắn này để sửa rồi trình lại.", confirm: VOICE[x.kind].no, field: { label: x.kind === "request" ? "Vì sao" : "Cần sửa gì", min: 5 } });
      if (!why) return;
      body = x.kind === "campaign" ? { reason: why } : { note: why };
    } else if (x.kind === "voucher") {
      if ((await ask({ title: `Cho chạy ${x.title}?`, body: <><p><b>{x.title}</b></p><p style={{ whiteSpace: "pre-line" }}>{x.detail}</p></>, confirm: VOICE[x.kind].yes })) === null) return;
      body = { note: null, seen: x.seen };
    }
    setBusy(x.kind + x.id);
    setFailed("");
    try {
      let done = yes ? VOICE[x.kind].done : x.kind === "request" ? "Đã báo không duyệt" : "Đã trả lại kèm lời nhắn";
      if (yes && x.kind === "campaign") {
        const c = (await api.get<Campaign[]>("/ops/company/marketing/campaigns")).find((one) => one.id === x.id);
        if (!c) throw new Error("Tin này không còn chờ duyệt");
        const sent = await approveCampaign(ask, c);
        if (!sent) return;
        done = sent;
      } else await api.post(`${url}/${yes ? "approve" : "reject"}`, body);
      toast(done);
      leave(x);
    } catch (e) {
      setFailed(message(e));
      void reload();
    } finally {
      setBusy("");
    }
  }

  return (
    <>
      <div className="hm-head"><h2>Chờ bạn quyết</h2><span className="hint">{!data ? "" : left ? `${left} việc` : "Xong hết rồi"}</span></div>
      <ErrorText>{failed || error}</ErrorText>
      {!data ? null : !rows.length ? <p className="card hm-none">Không có gì chờ bạn duyệt. Phiếu lương, đề xuất, tin gửi khách, voucher và lệnh rút tiền sẽ hiện ở đây.</p> : (
        <ul className="card asks">
          {rows.map((x) => (
            <li key={x.kind + x.id} className={gone.includes(x.kind + x.id) ? "leave" : ""}>
              <div>
                <b>{x.title}</b>
                <p>{x.detail}</p>
                <p className="hint">{VOICE[x.kind].room}, {ago(x.at)}{ago(x.at) === "vừa xong" ? "" : " trước"}{x.blocked ? `. ${x.blocked}` : ""}</p>
              </div>
              {x.amount ? <strong>{vnd(x.amount)}</strong> : null}
              <span className="actions">
                {x.kind === "payout" ? <Link className="btn btn-primary" to={`/support?phieu=${x.id}`}>Mở phiếu</Link> : <Button kind="primary" disabled={!!x.blocked || !!busy} onClick={() => void decide(x, true)}>{VOICE[x.kind].yes}</Button>}
                {VOICE[x.kind].no ? <Button disabled={!!x.blocked || !!busy} onClick={() => void decide(x, false)}>{VOICE[x.kind].no}</Button> : null}
              </span>
            </li>
          ))}
        </ul>
      )}
      {box?.kind === "request" ? <DecideBox id={box.id} onClose={() => setBox(null)} onDone={() => leave(box)} /> : null}
      {box?.kind === "payslip" ? (
        <PayBox title={`Đã chuyển ${vnd(box.amount)}?`} amount={box.amount ?? "0"} kinds={["bank", "cash"]} save="Đã chuyển" onClose={() => setBox(null)}
          onSend={async (p) => { await api.post(`/ops/company/payslips/${box.id}/pay`, { paid_on: p.paid_on, net: box.amount, fund_id: p.fund_id }); toast(VOICE.payslip.done); leave(box); }}>
          <p>{box.title}. GoAn không tự chuyển tiền, chỉ bấm khi tiền đã đi.</p>
        </PayBox>
      ) : null}
    </>
  );
}

const ROOM_OF: Record<string, RoomId> = { leads: "kinhdoanh", posts: "marketing", transfers: "ketoan", commissions: "ketoan", vouchers_missing: "ketoan", payslips_missing: "ketoan", documents: "ketoan", contracts: "nhansu", attendance: "nhansu", requests_to_pay: "ketoan", bills_overdue: "ketoan", month_open: "ketoan" };
const LIVE: { path: string; room: RoomId; label: string; hot?: boolean }[] = [
  { path: "/safety", room: "tongdai", label: "SOS chưa ai nhận", hot: true },
  { path: "/support", room: "tongdai", label: "phiếu hỗ trợ chờ trả lời" },
  { path: "/registrations", room: "nhansu", label: "hồ sơ tài xế chờ xem" },
];

function Blocked({ waiting }: { waiting: Waiting[] }) {
  const { can } = useAuth();
  const counts = useCounts();
  const lines = [
    ...LIVE.map((x) => ({ ...x, count: counts[x.path] ?? 0, to: x.path })),
    ...waiting.flatMap((x) => (ROOM_OF[x.code] ? [{ room: ROOM_OF[x.code]!, label: x.label.toLowerCase(), count: x.count, to: x.to, hot: false }] : [])),
  ].filter((x) => x.count);
  return (
    <>
      <h2>Các phòng đang vướng gì</h2>
      {roomsFor(can, false).filter((r) => r.id !== "dieuhanh").map((r) => {
        const mine = lines.filter((x) => x.room === r.id);
        return (
          <Link key={r.id} className="dept" to={mine[0]?.to ?? r.tabs[0]!.to}>
            <img src={`/rooms/${r.id}.webp`} alt="" />
            <span><b>{r.name}</b><span className={mine.some((x) => x.hot) ? "hot" : ""}>{mine.length ? mine.slice(0, 2).map((x) => `${x.count} ${x.label}`).join(", ") + (mine.length > 2 ? `, và ${mine.length - 2} loại việc khác` : "") : "Không vướng gì"}</span></span>
          </Link>
        );
      })}
    </>
  );
}

function MonthSoFar({ data: m, error }: { data: Month | null; error: string }) {
  if (!m) return <ErrorText>{error}</ErrorText>;
  const loss = Number(m.profit) < 0;
  return (
    <div className="card hm-box">
      <h2>Tháng {Number(thisMonth().slice(5))} tới hôm nay</h2>
      <div className="fund"><span>Thu</span><b>{vnd(m.total_income)}</b></div>
      <div className="fund"><span>Chi</span><b>{vnd(m.total_expense)}</b></div>
      <div className="fund"><span>{loss ? "Lỗ" : "Lãi"} trước thuế</span><b className={loss ? "bad" : "good"}>{vnd(Math.abs(Number(m.profit)))}</b></div>
      <Link to="/ledger">Xem từng khoản</Link>
    </div>
  );
}
