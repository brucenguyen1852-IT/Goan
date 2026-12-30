import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { FilesBox, FilesButton } from "@/components/Files";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { PrintBox, Signs, inWords, longDay } from "@/components/Print";
import { toast } from "@/components/toast";
import { vnd } from "@/lib";
import { FormEnd, Money, MonthPick, Pick, day, orNull, today, useData, useMonth, useOnceKey, useSend } from "./company";
import { COST, IN, OUT, hasVat, needsFile, signed, type Entry } from "./ledger";
import { FundPick, Vat, useFunds, usable, type Fund } from "./money";
import { CHANNEL } from "./marketing/shared";

interface Line { code: string; label: string; amount: string }
interface Report {
  trips: number;
  fares: string;
  income: Line[];
  expense: Line[];
  total_income: string;
  total_expense: string;
  profit: string;
  insurance_reserve: string;
  outside: Line[];
  held: { escrow: string; driver_wallets: string; driver_debts: string; partner_commissions: string };
}
export interface MonthTotal { period: string; income: string; expense: string; profit: string }

export function LedgerPage() {
  const { can } = useAuth();
  const ask = useAsk();
  const write = can("company:ledger:write");
  const [period, setPeriod] = useMonth();
  const report = useData<Report>(`/ops/company/report?period=${period}`);
  const entries = useData<Entry[]>(`/ops/company/entries?period=${period}`);
  const reload = () => Promise.all([report.reload(), entries.reload(), trend.reload()]);
  const { busy, error, send } = useSend(reload);
  const [adding, setAdding] = useState<"in" | "out" | null>(null);
  const [files, setFiles] = useState<Entry | null>(null);
  const [printing, setPrinting] = useState<Entry | "report" | null>(null);
  const trend = useData<MonthTotal[]>("/ops/company/trend?months=6");
  const r = report.data;

  async function undo(e: Entry) {
    const reason = await ask({ title: `Huỷ khoản ${vnd(e.amount)}?`, body: e.category === "salary" ? "Phiếu lương quay về trạng thái chưa trả. Dòng này vẫn còn trong sổ, có gạch ngang." : e.pair_id ? "Cả hai nửa của lần chuyển quỹ này đều huỷ, tiền quay về quỹ cũ trên sổ." : "Tháng chưa khoá thì dòng này còn trong sổ, có gạch ngang. Tháng đã khoá thì GoAn ghi một phiếu điều chỉnh giảm vào hôm nay.", confirm: "Huỷ khoản này", danger: true, field: { label: "Lý do", min: 5, quick: ["Ghi nhầm số tiền", "Ghi trùng"] } });
    if (reason) await send(async () => { await api.post(`/ops/company/entries/${e.id}/void`, { reason }); toast(`Đã huỷ phiếu ${e.voucher_no}`); });
  }

  return (
    <>
      <Head note={`Tháng ${Number(period.slice(5))} năm ${period.slice(0, 4)}${r ? `, ${r.trips} chuyến, tổng cước ${vnd(r.fares)}` : ""}`}>
        <MonthPick value={period} onChange={setPeriod} />
        <Button disabled={!r} onClick={() => setPrinting("report")}>In báo cáo</Button>
        <Link className="btn" to="/books">Khoá sổ</Link>
        {write ? <Button onClick={() => setAdding("in")}><Icon name="plus" />Phiếu thu</Button> : null}
        {write ? <Button kind="primary" onClick={() => setAdding("out")}><Icon name="plus" />Phiếu chi</Button> : null}
      </Head>
      <ErrorText>{report.error || entries.error || error}</ErrorText>
      {r ? (
        <>
          <div className="stat-row">
            <div className="stat"><span className="stat-label">Thu</span><span className="stat-value">{vnd(r.total_income)}</span><span className="stat-sub">{r.trips} chuyến, tổng cước {vnd(r.fares)}</span></div>
            <div className="stat"><span className="stat-label">Chi</span><span className="stat-value">{vnd(r.total_expense)}</span></div>
            <div className={Number(r.profit) < 0 ? "stat alert" : "stat"}><span className="stat-label">{Number(r.profit) < 0 ? "Lỗ" : "Lãi"} trước thuế</span><span className="stat-value">{vnd(Math.abs(Number(r.profit)))}</span><span className="stat-sub">Nên để dành {vnd(r.insurance_reserve)} dự phòng bảo hiểm</span></div>
          </div>
          {trend.data ? <Trend months={trend.data} /> : null}
          <div className="grid-2">
            <Card title="Từng khoản trong tháng">
              <div className="table-wrap"><table>
                <thead><tr><th>Khoản</th><th className="num">Thu</th><th className="num">Chi</th></tr></thead>
                <tbody>
                  {r.income.map((x) => <tr key={x.code}><td>{x.label}</td><td className="num nowrap">{vnd(x.amount)}</td><td /></tr>)}
                  {r.expense.map((x) => <tr key={x.code}><td>{x.label}</td><td /><td className="num nowrap">{vnd(x.amount)}</td></tr>)}
                </tbody>
              </table></div>
              <p className="foot">Hoa hồng, voucher, hoa hồng quán và thưởng tài xế do hệ thống tự cộng, không ghi tay lại.</p>
              {r.outside.length ? <p className="foot">Không tính vào lãi lỗ: {r.outside.map((x) => `${x.label} ${vnd(x.amount)}`).join("; ")}.</p> : null}
            </Card>
            <Card title="Nợ và tiền giữ hộ, ngay lúc này">
              <ul className="rows">
                <li><div><span>Ký quỹ của tài xế<small>Tiền của tài xế, để ở tài khoản riêng, đừng tiêu</small></span><b>{vnd(r.held.escrow)}</b></div></li>
                <li><div><span>Còn phải trả tài xế</span><b>{vnd(r.held.driver_wallets)}</b></div></li>
                <li><div><span>Còn nợ hoa hồng quán</span><b>{vnd(r.held.partner_commissions)}</b></div></li>
                <li><div><span>Tài xế còn nợ GoAn</span><b>{vnd(r.held.driver_debts)}</b></div></li>
              </ul>
            </Card>
          </div>
        </>
      ) : null}
      <Card title="Sổ thu chi">
        {!entries.data ? (entries.error ? null : <Empty>Đang tải…</Empty>) : !entries.data.length ? <Empty>Tháng này chưa ghi khoản nào. Tiền thuê văn phòng, in ấn, điện thoại và các khoản nằm ngoài app thì ghi phiếu ở đây.{write ? <Button onClick={() => setAdding("out")}>Ghi phiếu chi đầu tiên</Button> : null}</Empty> : (
          <div className="table-wrap stack"><table>
            <thead><tr><th>Số phiếu</th><th>Ngày</th><th>Nội dung</th><th>Loại</th><th>Quỹ</th><th className="num">Số tiền</th><th>Chứng từ</th><th /></tr></thead>
            <tbody>
            {entries.data.map((e) => (
              <tr key={e.id}>
                <td className="nowrap mono">{e.voucher_no}</td>
                <td className="nowrap" data-l="Ngày">{day(e.occurred_on)}</td>
                <td className="wrap">{e.voided_at ? <s>{e.description}</s> : <b>{e.description}</b>}<div className="small muted">{[e.counterparty, e.invoice_no ? `Hoá đơn ${e.invoice_no}` : null, e.created_by_name ? `${e.created_by_name} ghi` : null].filter(Boolean).join(", ")}</div>{e.void_reason ? <div className="small">Đã huỷ: {e.void_reason}</div> : null}</td>
                <td data-l="Loại">{e.label}{e.vat_amount ? <div className="small muted">gồm {vnd(e.vat_amount)} thuế GTGT</div> : null}{e.channel ? <div className="small muted">{CHANNEL[e.channel] ?? e.channel}</div> : null}</td>
                <td data-l="Quỹ">{e.fund_name}</td>
                <td className="num nowrap" data-l="Số tiền">{e.voided_at ? <s>{vnd(e.amount)}</s> : <>{signed(e) > 0 ? "+" : "−"}{vnd(Math.abs(signed(e)))}</>}</td>
                <td data-l="Chứng từ"><FilesButton count={e.files} onClick={() => setFiles(e)} />{needsFile(e) ? <div className="small muted">Chưa có</div> : null}</td>
                <td><div className="actions one-line"><Button onClick={() => setPrinting(e)}>In</Button>{e.voided_at ? <Badge>Đã huỷ</Badge> : e.adjusts_id ? <Badge>Điều chỉnh</Badge> : write && e.can_void && (e.category !== "salary" || can("company:payroll:pay")) ? <Button disabled={busy} onClick={() => void undo(e)}>Huỷ</Button> : null}</div></td>
              </tr>
            ))}
            </tbody>
          </table></div>
        )}
      </Card>
      {adding ? <EntryForm way={adding} onClose={() => setAdding(null)} onDone={(e) => { setAdding(null); setFiles(e); if (e.warning) toast(e.warning); if (e.occurred_on.slice(0, 7) === period) void reload(); else setPeriod(e.occurred_on.slice(0, 7)); }} /> : null}
      {files ? <FilesBox kind="entry" id={files.id} title={`Chứng từ của phiếu ${files.voucher_no}`} hint="Hoá đơn, biên lai, ảnh chuyển khoản cho khoản này." onClose={() => { setFiles(null); void entries.reload(); }} /> : null}
      {printing === "report" && r ? <ReportPrint r={r} period={period} onClose={() => setPrinting(null)} /> : null}
      {printing && printing !== "report" ? <VoucherPrint e={printing} onClose={() => setPrinting(null)} /> : null}
    </>
  );
}

