import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { FilesBox, FilesButton } from "@/components/Files";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { toast } from "@/components/toast";
import { ago, message, vnd } from "@/lib";
import { FormEnd, Money, Pick, day, orNull, today, useData, useOnceKey, useSend } from "./company";
import { COST } from "./ledger";
import { EntryForm } from "./LedgerPage";
import { FundPick, PayBox, usable, useFunds } from "./money";

type Kind = "expense" | "purchase" | "advance" | "leave";
type State = "pending" | "to_pay" | "paid" | "advanced" | "settled" | "approved" | "rejected" | "cancelled" | "expired";
export interface Request {
  id: string;
  kind: Kind;
  state: State;
  mine: boolean;
  requested_by_name: string;
  reason: string;
  amount: string | null;
  payee: string | null;
  label: string | null;
  needed_on: string | null;
  from_on: string | null;
  to_on: string | null;
  days: string | null;
  leave_kind: string | null;
  decided_by_name: string | null;
  decided_at: string | null;
  decision_note: string | null;
  created_at: string;
  files: number;
  advanced: string;
  spent: string;
  returned: string;
  left: string;
}

const KIND: Record<Kind, string> = { expense: "Xin chi", purchase: "Mua sắm", advance: "Tạm ứng", leave: "Nghỉ phép" };
const LEAVE: Record<string, string> = { paid: "Nghỉ phép có lương", unpaid: "Nghỉ không lương", sick: "Nghỉ ốm" };
const STATE: Record<State, [string, "ok" | "warn" | "bad" | "muted"]> = {
  pending: ["Chờ duyệt", "warn"],
  to_pay: ["Đã duyệt, chờ chi tiền", "warn"],
  paid: ["Đã chi", "ok"],
  advanced: ["Đang giữ tiền tạm ứng", "warn"],
  settled: ["Đã quyết toán", "ok"],
  approved: ["Đã duyệt", "ok"],
  rejected: ["Không duyệt", "bad"],
  cancelled: ["Đã rút lại", "muted"],
  expired: ["Quá hạn duyệt", "muted"],
};
const OPEN: State[] = ["pending", "to_pay", "advanced"];
const span = (r: Request) => (r.from_on === r.to_on ? `ngày ${day(r.from_on)}` : `từ ${day(r.from_on)} tới ${day(r.to_on)}`);
const what = (r: Request) => (r.kind === "leave" ? `${LEAVE[r.leave_kind ?? ""] ?? "Nghỉ"}, ${Number(r.days).toLocaleString("vi-VN")} ngày, ${span(r)}` : `${r.label ? `${r.label}. ` : ""}${r.kind === "advance" ? "Người cầm tiền là" : "Trả cho"} ${r.payee}${r.needed_on ? `, cần trước ${day(r.needed_on)}` : ""}`);

export function RequestsPage() {
  return <Requests />;
}

