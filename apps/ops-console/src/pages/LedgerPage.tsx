import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { FilesBox, FilesButton } from "@/components/Files";
import { PrintBox, Signs, inWords, longDay } from "@/components/Print";
import { vnd } from "@/lib";
import { FormEnd, Money, MonthPick, Pick, day, orNull, today, useData, useOnceKey, useSend } from "./company";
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
interface MonthTotal { period: string; income: string; expense: string; profit: string }
interface Entry {
  id: string;
  voucher_no: string;
  occurred_on: string;
  category: string;
  amount: string;
  description: string;
  counterparty: string | null;
  invoice_no: string | null;
  channel: string | null;
  created_by_name: string | null;
  voided_at: string | null;
  void_reason: string | null;
  files: number;
}

const IN: Record<string, string> = { other_income: "Thu khác", capital: "Vốn góp, tiền vay" };
const OUT: Record<string, string> = {
  tech: "Máy chủ, tin nhắn, phần mềm",
  office: "Văn phòng, điện thoại",
  marketing: "Quảng cáo, in ấn",
  legal: "Luật sư, kế toán thuê ngoài",
  insurance: "Bảo hiểm xe và chuyến",
  incident: "Đền bù sự cố",
  payroll_tax: "Bảo hiểm xã hội và thuế của lương",
  tax: "Thuế, phí nộp nhà nước",
  loan_repay: "Trả vốn, trả nợ gốc",
  other_expense: "Chi khác",
};
const LABEL: Record<string, string> = { ...IN, ...OUT, salary: "Lương thực trả" };

const cell = (s: string) => `"${(/^[=+\-@\t\r]/.test(s) ? `'${s}` : s).replace(/"/g, '""')}"`;

