import { type CSSProperties, useState, type ReactNode } from "react";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";
import { ApiError, api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { toast } from "@/components/toast";
import { message, vnd } from "@/lib";
import { FormEnd, Money, MonthPick, Pick, day, orNull, today, useData, useOnceKey, useSend } from "./company";
import { IN, OUT, hasVat, signed, type Entry } from "./ledger";
import { FundPick, Vat, usable, useFunds, type Fund } from "./money";

interface BankLine { id: string; ref: string; occurred_on: string; amount: string; content: string; entry_id: string | null; voucher_no: string | null; ignored_reason: string | null }
interface Statement { lines: { ref: string; occurred_on: string; amount: string; content: string; known: boolean }[]; total: number; added: number; known: number; skipped: number; matched: number }

const KIND: Record<string, string> = { cash: "Tiền mặt", bank: "Tài khoản ngân hàng", escrow: "Ký quỹ giữ hộ tài xế" };
const BANKS: Record<string, string> = {
  "970436": "Vietcombank", "970422": "MB Bank", "970407": "Techcombank", "970416": "ACB", "970432": "VPBank", "970423": "TPBank", "970403": "Sacombank",
  "970415": "VietinBank", "970418": "BIDV", "970405": "Agribank", "970441": "VIB", "970443": "SHB", "970437": "HDBank", "970448": "OCB", "970426": "MSB", "970431": "Eximbank", "970440": "SeABank",
  "970449": "LPBank", "970428": "Nam A Bank", "970409": "Bac A Bank", "970425": "ABBANK", "970412": "PVcomBank", "970454": "Bản Việt", "970429": "SCB", "970419": "NCB", "970427": "VietABank",
  "970433": "VietBank", "970438": "BaoViet Bank", "970452": "KienlongBank", "970430": "PGBank", "970400": "Saigonbank", "970446": "Co-opBank", "970414": "MBV", "970424": "Shinhan Bank", "970457": "Woori Bank",
};
const sum = (rows: Fund[]) => rows.reduce((n, f) => n + Number(f.balance), 0);
const Signed = ({ v }: { v: string }) => <b className={Number(v) > 0 ? "good" : ""}>{Number(v) > 0 ? "+" : "−"}{vnd(Math.abs(Number(v)))}</b>;

export function FundsPage() {
  const { can } = useAuth();
  const write = can("company:ledger:write");
  const { data, error, reload } = useFunds();
  const [box, setBox] = useState<{ way: "fund"; fund: Fund | null } | { way: "move" } | null>(null);
  const [open, setOpen] = useState("");
  const ours = usable(data, ["bank", "cash", "advance"]);
  const held = usable(data, ["escrow"]);
  const banks = usable(data, ["bank", "escrow"]);
  const at = banks.find((f) => f.id === open) ?? banks[0];
  const done = () => { setBox(null); toast("Đã lưu"); void reload(); };
  const shut = (data ?? []).filter((f) => f.archived_at);
  const again = useSend(reload);
  const line = (f: Fund) => (
    <tr key={f.id}>
      <td><b>{f.name}</b></td>
      <td className="wrap muted">{Number(f.balance) < 0 ? "Đang âm trên sổ, thiếu một phiếu thu hoặc chuyển quỹ" : f.kind === "advance" ? "Nhân viên đang cầm, chờ chứng từ" : f.kind === "bank" || f.account_no ? [BANKS[f.bank_bin ?? ""], f.account_no].filter(Boolean).join(", ") || "Chưa ghi số tài khoản" : f.kind === "cash" ? "Trong két văn phòng" : "Chưa ghi số tài khoản"}{f.is_default && f.kind === "bank" ? ", chọn sẵn khi ghi phiếu" : ""}</td>
      <td className={Number(f.balance) < 0 ? "num nowrap bad" : "num nowrap"}><b>{vnd(f.balance)}</b></td>
      <td><div className="actions one-line">{write && f.kind !== "advance" ? <Button onClick={() => setBox({ way: "fund", fund: f })}>Sửa</Button> : null}</div></td>
    </tr>
  );
  return (
    <>
      <Head note={data ? `Công ty đang có ${vnd(sum(ours))}` : error ? "Chưa tải được quỹ" : "Đang đếm tiền…"}>
        {write ? <><Button onClick={() => setBox({ way: "fund", fund: null })}><Icon name="plus" />Thêm quỹ</Button><Button kind="primary" onClick={() => setBox({ way: "move" })}><Icon name="swap" />Chuyển quỹ</Button></> : null}
      </Head>
      <ErrorText>{error}</ErrorText>
      {data ? (
        <Card title="Quỹ của công ty" action={<strong>{vnd(sum(ours))}</strong>}>
          <div className="table-wrap">
            <table className="fold" style={{ "--h2": '"Ghi chú"', "--h3": '"Số dư"' } as CSSProperties}>
              <thead><tr><th>Quỹ</th><th>Ghi chú</th><th className="num">Số dư</th><th /></tr></thead>
              <tbody>{ours.map(line)}</tbody>
              {held.length ? <tbody><tr className="group"><th colSpan={4}>Tiền giữ hộ tài xế, không phải của công ty</th></tr>{held.map(line)}</tbody> : null}
            </table>
          </div>
          {shut.length ? (
            <details className="skipped">
              <summary>{shut.length} quỹ đã đóng</summary>
              <ul>{shut.map((f) => <li key={f.id}><b>{f.name}</b> {write && f.kind !== "advance" ? <button type="button" className="link" disabled={again.busy} onClick={() => void again.send(async () => { await api.put(`/ops/company/funds/${f.id}`, { name: f.name, kind: f.kind, bank_bin: f.bank_bin, account_no: f.account_no, is_default: false, archived: false }); toast(`Đã mở lại ${f.name}`); })}>Dùng lại</button> : null}</li>)}</ul>
              <ErrorText>{again.error}</ErrorText>
            </details>
          ) : null}
        </Card>
      ) : null}
      {at ? <Statements key={at.id} fund={at} banks={banks} onPick={setOpen} write={write} onChange={() => void reload()} /> : null}
      {box?.way === "fund" ? <FundForm fund={box.fund} onClose={() => setBox(null)} onDone={done} /> : null}
      {box?.way === "move" ? <MoveForm funds={usable(data)} onClose={() => setBox(null)} onDone={done} /> : null}
    </>
  );
}

const refOf = (ref: string) => {
  const body = ref.replace(/^\d{6} /, "").replace(/ -?\d+( #\d+)?$/, "");
  return /^[0-9a-f]{32}$/.test(body) ? "" : body;
};

function FundForm({ fund, onClose, onDone }: { fund: Fund | null; onClose: () => void; onDone: () => void }) {
  const { busy, error, send } = useSend(onDone);
  const [f, setF] = useState({ name: fund?.name ?? "", kind: fund?.kind ?? "bank", bank_bin: fund?.bank_bin ?? "970436", account_no: fund?.account_no ?? "", is_default: fund?.is_default ?? false, archived: false });
  const paper = f.kind === "cash";
  const save = () => {
    const body = { ...f, bank_bin: paper ? null : f.bank_bin, account_no: paper ? null : orNull(f.account_no) };
    return fund ? api.put(`/ops/company/funds/${fund.id}`, body) : api.post("/ops/company/funds", body);
  };
  return (
    <Modal title={fund ? `Sửa quỹ ${fund.name}` : "Thêm quỹ"} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(save); }}>
        <div className="form-2">
          <label>Tên quỹ<input autoFocus required minLength={2} maxLength={80} placeholder="Vietcombank công ty" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
          <Pick label="Loại" value={f.kind} options={KIND} onChange={(kind) => setF({ ...f, kind: kind as Fund["kind"] })} />
          {paper ? null : <Pick label="Ngân hàng" value={f.bank_bin} options={f.bank_bin && !BANKS[f.bank_bin] ? { ...BANKS, [f.bank_bin]: `Mã ${f.bank_bin}` } : BANKS} onChange={(bank_bin) => setF({ ...f, bank_bin })} />}
          {paper ? null : <label>Số tài khoản<input pattern="[0-9A-Za-z]{4,20}" value={f.account_no} onChange={(e) => setF({ ...f, account_no: e.target.value })} /></label>}
        </div>
        <label className="inline"><input type="checkbox" checked={f.is_default} onChange={(e) => setF({ ...f, is_default: e.target.checked })} />Chọn sẵn quỹ này khi ghi phiếu cùng loại</label>
        {fund ? <label className="inline"><input type="checkbox" checked={f.archived} onChange={(e) => setF({ ...f, archived: e.target.checked })} />Đóng quỹ, chỉ được khi số dư bằng 0</label> : null}
        <FormEnd busy={busy} error={error} onClose={onClose} />
      </form>
    </Modal>
  );
}

function MoveForm({ funds, onClose, onDone }: { funds: Fund[]; onClose: () => void; onDone: () => void }) {
  const { busy, error, send } = useSend(onDone);
  const [f, setF] = useState({ from_fund_id: funds[0]?.id ?? "", to_fund_id: funds[1]?.id ?? "", amount: "", occurred_on: today(), description: "" });
  const key = useOnceKey(f);
  const same = f.from_fund_id === f.to_fund_id;
  return (
    <Modal title="Chuyển tiền giữa hai quỹ" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(() => api.post("/ops/company/transfers", { ...f, description: orNull(f.description) }, key)); }}>
        <p className="muted">Dùng khi rút tiền mặt, nộp tiền mặt vào tài khoản, hoặc chuyển giữa hai tài khoản. Không tính vào thu chi.</p>
        <div className="form-2">
          <FundPick label="Từ quỹ" funds={funds} value={f.from_fund_id} onChange={(from_fund_id) => setF({ ...f, from_fund_id })} />
          <FundPick label="Sang quỹ" funds={funds} value={f.to_fund_id} onChange={(to_fund_id) => setF({ ...f, to_fund_id })} />
          <Money label="Số tiền" required value={f.amount} onChange={(amount) => setF({ ...f, amount })} />
          <label>Ngày<input type="date" required max={today()} value={f.occurred_on} onChange={(e) => setF({ ...f, occurred_on: e.target.value })} /></label>
        </div>
        <label>Ghi chú<input maxLength={300} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
        <FormEnd busy={busy || same} error={error || (same ? "Chọn hai quỹ khác nhau. Mới có một quỹ thì thêm quỹ trước." : "")} onClose={onClose} save="Chuyển quỹ" />
      </form>
    </Modal>
  );
}

