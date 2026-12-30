import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { toast } from "@/components/toast";
import { useCounts } from "@/counts";
import { ago, message, vnd } from "@/lib";
import { calm } from "@/live/gl";
import { roomsFor, type RoomId } from "@/rooms";
import { day, today, useData } from "../company";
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
  const tonight = rows[rows.length - 1];
  const before = rows[rows.length - 2];
  const m = month.data;
  const loss = Number(m?.profit) < 0;
  const at = Number(thisMonth().slice(5));
  return (
    <>
      <Head note={`${weekday(today())}, ngày ${day(today())}`} />
      <ErrorText>{nights.error || now.error || month.error || waiting.error}</ErrorText>
      <div className="stat-row">
        <div className="stat"><span className="stat-label">Chuyến hôm nay</span><span className="stat-value">{tonight?.trips ?? "—"}</span><span className="stat-sub">{before ? `Hôm qua ${before.trips}` : ""}</span></div>
        <div className="stat"><span className="stat-label">GoAn giữ lại hôm nay</span><span className={Number(tonight?.kept) < 0 ? "stat-value bad" : "stat-value"}>{vnd(tonight?.kept)}</span><span className="stat-sub">{before ? `Hôm qua ${vnd(before.kept)}` : ""}</span></div>
        <div className="stat"><span className="stat-label">Đang chạy lúc này</span><span className="stat-value">{now.data?.active_trips ?? "—"}</span><span className="stat-sub">{now.data ? `${now.data.drivers_online} tài xế rảnh, ${now.data.drivers_on_trip} đang chở` : ""}</span></div>
        <Link className="stat" to="/ledger"><span className="stat-label">Thu tháng {at}</span><span className="stat-value">{vnd(m?.total_income)}</span><span className="stat-sub">{m ? `Chi ${vnd(m.total_expense)}` : ""}</span></Link>
        <Link className="stat" to="/ledger"><span className="stat-label">{loss ? "Lỗ" : "Lãi"} trước thuế tháng {at}</span><span className={loss ? "stat-value bad" : "stat-value"}>{m ? vnd(Math.abs(Number(m.profit))) : "—"}</span><span className="stat-sub">Tính tới hôm nay</span></Link>
      </div>
      <div className="grid-2">
        <Inbox onDone={() => { void month.reload(); void waiting.reload(); }} />
        <div className="col">
          <Card title="Chuyến 14 ngày gần nhất" action={<span className="muted">{rows.reduce((n, x) => n + x.trips, 0)} chuyến</span>}><Nights rows={rows} /></Card>
          {waiting.data ? <Blocked waiting={waiting.data} /> : null}
        </div>
      </div>
    </>
  );
}

function Nights({ rows }: { rows: Night[] }) {
  const top = Math.max(1, ...rows.map((n) => n.trips));
  return (
    <>
      <div className="nights">
        {rows.map((n, i) => (
          <div key={n.day} tabIndex={0} className={i === rows.length - 1 ? "now" : ""} aria-label={`${weekday(n.day)} ${dm(n.day)}: ${n.trips} chuyến, GoAn giữ ${vnd(n.kept)}`} title={`${weekday(n.day)} ${dm(n.day)}: ${n.trips} chuyến, GoAn giữ ${vnd(n.kept)}`}>
            <b>{n.trips}</b><i style={{ height: `${(n.trips / top) * 72}%` }} /><span>{Number(n.day.slice(8))}</span>
          </div>
        ))}
      </div>
      <p className="hint">Một ngày tính từ 6 giờ sáng tới 6 giờ sáng hôm sau.</p>
    </>
  );
}

function Inbox({ onDone }: { onDone: () => void }) {
  const ask = useAsk();
  const { data, error, reload } = useData<Item[]>("/ops/company/inbox");
  const [gone, setGone] = useState<string[]>([]);
  const [busy, setBusy] = useState("");
  const [failed, setFailed] = useState("");
  const [box, setBox] = useState<Item | null>(null);
  const [all, setAll] = useState(false);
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
    <Card title="Chờ bạn duyệt" action={<span className="muted">{!data ? "" : left ? `${left} việc` : "Xong hết rồi"}</span>}>
      <ErrorText>{failed || error}</ErrorText>
      {!data ? null : !rows.length ? <Empty>Không có gì chờ bạn duyệt. Phiếu lương, đề xuất chi, tin gửi khách, voucher và lệnh rút tiền của tài xế sẽ hiện ở đây.</Empty> : (
        <ul className="asks">
          {rows.slice(0, all ? undefined : 6).map((x) => (
            <li key={x.kind + x.id} className={gone.includes(x.kind + x.id) ? "leave" : ""}>
              <div><b>{x.title}</b><p>{x.detail}</p>{x.blocked ? <span className="small bad">{x.blocked}</span> : null}</div>
              <small>{VOICE[x.kind].room}<br />{ago(x.at)}{ago(x.at) === "vừa xong" ? "" : " trước"}</small>
              <strong>{x.amount ? vnd(x.amount) : ""}</strong>
              <span className="actions">
                {VOICE[x.kind].no ? <Button disabled={!!x.blocked || !!busy} onClick={() => void decide(x, false)}>{VOICE[x.kind].no}</Button> : null}
                {x.kind === "payout" ? <Link className="btn btn-primary" to={`/support?phieu=${x.id}`}>Mở phiếu</Link> : <Button kind="primary" disabled={!!x.blocked || !!busy} onClick={() => void decide(x, true)}>{VOICE[x.kind].yes}</Button>}
              </span>
            </li>
          ))}
        </ul>
      )}
      {!all && rows.length > 6 ? <button type="button" className="more" onClick={() => setAll(true)}>Xem cả {rows.length} việc</button> : null}
      {box?.kind === "request" ? <DecideBox id={box.id} onClose={() => setBox(null)} onDone={() => leave(box)} /> : null}
      {box?.kind === "payslip" ? (
        <PayBox title={`Đã chuyển ${vnd(box.amount)}?`} amount={box.amount ?? "0"} kinds={["bank", "cash"]} save="Đã chuyển" onClose={() => setBox(null)}
          onSend={async (p) => { await api.post(`/ops/company/payslips/${box.id}/pay`, { paid_on: p.paid_on, net: box.amount, fund_id: p.fund_id }); toast(VOICE.payslip.done); leave(box); }}>
          <p>{box.title}. GoAn không tự chuyển tiền, chỉ bấm khi tiền đã đi.</p>
        </PayBox>
      ) : null}
    </Card>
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
    <Card title="Các phòng đang vướng gì">
      <ul className="rows">
        {roomsFor(can, false).filter((r) => r.id !== "dieuhanh").map((r) => {
          const mine = lines.filter((x) => x.room === r.id);
          const n = mine.reduce((sum, x) => sum + x.count, 0);
          return (
            <li key={r.id}>
              <Link to={mine[0]?.to ?? r.tabs[0]!.to}>
                <span>{r.name}<small className={mine.some((x) => x.hot) ? "bad" : ""}>{mine.length ? mine.slice(0, 2).map((x) => `${x.count} ${x.label}`).join(", ") + (mine.length > 2 ? `, và ${mine.length - 2} loại việc khác` : "") : "Không vướng gì"}</small></span>
                <b className={n ? "" : "ok"}>{n || "Ổn"}</b>
              </Link>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