function download(period: string, rows: Entry[]) {
  const lines = [["Số phiếu", "Ngày", "Thu hay chi", "Loại", "Số tiền", "Nội dung", "Người nhận hoặc trả", "Số hoá đơn", "Người ghi", "Đã huỷ vì", "Kênh quảng cáo"].map(cell).join(",")];
  for (const r of [...rows].reverse()) {
    lines.push([cell(r.voucher_no), cell(day(r.occurred_on)), cell(r.category in IN ? "Thu" : "Chi"), cell(LABEL[r.category] ?? r.category), Math.round(Number(r.amount)), cell(r.description), cell(r.counterparty ?? ""), cell(r.invoice_no ?? ""), cell(r.created_by_name ?? ""), cell(r.void_reason ?? ""), cell(r.channel ? (CHANNEL[r.channel] ?? r.channel) : "")].join(","));
  }
  const url = URL.createObjectURL(new Blob([`\uFEFF${lines.join("\r\n")}`], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `goan-thu-chi-${period}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export function LedgerPage() {
  const { can } = useAuth();
  const ask = useAsk();
  const write = can("company:ledger:write");
  const [period, setPeriod] = useState(today().slice(0, 7));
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
    const reason = await ask({ title: `Huỷ khoản ${vnd(e.amount)}?`, body: e.category === "salary" ? "Phiếu lương quay về trạng thái chưa trả. Dòng này vẫn còn trong sổ, có gạch ngang." : "Dòng này vẫn còn trong sổ, có gạch ngang, và không tính vào lãi lỗ nữa.", confirm: "Huỷ khoản này", danger: true, field: { label: "Lý do", min: 5, quick: ["Ghi nhầm số tiền", "Ghi trùng"] } });
    if (reason) await send(() => api.post(`/ops/company/entries/${e.id}/void`, { reason }));
  }

  return (
    <>
      <div className="bar">
        <MonthPick value={period} onChange={setPeriod} />
        <div className="spacer" />
        <Button disabled={!r} onClick={() => setPrinting("report")}>In báo cáo tháng</Button>
        {write ? <Button onClick={() => setAdding("in")}>Ghi khoản thu</Button> : null}
        {write ? <Button kind="primary" onClick={() => setAdding("out")}>Ghi khoản chi</Button> : null}
      </div>
      <ErrorText>{report.error || entries.error || error}</ErrorText>
      {r ? (
        <>
          <div className="stat-row">
            <div className="stat"><span className="stat-label">Thu</span><span className="stat-value">{vnd(r.total_income)}</span><span className="stat-sub">{r.trips} chuyến, tổng cước {vnd(r.fares)}</span></div>
            <div className="stat"><span className="stat-label">Chi</span><span className="stat-value">{vnd(r.total_expense)}</span></div>
            <div className={Number(r.profit) < 0 ? "stat alert" : "stat"}><span className="stat-label">{Number(r.profit) < 0 ? "Lỗ" : "Lãi"} trước thuế</span><span className="stat-value">{vnd(r.profit)}</span><span className="stat-sub">Nên để dành {vnd(r.insurance_reserve)} dự phòng bảo hiểm</span></div>
          </div>
          {trend.data ? <Trend months={trend.data} /> : null}
          <div className="grid-2">
            <Card title="Từng khoản trong tháng">
              <Table head={["Khoản", "Thu", "Chi"]}>
                {r.income.map((x) => <tr key={x.code}><td>{x.label}</td><td className="nowrap">{vnd(x.amount)}</td><td /></tr>)}
                {r.expense.map((x) => <tr key={x.code}><td>{x.label}</td><td /><td className="nowrap">{vnd(x.amount)}</td></tr>)}
              </Table>
              <p className="hint">Hoa hồng, voucher, hoa hồng quán và thưởng tài xế do hệ thống tự cộng, không ghi tay lại.</p>
              {r.outside.length ? <p className="hint">Không tính vào lãi lỗ: {r.outside.map((x) => `${x.label} ${vnd(x.amount)}`).join("; ")}.</p> : null}
            </Card>
            <Card title="Nợ và tiền giữ hộ, ngay lúc này">
              <dl className="facts">
                <dt>Ký quỹ của tài xế</dt><dd>{vnd(r.held.escrow)}</dd>
                <dt>Còn phải trả tài xế</dt><dd>{vnd(r.held.driver_wallets)}</dd>
                <dt>Còn nợ hoa hồng quán</dt><dd>{vnd(r.held.partner_commissions)}</dd>
                <dt>Tài xế còn nợ GoAn</dt><dd>{vnd(r.held.driver_debts)}</dd>
              </dl>
              <p className="hint">Ký quỹ là tiền của tài xế. Để ở tài khoản riêng, đừng tiêu.</p>
            </Card>
          </div>
        </>
      ) : null}
      <Card title="Sổ thu chi" action={entries.data?.length ? <Button onClick={() => download(period, entries.data ?? [])}>Tải file cho kế toán</Button> : undefined}>
        {!entries.data ? (entries.error ? null : <Empty>Đang tải…</Empty>) : !entries.data.length ? <Empty>Tháng này chưa ghi khoản nào.</Empty> : (
          <Table head={["Số phiếu", "Ngày", "Nội dung", "Loại", "Số tiền", "Chứng từ", ""]}>
            {entries.data.map((e) => (
              <tr key={e.id}>
                <td className="nowrap mono">{e.voucher_no}</td>
                <td className="nowrap">{day(e.occurred_on)}</td>
                <td>{e.voided_at ? <s>{e.description}</s> : <b>{e.description}</b>}<div className="small muted">{[e.counterparty, e.invoice_no ? `Hoá đơn ${e.invoice_no}` : null, e.created_by_name ? `${e.created_by_name} ghi` : null].filter(Boolean).join(", ")}</div>{e.void_reason ? <div className="small">Đã huỷ: {e.void_reason}</div> : null}</td>
                <td>{LABEL[e.category] ?? e.category}{e.channel ? <div className="small muted">{CHANNEL[e.channel] ?? e.channel}</div> : null}</td>
                <td className="nowrap">{e.voided_at ? <s>{vnd(e.amount)}</s> : <>{e.category in IN ? "+" : "−"}{vnd(e.amount)}</>}</td>
                <td><FilesButton count={e.files} onClick={() => setFiles(e)} /></td>
                <td><div className="actions one-line"><Button onClick={() => setPrinting(e)}>In</Button>{e.voided_at ? <Badge>Đã huỷ</Badge> : write && (e.category !== "salary" || can("company:payroll:pay")) ? <Button disabled={busy} onClick={() => void undo(e)}>Huỷ</Button> : null}</div></td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      {adding ? <EntryForm way={adding} onClose={() => setAdding(null)} onDone={(e) => { setAdding(null); setFiles(e); if (e.occurred_on.slice(0, 7) === period) void reload(); else setPeriod(e.occurred_on.slice(0, 7)); }} /> : null}
      {files ? <FilesBox kind="entry" id={files.id} title={`Chứng từ của phiếu ${files.voucher_no}`} hint="Hoá đơn, biên lai, ảnh chuyển khoản cho khoản này." onClose={() => { setFiles(null); void entries.reload(); }} /> : null}
      {printing === "report" && r ? <ReportPrint r={r} period={period} onClose={() => setPrinting(null)} /> : null}
      {printing && printing !== "report" ? <VoucherPrint e={printing} onClose={() => setPrinting(null)} /> : null}
    </>
  );
}

const short = (v: string) => { const n = Number(v); return Math.abs(n) >= 1e6 ? `${(n / 1e6).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} tr` : vnd(n); };

function Trend({ months }: { months: MonthTotal[] }) {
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
  const income = e.category in IN;
  return (
    <PrintBox name={`${income ? "Phiếu thu" : "Phiếu chi"} ${e.voucher_no}`} onClose={onClose}>
      <h1>{income ? "Phiếu thu" : "Phiếu chi"}</h1>
      <p className="sub">{longDay(e.occurred_on)}<br />Số {e.voucher_no}</p>
      {e.voided_at ? <p className="void">Phiếu đã huỷ: {e.void_reason}</p> : null}
      <dl>
        <dt>{income ? "Người nộp tiền" : "Người nhận tiền"}</dt><dd>{e.counterparty ?? <span className="dots" />}</dd>
        <dt>Lý do</dt><dd>{e.description}</dd>
        <dt>Loại</dt><dd>{LABEL[e.category] ?? e.category}{e.channel ? `, kênh ${CHANNEL[e.channel] ?? e.channel}` : ""}</dd>
        <dt>Số tiền</dt><dd><b>{vnd(e.amount)}</b></dd>
        <dt>Bằng chữ</dt><dd><i>{inWords(e.amount)}</i></dd>
        <dt>Chứng từ kèm theo</dt><dd>{[e.invoice_no ? `Hoá đơn số ${e.invoice_no}` : null, e.files ? `${e.files} tệp lưu trên hệ thống` : null].filter(Boolean).join(", ") || "Không có"}</dd>
      </dl>
      <Signs roles={["Giám đốc", "Kế toán", income ? "Người nộp tiền" : "Người nhận tiền", "Người lập phiếu"]} />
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

function EntryForm({ way, onClose, onDone }: { way: "in" | "out"; onClose: () => void; onDone: (e: Entry) => void }) {
  const options = way === "in" ? IN : OUT;
  const [f, setF] = useState({ occurred_on: today(), category: Object.keys(options)[0] ?? "", amount: "", description: "", counterparty: "", invoice_no: "", channel: "" });
  const key = useOnceKey(f);
  const { busy, error, send } = useSend(() => undefined);
  return (
    <Modal title={way === "in" ? "Ghi khoản thu" : "Ghi khoản chi"} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(async () => onDone(await api.post<Entry>("/ops/company/entries", { ...f, channel: f.category === "marketing" && f.channel ? f.channel : undefined, counterparty: orNull(f.counterparty), invoice_no: orNull(f.invoice_no) }, key))); }}>
        <Pick label="Loại" value={f.category} options={options} onChange={(category) => setF({ ...f, category })} />
        {f.category === "marketing" ? <Pick label="Kênh quảng cáo, nếu biết" value={f.channel} options={{ "": "Chưa rõ kênh", ...CHANNEL }} onChange={(channel) => setF({ ...f, channel })} /> : null}
        <div className="form-2">
          <Money label="Số tiền" required value={f.amount} onChange={(amount) => setF({ ...f, amount })} />
          <label>Ngày<input type="date" required max={today()} value={f.occurred_on} onChange={(e) => setF({ ...f, occurred_on: e.target.value })} /></label>
        </div>
        <label>Nội dung<input required minLength={3} maxLength={300} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
        <div className="form-2">
          <label>{way === "in" ? "Ai trả" : "Trả cho ai"}<input maxLength={160} value={f.counterparty} onChange={(e) => setF({ ...f, counterparty: e.target.value })} /></label>
          <label>Số hoá đơn<input maxLength={60} value={f.invoice_no} onChange={(e) => setF({ ...f, invoice_no: e.target.value })} /></label>
        </div>
        <p className="hint">{way === "out" ? "Lương ghi ở mục Nhân viên và lương. " : ""}Ghi rồi không sửa được, sai thì huỷ và ghi lại.</p>
        <FormEnd busy={busy} error={error} onClose={onClose} save="Ghi vào sổ" />
      </form>
    </Modal>
  );
}