const short = (v: string) => { const n = Number(v); return Math.abs(n) >= 1e6 ? `${(n / 1e6).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} tr` : vnd(n); };

export function Trend({ months }: { months: MonthTotal[] }) {
  const top = Math.max(1, ...months.flatMap((m) => [Number(m.income), Number(m.expense)]));
  return (
    <Card title="Thu và chi các tháng gần đây" action={<div className="legend"><span><i className="in" />Thu</span><span><i className="out" />Chi</span></div>}>
      <div className="trend">
        {months.map((m) => (
          <div key={m.period} title={`Tháng ${Number(m.period.slice(5))}: thu ${vnd(m.income)}, chi ${vnd(m.expense)}`}>
            <div className="pair-bars" aria-hidden="true">
              <i className="in" style={{ height: `${Math.max(0, Number(m.income) / top) * 100}%` }} />
              <i className="out" style={{ height: `${Math.max(0, Number(m.expense) / top) * 100}%` }} />
            </div>
            <b>Tháng {Number(m.period.slice(5))}</b>
            <span>Thu {short(m.income)}</span>
            <span>Chi {short(m.expense)}</span>
          </div>
        ))}
      </div>
    </Card>
  );
}

function VoucherPrint({ e, onClose }: { e: Entry; onClose: () => void }) {
  const income = e.income;
  const fix = !!e.adjusts_id;
  const title = fix ? "Phiếu điều chỉnh" : income ? "Phiếu thu" : "Phiếu chi";
  return (
    <PrintBox name={`${title} ${e.voucher_no}`} onClose={onClose}>
      <h1>{title}</h1>
      <p className="sub">{longDay(e.occurred_on)}<br />Số {e.voucher_no}</p>
      {e.voided_at ? <p className="void">Phiếu đã huỷ: {e.void_reason}</p> : null}
      <dl>
        {fix ? <><dt>Điều chỉnh</dt><dd>Ghi giảm một khoản {income ? "thu" : "chi"} của tháng đã khoá sổ</dd></> : <><dt>{income ? "Người nộp tiền" : "Người nhận tiền"}</dt><dd>{e.counterparty ?? <span className="dots" />}</dd></>}
        <dt>Lý do</dt><dd>{e.description}</dd>
        <dt>Loại</dt><dd>{e.label}{e.channel ? `, kênh ${CHANNEL[e.channel] ?? e.channel}` : ""}</dd>
        <dt>Quỹ</dt><dd>{e.fund_name}</dd>
        <dt>{fix ? "Số tiền ghi giảm" : "Số tiền"}</dt><dd><b>{vnd(fix ? Math.abs(Number(e.amount)) : e.amount)}</b></dd>
        <dt>Bằng chữ</dt><dd><i>{inWords(fix ? Math.abs(Number(e.amount)) : e.amount)}</i></dd>
        <dt>Chứng từ kèm theo</dt><dd>{[e.invoice_no ? `Hoá đơn số ${e.invoice_no}` : null, e.files ? `${e.files} tệp lưu trên hệ thống` : null].filter(Boolean).join(", ") || "Không có"}</dd>
      </dl>
      {fix ? <p className="sub left">Phiếu này chỉ sửa số trên sổ, không ai nộp hay nhận tiền theo phiếu này.</p> : null}
      <Signs roles={fix ? ["Giám đốc", "Kế toán", "Người lập phiếu"] : ["Giám đốc", "Kế toán", income ? "Người nộp tiền" : "Người nhận tiền", "Người lập phiếu"]} />
    </PrintBox>
  );
}

