import { useState } from "react";
import { Link } from "react-router-dom";
import { Button, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { toast } from "@/components/toast";
import { message, vnd } from "@/lib";
import { IN, LABEL, OUT } from "../ledger";
import { CHANNEL } from "../marketing/shared";
import { Money, Pick, day, orNull, today, useData, useOnceKey } from "../company";

interface Report { total_income: string; total_expense: string; profit: string; held: { escrow: string; driver_wallets: string; driver_debts: string; partner_commissions: string } }
interface Entry { id: string; voucher_no: string; occurred_on: string; category: string; amount: string; description: string; counterparty: string | null; voided_at: string | null; files: number }
interface Waiting { code: string; label: string; count: number; to: string }

const STEPS: [string, string, string][] = [
  ["transfers", "Khớp hết tiền chuyển khoản về", "/finance"],
  ["vouchers_missing", "Khoản chi nào cũng có chứng từ", "/ledger"],
  ["commissions", "Trả hoa hồng cho quán, gara", "/qr-points"],
  ["payslips_missing", "Lập đủ phiếu lương tháng trước", "/payroll"],
];

export function AccountingHome() {
  const period = today().slice(0, 7);
  const month = Number(period.slice(5));
  const report = useData<Report>(`/ops/company/report?period=${period}`);
  const entries = useData<Entry[]>(`/ops/company/entries?period=${period}`);
  const waiting = useData<Waiting[]>("/ops/company/today");
  const [fresh, setFresh] = useState("");
  const r = report.data;
  const steps = STEPS.map(([code, label, to]) => ({ label, to, left: waiting.data?.find((x) => x.code === code)?.count ?? 0 }));
  const done = steps.filter((s) => !s.left).length;
  const loss = Number(r?.profit) < 0;
  const rows = [...(entries.data ?? [])].sort((a, b) => Number(b.id === fresh) - Number(a.id === fresh)).slice(0, 8);
  const reload = (e: Entry) => { setFresh(e.id); void Promise.all([report.reload(), entries.reload(), waiting.reload()]); };
  return (
    <div className="hm">
      <h1>{!waiting.data ? (waiting.error ? "Chưa tải được sổ." : "Đang tải sổ…") : done < steps.length ? `Còn ${steps.length - done} việc nữa là sổ đủ.` : "Sổ tới hôm nay đã đủ."}</h1>
      <div className="two">
      <section>
        <Quick onDone={reload} />
        <div className="hm-head"><h2>Chứng từ tháng {month}</h2><Link to="/ledger">Mở cả sổ</Link></div>
        <ErrorText>{entries.error || waiting.error}</ErrorText>
        {rows.length ? (
          <div className="card hm-table"><div className="table-wrap"><table>
            <thead><tr><th>Ngày</th><th className="wide">Số phiếu</th><th>Nội dung</th><th className="num">Số tiền</th></tr></thead>
            <tbody>
              {rows.map((e) => (
                <tr key={e.id} className={e.id === fresh ? "flash" : ""}>
                  <td className="nowrap">{day(e.occurred_on).slice(0, 5)}</td>
                  <td className="nowrap wide">{e.voucher_no}</td>
                  <td>{e.voided_at ? <s>{e.description}</s> : e.description}<div className="small muted"><span className="slim">{e.voucher_no}, </span>{LABEL[e.category] ?? e.category}{e.files || e.voided_at || !(e.category in OUT) ? "" : ", chưa có chứng từ"}</div></td>
                  <td className={`num nowrap${e.category in IN && !e.voided_at ? " good" : ""}`}>{e.voided_at ? <s>{vnd(e.amount)}</s> : <b>{e.category in IN ? "+" : "−"}{vnd(e.amount)}</b>}</td>
                </tr>
              ))}
            </tbody>
          </table></div></div>
        ) : entries.data ? <p className="card hm-none">Tháng này chưa ghi khoản nào. Hoa hồng chuyến, voucher và hoa hồng quán do GoAn tự cộng, chỉ cần ghi khoản nằm ngoài app.</p> : null}
      </section>
      <aside>
        <ErrorText>{report.error}</ErrorText>
        {r ? (
          <div className="card hm-box">
            <h2>Tháng {month} tới hôm nay</h2>
            <div className="fund"><span>Thu</span><b>{vnd(r.total_income)}</b></div>
            <div className="fund"><span>Chi</span><b>{vnd(r.total_expense)}</b></div>
            <div className="fund"><span>{loss ? "Lỗ" : "Lãi"} trước thuế</span><b className={loss ? "bad" : "good"}>{vnd(Math.abs(Number(r.profit)))}</b></div>
            <div className="fund"><span>Ký quỹ giữ hộ tài xế<small>Không phải tiền công ty</small></span><b>{vnd(r.held.escrow)}</b></div>
            <Link className="fund" to="/finance"><span>Tài xế còn nợ GoAn</span><b>{vnd(r.held.driver_debts)}</b></Link>
          </div>
        ) : null}
        {waiting.data ? (
          <div className="card hm-box">
            <h2>Việc phải xong trong tháng</h2>
            <div className="fill" role="img" aria-label={`Xong ${done} trên ${steps.length} việc`}><i style={{ width: `${(done / steps.length) * 100}%` }} /></div>
            {steps.map((s) => (
              <Link key={s.label} className={s.left ? "step" : "step ok"} to={s.to}>
                <i aria-hidden="true"><svg viewBox="0 0 16 12"><path d="M2 6l4 4 8-9" /></svg></i>
                <span>{s.label}<small>{s.left ? `Còn ${s.left}` : "Đã xong"}</small></span>
              </Link>
            ))}
          </div>
        ) : null}
      </aside>
      </div>
    </div>
  );
}

const BLANK = { amount: "", description: "", counterparty: "", invoice_no: "", channel: "", occurred_on: "" };

function Quick({ onDone }: { onDone: (e: Entry) => void }) {
  const [way, setWay] = useState<"out" | "in">("out");
  const [f, setF] = useState({ ...BLANK, category: "office" });
  const key = useOnceKey(f);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const flip = (next: "out" | "in") => { setWay(next); setF({ ...f, category: next === "in" ? "other_income" : "office" }); };
  async function save() {
    setBusy(true);
    setError("");
    try {
      const e = await api.post<Entry>("/ops/company/entries", { ...f, occurred_on: f.occurred_on || today(), channel: f.category === "marketing" && f.channel ? f.channel : undefined, counterparty: orNull(f.counterparty), invoice_no: orNull(f.invoice_no) }, key);
      toast(`Đã ghi phiếu ${e.voucher_no}`);
      setF({ ...f, ...BLANK });
      onDone(e);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="card quick" onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <div className="segmented slide" data-at={way === "out" ? 0 : 1} role="group" aria-label="Loại phiếu">
        <button type="button" aria-pressed={way === "out"} onClick={() => flip("out")}>Phiếu chi</button>
        <button type="button" aria-pressed={way === "in"} onClick={() => flip("in")}>Phiếu thu</button>
      </div>
      <div className="quick-row">
        <label>Nội dung<input required minLength={3} maxLength={300} placeholder={way === "out" ? "Tiền điện văn phòng tháng này" : "Quán góp tiền in biển"} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
        <Money label="Số tiền" required value={f.amount} onChange={(amount) => setF({ ...f, amount })} />
        <Pick label="Loại" value={f.category} options={way === "in" ? IN : OUT} onChange={(category) => setF({ ...f, category })} />
      </div>
      <details onInvalidCapture={(e) => { e.currentTarget.open = true; }}>
        <summary>Ngày khác, người nhận, số hoá đơn</summary>
        <div className="quick-row">
          <label>{way === "in" ? "Ai trả" : "Trả cho ai"}<input maxLength={160} value={f.counterparty} onChange={(e) => setF({ ...f, counterparty: e.target.value })} /></label>
          <label>Số hoá đơn<input maxLength={60} value={f.invoice_no} onChange={(e) => setF({ ...f, invoice_no: e.target.value })} /></label>
          <label>Ngày, bỏ trống là hôm nay<input type="date" max={today()} value={f.occurred_on} onChange={(e) => setF({ ...f, occurred_on: e.target.value })} /></label>
        </div>
      </details>
      {f.category === "marketing" ? <Pick label="Kênh quảng cáo, nếu biết" value={f.channel} options={{ "": "Chưa rõ kênh", ...CHANNEL }} onChange={(channel) => setF({ ...f, channel })} /> : null}
      <ErrorText>{error}</ErrorText>
      <footer><span className="hint">{f.occurred_on && f.occurred_on !== today() ? <b>Ghi vào ngày {day(f.occurred_on)}. </b> : null}Ghi rồi không sửa được, sai thì huỷ và ghi lại.</span><Button type="submit" kind="primary" disabled={busy}>Ghi sổ</Button></footer>
    </form>
  );
}