function Statements({ fund, banks, onPick, write, onChange }: { fund: Fund; banks: Fund[]; onPick: (id: string) => void; write: boolean; onChange: () => void }) {
  const ask = useAsk();
  const [period, setPeriod] = useState(today().slice(0, 7));
  const [left, setLeft] = useState(true);
  const lines = useData<BankLine[]>(`/ops/company/funds/${fund.id}/bank-lines?${left ? "open_only=true" : `period=${period}`}`);
  const { busy, error, send } = useSend(() => { onChange(); return lines.reload(); });
  const [box, setBox] = useState<{ way: "import" } | { way: "match" | "book"; line: BankLine } | null>(null);
  const done = () => { setBox(null); onChange(); void lines.reload(); };

  async function skip(l: BankLine) {
    const ignored_reason = await ask({ title: `Bỏ qua ${vnd(Math.abs(Number(l.amount)))} ngày ${day(l.occurred_on)}?`, body: l.content, confirm: "Bỏ qua", field: { label: "Vì sao không cần phiếu", min: 5, quick: ["Tiền cá nhân chuyển nhầm qua tài khoản", "Đã ghi gộp ở phiếu khác"] } });
    if (ignored_reason) await send(() => api.put(`/ops/company/bank-lines/${l.id}`, { ignored_reason }));
  }

  return (
    <>
      <ErrorText>{lines.error || error}</ErrorText>
      <Card title="Đối chiếu sao kê ngân hàng" action={write ? <Button onClick={() => setBox({ way: "import" })}>Nhập sao kê</Button> : null}>
        <div className="tools">
          {banks.length > 1 ? <select aria-label="Tài khoản" value={fund.id} onChange={(e) => onPick(e.target.value)}>{banks.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}</select> : <b>{fund.name}</b>}
          <div className="segmented" role="group" aria-label="Lọc dòng sao kê">
            <button type="button" aria-pressed={left} onClick={() => setLeft(true)}>Chưa khớp</button>
            <button type="button" aria-pressed={!left} onClick={() => setLeft(false)}>Cả tháng</button>
          </div>
          {left ? null : <MonthPick value={period} onChange={setPeriod} />}
        </div>
      {!lines.data ? (lines.error ? null : <Empty>Đang tải…</Empty>) : !lines.data.length ? (
        <Empty>{left ? "Không còn dòng nào phải khớp. Mỗi tuần tải sao kê từ app ngân hàng (Excel hoặc CSV) rồi nhập vào đây, GoAn tự khớp với phiếu trên sổ và chỉ ra khoản còn thiếu." : "Tháng này chưa nhập sao kê."}</Empty>
      ) : (
        <div>
          <Table head={["Ngày", "Nội dung trên sao kê", "Số tiền", ""]}>
            {lines.data.map((l) => (
              <tr key={l.id}>
                <td className="nowrap">{day(l.occurred_on)}</td>
                <td className="wrap">{l.content}{refOf(l.ref) ? <div className="small muted">Số giao dịch {refOf(l.ref)}</div> : null}</td>
                <td className="nowrap"><Signed v={l.amount} /></td>
                <td><div className="actions one-line mid">
                  {l.voucher_no ? <Badge kind="ok">Khớp {l.voucher_no}</Badge> : l.ignored_reason ? <span title={l.ignored_reason}><Badge>Bỏ qua</Badge></span> : null}
                  {write ? (
                    <>
                      {l.entry_id || l.ignored_reason ? <Button disabled={busy} onClick={() => void send(() => api.put(`/ops/company/bank-lines/${l.id}`, {}))}>Gỡ ra</Button> : (
                        <><Button kind="primary" onClick={() => setBox({ way: "book", line: l })}>Ghi phiếu</Button><Button onClick={() => setBox({ way: "match", line: l })}>Khớp phiếu có sẵn</Button><Button disabled={busy} onClick={() => void skip(l)}>Bỏ qua</Button></>
                      )}
                    </>
                  ) : null}
                </div></td>
              </tr>
            ))}
          </Table>
        </div>
      )}
      </Card>
      {box?.way === "import" ? <ImportBox fund={fund} onClose={() => setBox(null)} onDone={(s) => { toast(`Thêm ${s.added} dòng, tự khớp ${s.matched}`); done(); }} /> : null}
      {box?.way === "match" ? <MatchBox line={box.line} fund={fund} onClose={() => setBox(null)} onDone={done} onBook={() => setBox({ way: "book", line: box.line })} /> : null}
      {box?.way === "book" ? <BookLine line={box.line} onClose={() => setBox(null)} onDone={done} /> : null}
    </>
  );
}