function ReportPrint({ r, period, onClose }: { r: Report; period: string; onClose: () => void }) {
  const loss = Number(r.profit) < 0;
  return (
    <PrintBox name={`Báo cáo thu chi ${period}`} onClose={onClose}>
      <h1>Báo cáo thu chi</h1>
      <p className="sub">Tháng {Number(period.slice(5))} năm {period.slice(0, 4)}, {r.trips} chuyến, tổng cước {vnd(r.fares)}</p>
      <table>
        <thead><tr><th>Khoản</th><th>Thu</th><th>Chi</th></tr></thead>
        <tbody>
          {r.income.map((x) => <tr key={x.code}><td>{x.label}</td><td>{vnd(x.amount)}</td><td /></tr>)}
          {r.expense.map((x) => <tr key={x.code}><td>{x.label}</td><td /><td>{vnd(x.amount)}</td></tr>)}
        </tbody>
        <tfoot>
          <tr><td>Cộng</td><td>{vnd(r.total_income)}</td><td>{vnd(r.total_expense)}</td></tr>
          <tr><td>{loss ? "Lỗ" : "Lãi"} trước thuế</td><td colSpan={2}>{vnd(Math.abs(Number(r.profit)))}</td></tr>
        </tfoot>
      </table>
      <p className="sub left">Báo cáo nội bộ, lập từ sổ thu chi và số liệu chuyến trên hệ thống GoAn. Không thay cho báo cáo tài chính nộp cơ quan thuế.</p>
      <Signs roles={["Giám đốc", "Kế toán"]} />
    </PrintBox>
  );
}

