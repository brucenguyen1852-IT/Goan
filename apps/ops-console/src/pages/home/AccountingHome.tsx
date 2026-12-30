import { useState } from "react";
import { Link } from "react-router-dom";
import { Button, Card, Empty, ErrorText } from "@goan/ui";
import { FilesBox } from "@/components/Files";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { toast } from "@/components/toast";
import { vnd } from "@/lib";
import { EntryForm, Trend, type MonthTotal } from "../LedgerPage";
import { needsFile, signed, type Entry } from "../ledger";
import { usable, useFunds } from "../money";
import { day, today, useData } from "../company";

interface Report { total_income: string; total_expense: string; profit: string; held: { escrow: string; driver_wallets: string; driver_debts: string; partner_commissions: string } }
interface Waiting { code: string; label: string; count: number; to: string }

const STEPS: [string, string, string][] = [
  ["transfers", "Khớp hết tiền chuyển khoản về", "/debts?xem=tai-xe"],
  ["requests_to_pay", "Chi hết đề xuất đã duyệt", "/requests"],
  ["bills_overdue", "Không hoá đơn nào quá hạn", "/debts?xem=hoa-don"],
  ["vouchers_missing", "Khoản chi nào cũng có chứng từ", "/ledger"],
  ["commissions", "Trả hoa hồng cho quán, gara", "/qr-points"],
  ["payslips_missing", "Lập đủ phiếu lương tháng trước", "/payroll"],
  ["month_open", "Khoá sổ các tháng đã hết", "/books"],
];