const ROLE: Record<string, string> = { "": "Không dùng", date_col: "Ngày", in_col: "Tiền vào", out_col: "Tiền ra", text_col: "Nội dung", ref_col: "Mã giao dịch" };

function ImportBox({ fund, onClose, onDone }: { fund: Fund; onClose: () => void; onDone: (s: Statement) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [seen, setSeen] = useState<Statement | null>(null);
  const [heads, setHeads] = useState<string[][] | null>(null);
  const [role, setRole] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const width = Math.max(0, ...(heads ?? []).map((r) => r.length));
  const picked = Object.entries(role).filter(([, r]) => r);
  const ready = ["date_col", "in_col", "text_col"].every((r) => picked.some(([, x]) => x === r));

  async function push(f: File, preview: boolean) {
    setBusy(true);
    setError("");
    const body = new FormData();
    body.set("file", f);
    body.set("preview", String(preview));
    for (const [i, r] of picked) body.set(r, i);
    try {
      const out = await api.upload<Statement>(`/ops/company/funds/${fund.id}/statement`, body);
      if (preview) setSeen(out);
      else onDone(out);
    } catch (e) {
      const rows = e instanceof ApiError ? (e.details?.headings as string[][] | undefined) : undefined;
      if (rows?.length) setHeads(rows);
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  const choose = (f: File | undefined) => { if (!f) return; setFile(f); setSeen(null); setHeads(null); setRole({}); void push(f, true); };

  return (
    <Modal title={`Nhập sao kê ${fund.name}`} onClose={onClose} wide>
      <label className={`drop${busy ? " busy" : ""}`} onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); if (!busy) choose(e.dataTransfer.files[0]); }}>
        <input type="file" disabled={busy} accept=".xlsx,.csv,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onChange={(e) => { choose(e.target.files?.[0]); e.target.value = ""; }} />
        <b>{busy ? "Đang đọc…" : file ? file.name : "Chọn tệp hoặc kéo thả vào đây"}</b>
        <span>Tệp Excel .xlsx hoặc CSV tải từ app ngân hàng. Nhập lại tệp cũ cũng không bị trùng.</span>
      </label>
      <ErrorText>{error}</ErrorText>
      {heads && !seen ? (
        <>
          <p>Chọn mỗi cột là gì. Cần ít nhất ngày, tiền vào và nội dung. Nếu tệp chỉ có một cột tiền có dấu trừ thì chọn cột đó là Tiền vào.</p>
          <div className="table-wrap pick-cols"><table>
            <thead><tr>{Array.from({ length: width }, (_, i) => (
              <th key={i}><select aria-label={`Cột ${i + 1}`} value={role[i] ?? ""} onChange={(e) => setRole({ ...Object.fromEntries(Object.entries(role).filter(([, r]) => r !== e.target.value)), [i]: e.target.value })}>{Object.entries(ROLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></th>
            ))}</tr></thead>
            <tbody>{heads.slice(0, 12).map((r, n) => <tr key={n}>{Array.from({ length: width }, (_, i) => <td key={i}>{r[i]}</td>)}</tr>)}</tbody>
          </table></div>
        </>
      ) : null}
      {seen ? (
        <>
          <p><b>{seen.total - seen.known} dòng mới</b>{seen.known ? `, ${seen.known} dòng đã nhập từ trước` : ""}{seen.skipped ? `, bỏ ${seen.skipped} dòng không có ngày hoặc số tiền` : ""}.</p>
          <div className="scroll-box"><Table head={["Ngày", "Nội dung", "Số tiền"]}>
            {seen.lines.map((l, i) => <tr key={i} className={l.known ? "dim" : ""}><td className="nowrap">{day(l.occurred_on)}</td><td className="wrap">{l.content}</td><td className="nowrap"><Signed v={l.amount} /></td></tr>)}
          </Table></div>
          {seen.total > seen.lines.length ? <p className="hint">Mới hiện {seen.lines.length} dòng đầu trên {seen.total}.</p> : null}
        </>
      ) : null}
      <footer>
        <Button onClick={onClose}>Quay lại</Button>
        {heads && !seen
          ? <Button kind="primary" disabled={busy || !ready || !file} onClick={() => file && void push(file, true)}>Xem thử</Button>
          : <Button kind="primary" disabled={busy || !file || !seen || seen.total === seen.known} onClick={() => file && void push(file, false)}>{seen ? `Nhập ${seen.total - seen.known} dòng` : "Nhập sao kê"}</Button>}
      </footer>
    </Modal>
  );
}

const Line = ({ line, children }: { line: BankLine; children?: ReactNode }) => <div className="modal-body"><p><Signed v={line.amount} /> ngày {day(line.occurred_on)}</p><p className="muted">{line.content}</p>{children}</div>;

function MatchBox({ line, fund, onClose, onDone, onBook }: { line: BankLine; fund: Fund; onClose: () => void; onDone: () => void; onBook: () => void }) {
  const month = line.occurred_on.slice(0, 7);
  const near = new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5)) - (line.occurred_on.slice(8) < "16" ? 2 : 0), 1)).toISOString().slice(0, 7);
  const here = useData<Entry[]>(`/ops/company/entries?period=${month}`);
  const next = useData<Entry[]>(near <= today().slice(0, 7) ? `/ops/company/entries?period=${near}` : null);
  const { busy, error, send } = useSend(onDone);
  const rows = [...(here.data ?? []), ...(next.data ?? [])].filter((e) => !e.voided_at && e.fund_id === fund.id && signed(e) === Number(line.amount));
  return (
    <Modal title="Khớp với phiếu nào?" onClose={onClose}>
      <Line line={line} />
      <ErrorText>{here.error || next.error || error}</ErrorText>
      {!here.data ? null : rows.length ? (
        <ul className="choices">
          {rows.map((e) => <li key={e.id}><button type="button" disabled={busy} onClick={() => void send(() => api.put(`/ops/company/bank-lines/${line.id}`, { entry_id: e.id }))}><b>{e.description}</b><small>{e.voucher_no}, {day(e.occurred_on)}, {e.label}</small></button></li>)}
        </ul>
      ) : <p>Không có phiếu nào của quỹ này đúng số tiền đó, cả tháng này lẫn tháng liền kề. Khoản này chưa ghi sổ.</p>}
      <footer><Button onClick={onClose}>Quay lại</Button><Button kind={rows.length ? "default" : "primary"} onClick={onBook}>Ghi phiếu mới</Button></footer>
    </Modal>
  );
}