export function EntryForm({ way, advance, onClose, onDone }: { way: "in" | "out"; advance?: { request: string; fund: Fund; payee: string | null; left: string }; onClose: () => void; onDone: (e: Entry) => void }) {
  const options = way === "in" ? IN : advance ? COST : OUT;
  const [f, setF] = useState({ occurred_on: today(), category: Object.keys(options)[0] ?? "", amount: "", description: "", counterparty: "", invoice_no: "", channel: "", fund_id: "", vat_rate: "" });
  const { data, error: failed } = useFunds(!advance);
  const funds = advance ? [advance.fund] : usable(data);
  const body = { ...f, fund_id: f.fund_id || funds[0]?.id || "" };
  const key = useOnceKey(body);
  const { busy, error, send } = useSend(() => undefined);
  return (
    <Modal title={way === "in" ? "Phiếu thu" : advance ? "Phiếu chi từ tạm ứng" : "Phiếu chi"} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(async () => onDone(await api.post<Entry>("/ops/company/entries", { ...body, request_id: advance?.request, vat_rate: hasVat(f.category) ? orNull(f.vat_rate) : null, channel: f.category === "marketing" && f.channel ? f.channel : undefined, counterparty: orNull(f.counterparty), invoice_no: orNull(f.invoice_no) }, key))); }}>
        {advance ? <p>{advance.payee} còn giữ {vnd(advance.left)} phải quyết toán.</p> : null}
        <Pick label="Loại" value={f.category} options={options} onChange={(category) => setF({ ...f, category })} />
        {f.category === "marketing" ? <Pick label="Kênh quảng cáo, nếu biết" value={f.channel} options={{ "": "Chưa rõ kênh", ...CHANNEL }} onChange={(channel) => setF({ ...f, channel })} /> : null}
        <div className="form-2">
          <Money label="Số tiền" required value={f.amount} onChange={(amount) => setF({ ...f, amount })} />
          <label>Ngày<input type="date" required max={today()} value={f.occurred_on} onChange={(e) => setF({ ...f, occurred_on: e.target.value })} /></label>
          {advance ? null : <FundPick label={way === "in" ? "Vào quỹ" : "Từ quỹ"} funds={funds} value={body.fund_id} onChange={(fund_id) => setF({ ...f, fund_id })} />}
          {hasVat(f.category) ? <Vat rate={f.vat_rate} onChange={(vat_rate) => setF({ ...f, vat_rate })} /> : null}
        </div>
        <label>Nội dung<input required minLength={3} maxLength={300} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
        <div className="form-2">
          <label>{way === "in" ? "Ai trả" : "Trả cho ai"}<input maxLength={160} value={f.counterparty} onChange={(e) => setF({ ...f, counterparty: e.target.value })} /></label>
          <label>Số hoá đơn<input maxLength={60} value={f.invoice_no} onChange={(e) => setF({ ...f, invoice_no: e.target.value })} /></label>
        </div>
        <p className="hint">{way === "out" ? "Lương ghi ở mục Lương. " : ""}Ghi rồi không sửa được, sai thì huỷ và ghi lại.</p>
        <FormEnd busy={busy || !body.fund_id} error={error || failed} onClose={onClose} save="Ghi vào sổ" />
      </form>
    </Modal>
  );
}