export function Requests({ mine = false }: { mine?: boolean }) {
  const { can } = useAuth();
  const ask = useAsk();
  const { data, error, setError, reload } = useData<Request[]>(`/ops/company/requests${mine ? "?mine=true" : ""}`);
  const funds = useFunds(!mine && can("company:ledger:write"));
  const [all, setAll] = useState(false);
  const [box, setBox] = useState<{ way: "new" | "decide" | "pay" | "spend" | "back" | "files"; r?: Request } | null>(null);
  const [busy, setBusy] = useState(false);
  const decide = !mine && can("company:request:approve");
  const pays = !mine && can("company:ledger:write");
  const pot = funds.data?.find((f) => f.kind === "advance");
  const rows = (data ?? []).filter((r) => all || OPEN.includes(r.state));
  const open = (data ?? []).filter((r) => OPEN.includes(r.state)).length;
  const create = <Button kind="primary" onClick={() => setBox({ way: "new" })}><Icon name="plus" />Tạo đề xuất</Button>;
  const close = () => { setBox(null); void reload(); void funds.reload(); };

  async function drop(r: Request, no: boolean) {
    const note = await ask(no
      ? { title: `Không duyệt đề xuất của ${r.requested_by_name}?`, body: "Người đề xuất thấy lời nhắn này.", confirm: "Không duyệt", danger: true, field: { label: "Vì sao", min: 5 } }
      : { title: "Rút lại đề xuất này?", body: r.reason, confirm: "Rút lại", danger: true });
    if (note === null) return;
    setBusy(true);
    try {
      await api.post(`/ops/company/requests/${r.id}/${no ? "reject" : "cancel"}`, no ? { note } : {});
      await reload();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {mine ? null : <Head note="Xin chi, mua sắm, tạm ứng, nghỉ phép">{create}</Head>}
      <ErrorText>{error || funds.error}</ErrorText>
      <Card title={mine ? "Đề xuất của tôi" : undefined} action={mine ? create : undefined}>
        <div className="tools">
          <div className="segmented" role="group" aria-label="Lọc đề xuất">
            <button type="button" aria-pressed={!all} onClick={() => setAll(false)}>Đang mở{open ? ` ${open}` : ""}</button>
            <button type="button" aria-pressed={all} onClick={() => setAll(true)}>Tất cả</button>
          </div>
        </div>
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !rows.length ? (
          <Empty>{all ? "Chưa có đề xuất nào." : "Không có đề xuất nào đang mở."} Cần chi, mua, tạm ứng hay nghỉ phép thì tạo đề xuất, sếp duyệt xong kế toán mới chi.</Empty>
        ) : (
        <ul className="asks calls">
          {rows.map((r) => (
            <li key={r.id}>
              <div>
                <b>{KIND[r.kind]}{mine ? "" : ` của ${r.requested_by_name}`}</b> <Badge kind={STATE[r.state][1]}>{STATE[r.state][0]}</Badge>
                <p title={r.reason}>{r.reason}</p>
                <p className="hint">{what(r)}. Gửi {ago(r.created_at)}{ago(r.created_at) === "vừa xong" ? "" : " trước"}.</p>
                {Number(r.advanced) ? <p className="hint">Đã đưa {vnd(r.advanced)}, có chứng từ {vnd(r.spent)}, trả lại {vnd(r.returned)}, còn {vnd(r.left)} phải quyết toán.</p> : null}
                {r.state === "pending" && r.mine && decide ? <p className="hint">Bạn không tự duyệt đề xuất của mình được. Chờ Boss khác, hoặc rút lại rồi ghi thẳng ở Thu chi.</p> : null}
                {r.decision_note ? <p className="hint">{r.decided_by_name}: {r.decision_note}</p> : null}
              </div>
              <strong>{r.amount ? vnd(r.amount) : ""}</strong>
              <span className="actions">
                {r.state === "pending" && r.mine ? <Button disabled={busy} onClick={() => void drop(r, false)}>Rút lại</Button> : null}
                {r.state === "pending" && decide && !r.mine ? <><Button kind="primary" disabled={busy} onClick={() => setBox({ way: "decide", r })}>Duyệt</Button><Button disabled={busy} onClick={() => void drop(r, true)}>Không duyệt</Button></> : null}
                {r.state === "to_pay" && pays ? <Button kind="primary" onClick={() => setBox({ way: "pay", r })}>Chi tiền</Button> : null}
                {r.state === "advanced" && pays && pot ? <><Button kind="primary" onClick={() => setBox({ way: "spend", r })}>Ghi khoản đã chi</Button><Button onClick={() => setBox({ way: "back", r })}>Nhận tiền thừa</Button></> : null}
                {r.files || (r.mine && r.state === "pending") ? <FilesButton count={r.files} onClick={() => setBox({ way: "files", r })} /> : null}
              </span>
            </li>
          ))}
        </ul>
        )}
      </Card>
      {box?.way === "new" ? <RequestForm onClose={() => setBox(null)} onDone={(r) => { setBox({ way: "files", r }); void reload(); }} /> : null}
      {box?.way === "decide" && box.r ? <DecideBox id={box.r.id} onClose={() => setBox(null)} onDone={close} /> : null}
      {box?.way === "pay" && box.r ? (
        <PayBox title={box.r.kind === "advance" ? `Đưa ${vnd(box.r.amount)} tạm ứng` : `Chi ${vnd(box.r.amount)}`} amount={box.r.amount ?? "0"} kinds={["cash", "bank"]} save="Đã chi" onClose={() => setBox(null)}
          onSend={async (p) => { await api.post(`/ops/company/requests/${box.r!.id}/pay`, { fund_id: p.fund_id, paid_on: p.paid_on }); toast("Đã ghi phiếu chi"); close(); }}>
          <p>{box.r.reason}</p>
          <p className="muted">{box.r.kind === "advance" ? `Tiền chuyển sang quỹ Tiền tạm ứng, đứng tên ${box.r.payee}, tới khi có đủ chứng từ hoặc trả lại.` : what(box.r)}</p>
        </PayBox>
      ) : null}
      {box?.way === "spend" && box.r && pot ? <EntryForm way="out" advance={{ request: box.r.id, fund: pot, payee: box.r.payee, left: box.r.left }} onClose={() => setBox(null)} onDone={(e) => { toast(`Đã ghi phiếu ${e.voucher_no}`); close(); }} /> : null}
      {box?.way === "back" && box.r && pot ? (
        <PayBox title={`${box.r.payee} trả lại tiền thừa`} amount={box.r.left} edit kinds={["cash", "bank"]} into fundLabel="Vào quỹ" save="Đã nhận" onClose={() => setBox(null)}
          onSend={async (p, key) => { await api.post("/ops/company/transfers", { from_fund_id: pot.id, to_fund_id: p.fund_id, amount: p.amount, occurred_on: p.paid_on, request_id: box.r!.id }, key); toast("Đã ghi nhận tiền thừa"); close(); }} />
      ) : null}
      {box?.way === "files" && box.r ? <FilesBox kind="request" id={box.r.id} title={`Tệp kèm đề xuất ${KIND[box.r.kind].toLowerCase()}`} write={box.r.mine && box.r.state === "pending"} hint={box.r.mine && box.r.state === "pending" ? "Đề xuất đã gửi. Kèm báo giá, hoá đơn hay giấy khám bệnh thì sếp duyệt nhanh hơn, không có thì bấm Xong." : undefined} onClose={close} /> : null}
    </>
  );
}