export function AccountingHome() {
  const period = today().slice(0, 7);
  const month = Number(period.slice(5));
  const report = useData<Report>(`/ops/company/report?period=${period}`);
  const entries = useData<Entry[]>(`/ops/company/entries?period=${period}`);
  const waiting = useData<Waiting[]>("/ops/company/today");
  const trend = useData<MonthTotal[]>("/ops/company/trend?months=6");
  const funds = useFunds();
  const [adding, setAdding] = useState<"in" | "out" | null>(null);
  const [fresh, setFresh] = useState<Entry | null>(null);
  const r = report.data;
  const steps = STEPS.map(([code, label, to]) => ({ label, to, left: waiting.data?.find((x) => x.code === code)?.count ?? 0 }));
  const done = steps.filter((s) => !s.left).length;
  const loss = Number(r?.profit) < 0;
  const mine = usable(funds.data, ["bank", "cash", "advance"]);
  const rows = [...(entries.data ?? [])].sort((a, b) => Number(b.id === fresh?.id) - Number(a.id === fresh?.id)).slice(0, 8);
  const reload = () => void Promise.all([report.reload(), entries.reload(), waiting.reload(), funds.reload(), trend.reload()]);
  return (
    <>
      <Head note={`Tháng ${month} năm ${period.slice(0, 4)}${waiting.data ? (done < steps.length ? `, còn ${steps.length - done} việc là sổ đủ` : ", sổ tới hôm nay đã đủ") : ""}`}>
        <Button onClick={() => setAdding("in")}><Icon name="plus" />Phiếu thu</Button>
        <Button kind="primary" onClick={() => setAdding("out")}><Icon name="plus" />Phiếu chi</Button>
      </Head>
      <ErrorText>{report.error || funds.error || entries.error || waiting.error || trend.error}</ErrorText>
      <div className="stat-row">
        <Link className="stat" to="/funds"><span className="stat-label">Tiền công ty đang có</span><span className="stat-value">{funds.data ? vnd(mine.reduce((n, f) => n + Number(f.balance), 0)) : "—"}</span></Link>
        <Link className="stat" to="/ledger"><span className="stat-label">Thu tháng {month}</span><span className="stat-value">{vnd(r?.total_income)}</span></Link>
        <Link className="stat" to="/ledger"><span className="stat-label">Chi tháng {month}</span><span className="stat-value">{vnd(r?.total_expense)}</span></Link>
        <Link className="stat" to="/ledger"><span className="stat-label">{loss ? "Lỗ" : "Lãi"} trước thuế</span><span className={loss ? "stat-value bad" : "stat-value"}>{r ? vnd(Math.abs(Number(r.profit))) : "—"}</span></Link>
        <Link className="stat" to="/debts?xem=tai-xe"><span className="stat-label">Tài xế còn nợ GoAn</span><span className="stat-value">{vnd(r?.held.driver_debts)}</span></Link>
      </div>
      <div className="grid-2">
        <div className="col">
          <Card title={`Phiếu tháng ${month}`} action={<Link to="/ledger">Mở sổ thu chi</Link>}>
            {rows.length ? (
              <div className="table-wrap"><table>
                <thead><tr><th>Ngày</th><th className="wide">Số phiếu</th><th>Nội dung</th><th className="num">Số tiền</th></tr></thead>
                <tbody>
                  {rows.map((e) => (
                    <tr key={e.id} className={e.id === fresh?.id ? "flash" : ""}>
                      <td className="nowrap">{day(e.occurred_on).slice(0, 5)}</td>
                      <td className="nowrap wide">{e.voucher_no}</td>
                      <td>{e.voided_at ? <s>{e.description}</s> : e.description}<div className="small muted">{e.label}{needsFile(e) ? ", chưa có chứng từ" : ""}</div></td>
                      <td className="num nowrap">{e.voided_at ? <s>{vnd(e.amount)}</s> : <b>{signed(e) > 0 ? "+" : "−"}{vnd(Math.abs(signed(e)))}</b>}</td>
                    </tr>
                  ))}
                </tbody>
              </table></div>
            ) : entries.data ? <Empty>Tháng này chưa có phiếu nào. Hoa hồng chuyến, voucher và hoa hồng quán hệ thống tự cộng, bạn chỉ ghi khoản nằm ngoài app như tiền thuê văn phòng, in ấn, điện thoại.<Button onClick={() => setAdding("out")}>Ghi phiếu chi đầu tiên</Button></Empty> : null}
          </Card>
          {trend.data ? <Trend months={trend.data} /> : null}
        </div>
        <div className="col">
          <Card title="Việc khoá sổ" action={<span className="muted">{waiting.data ? `Xong ${done} trên ${steps.length}` : ""}</span>}>
            <ul className="rows">
              {steps.map((s) => (
                <li key={s.label}><Link to={s.to}><i className={s.left || !waiting.data ? "tick" : "tick on"} aria-hidden="true" /><span>{s.label}</span><b className={s.left ? "" : "ok"}>{!waiting.data ? "" : s.left ? `Còn ${s.left}` : "Đã xong"}</b></Link></li>
              ))}
            </ul>
          </Card>
          <Card title="Quỹ" action={<Link to="/funds">Chuyển quỹ, đối chiếu</Link>}>
            <ul className="rows">
              {usable(funds.data, ["bank", "cash", "advance", "escrow"]).map((f) => (
                <li key={f.id}><Link to="/funds"><span>{f.name}{f.kind === "escrow" ? <small>Giữ hộ tài xế, không phải tiền công ty</small> : null}</span><b className={Number(f.balance) < 0 ? "bad" : ""}>{vnd(f.balance)}</b></Link></li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
      {adding ? <EntryForm way={adding} onClose={() => setAdding(null)} onDone={(e) => { setAdding(null); setFresh(e); toast(e.warning ?? `Đã ghi phiếu ${e.voucher_no}`); reload(); }} /> : null}
      {fresh && !adding && needsFile(fresh) ? <FilesBox kind="entry" id={fresh.id} title={`Chứng từ của phiếu ${fresh.voucher_no}`} hint="Hoá đơn, biên lai, ảnh chuyển khoản cho khoản này." onClose={() => { setFresh(null); reload(); }} /> : null}
    </>
  );
}