function BookLine({ line, onClose, onDone }: { line: BankLine; onClose: () => void; onDone: () => void }) {
  const income = Number(line.amount) > 0;
  const options = income ? IN : OUT;
  const [f, setF] = useState({ category: Object.keys(options)[0]!, description: line.content.slice(0, 300), counterparty: "", invoice_no: "", vat_rate: "" });
  const { busy, error, send } = useSend(onDone);
  return (
    <Modal title={income ? "Ghi phiếu thu" : "Ghi phiếu chi"} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(() => api.post(`/ops/company/bank-lines/${line.id}/entry`, { ...f, counterparty: orNull(f.counterparty), invoice_no: orNull(f.invoice_no), vat_rate: hasVat(f.category) ? orNull(f.vat_rate) : null })); }}>
        <Line line={line} />
        <div className="form-2">
          <Pick label="Loại" value={f.category} options={options} onChange={(category) => setF({ ...f, category })} />
          {hasVat(f.category) ? <Vat rate={f.vat_rate} onChange={(vat_rate) => setF({ ...f, vat_rate })} /> : null}
        </div>
        <label>Nội dung<input required minLength={3} maxLength={300} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
        <div className="form-2">
          <label>{income ? "Ai trả" : "Trả cho ai"}<input maxLength={160} value={f.counterparty} onChange={(e) => setF({ ...f, counterparty: e.target.value })} /></label>
          <label>Số hoá đơn<input maxLength={60} value={f.invoice_no} onChange={(e) => setF({ ...f, invoice_no: e.target.value })} /></label>
        </div>
        <FormEnd busy={busy} error={error} onClose={onClose} save="Ghi phiếu và khớp" />
      </form>
    </Modal>
  );
}