export function DecideBox({ id, onClose, onDone }: { id: string; onClose: () => void; onDone: () => void }) {
  const { data: r, error: failed } = useData<Request>(`/ops/company/requests/${id}`);
  const { data, error: noFunds } = useFunds();
  const funds = usable(data, ["cash", "bank"]);
  const [f, setF] = useState({ note: "", now: false, fund_id: "", paid_on: today() });
  const [files, setFiles] = useState(false);
  const { busy, error, send } = useSend(() => undefined);
  const money = r?.kind !== "leave";
  const fund_id = f.fund_id || funds[0]?.id || "";
  const save = async () => {
    await api.post(`/ops/company/requests/${id}/approve`, { note: orNull(f.note), ...(money && f.now ? { fund_id, paid_on: f.paid_on } : {}) });
    toast(money ? (f.now ? "Đã duyệt và ghi phiếu chi" : "Đã duyệt, chờ kế toán chi") : "Đã duyệt đơn nghỉ");
    onDone();
  };
  return (
    <Modal title={r ? `${KIND[r.kind]} của ${r.requested_by_name}` : "Đang tải…"} onClose={onClose}>
      {!r ? <ErrorText>{failed}</ErrorText> : (
        <form onSubmit={(e) => { e.preventDefault(); void send(save); }}>
          <div className="modal-body">
            {r.amount ? <p className="big-sum">{vnd(r.amount)}</p> : null}
            <p style={{ whiteSpace: "pre-line" }}>{r.reason}</p>
            <p className="muted">{what(r)}</p>
            {r.files ? <p><FilesButton count={r.files} onClick={() => setFiles(true)} /></p> : <p className="hint">Người đề xuất chưa kèm tệp nào.</p>}
          </div>
          {money ? (
            <fieldset className="choice">
              <legend>Tiền</legend>
              <label><input type="radio" name="now" checked={!f.now} onChange={() => setF({ ...f, now: false })} /><span>Để kế toán chi<small>Đề xuất chuyển sang mục chờ chi tiền</small></span></label>
              <label><input type="radio" name="now" checked={f.now} onChange={() => setF({ ...f, now: true })} /><span>Tôi đã chi luôn<small>Ghi phiếu chi ngay khi duyệt</small></span></label>
            </fieldset>
          ) : null}
          {money && f.now ? (
            <div className="form-2">
              <FundPick label="Chi từ quỹ" funds={funds} value={fund_id} onChange={(v) => setF({ ...f, fund_id: v })} />
              <label>Ngày chi<input type="date" required max={today()} value={f.paid_on} onChange={(e) => setF({ ...f, paid_on: e.target.value })} /></label>
            </div>
          ) : null}
          <label>Lời nhắn, không bắt buộc<input maxLength={1000} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
          <FormEnd busy={busy || (money && f.now && !fund_id)} error={error || noFunds} onClose={onClose} save="Duyệt" />
        </form>
      )}
      {files && r ? <FilesBox kind="request" id={r.id} title="Tệp kèm đề xuất" onClose={() => setFiles(false)} /> : null}
    </Modal>
  );
}

function RequestForm({ onClose, onDone }: { onClose: () => void; onDone: (r: Request) => void }) {
  const { me } = useAuth();
  const [f, setF] = useState({ kind: "expense" as Kind, reason: "", amount: "", payee: "", category: "office", needed_on: "", from_on: today(), to_on: today(), days: "", leave_kind: "paid" });
  const leave = f.kind === "leave";
  const whole = Math.max(1, Math.round((Date.parse(f.to_on) - Date.parse(f.from_on)) / 86_400_000) + 1) || 1;
  const most = Math.max(1, Array.from({ length: Math.min(whole, 366) }, (_, n) => new Date(Date.parse(f.from_on) + n * 86_400_000).getUTCDay()).filter(Boolean).length);
  const body = leave
    ? { kind: f.kind, reason: f.reason, from_on: f.from_on, to_on: f.to_on, days: f.days || String(most), leave_kind: f.leave_kind }
    : { kind: f.kind, reason: f.reason, amount: f.amount, payee: f.payee || (f.kind === "advance" ? me?.full_name : ""), needed_on: orNull(f.needed_on), ...(f.kind === "advance" ? {} : { category: f.category }) };
  const key = useOnceKey(body);
  const { busy, error, send } = useSend(() => undefined);
  return (
    <Modal title="Tạo đề xuất" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(async () => onDone(await api.post<Request>("/ops/company/requests", body, key))); }}>
        <div className="segmented" role="group" aria-label="Loại đề xuất">
          {(Object.keys(KIND) as Kind[]).map((k) => <button key={k} type="button" aria-pressed={f.kind === k} onClick={() => setF({ ...f, kind: k })}>{KIND[k]}</button>)}
        </div>
        {leave ? (
          <div className="form-2">
            <label>Nghỉ từ ngày<input type="date" required value={f.from_on} onChange={(e) => setF({ ...f, from_on: e.target.value, to_on: e.target.value > f.to_on ? e.target.value : f.to_on, days: "" })} /></label>
            <label>Tới hết ngày<input type="date" required min={f.from_on} value={f.to_on} onChange={(e) => setF({ ...f, to_on: e.target.value, days: "" })} /></label>
            <label>Số ngày nghỉ<input type="number" required min={0.5} max={whole} step={0.5} value={f.days || most} onChange={(e) => setF({ ...f, days: e.target.value })} /><span className="hint">Không đếm chủ nhật.</span></label>
            <Pick label="Loại nghỉ" value={f.leave_kind} options={LEAVE} onChange={(leave_kind) => setF({ ...f, leave_kind })} />
          </div>
        ) : (
          <div className="form-2">
            <Money label="Số tiền" required value={f.amount} onChange={(amount) => setF({ ...f, amount })} />
            {f.kind === "advance"
              ? <label>Ai cầm tiền<input required minLength={2} maxLength={160} value={f.payee || (me?.full_name ?? "")} onChange={(e) => setF({ ...f, payee: e.target.value })} /></label>
              : <><label>Trả cho ai<input required minLength={2} maxLength={160} value={f.payee} onChange={(e) => setF({ ...f, payee: e.target.value })} /></label><Pick label="Loại chi" value={f.category} options={COST} onChange={(category) => setF({ ...f, category })} /></>}
            <label>Cần trước ngày<input type="date" min={today()} value={f.needed_on} onChange={(e) => setF({ ...f, needed_on: e.target.value })} /></label>
          </div>
        )}
        <label>{leave ? "Lý do" : "Dùng vào việc gì"}<textarea rows={3} required minLength={10} maxLength={1000} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></label>
        <FormEnd busy={busy} error={error} onClose={onClose} save="Gửi đề xuất" />
      </form>
    </Modal>
  );
}
