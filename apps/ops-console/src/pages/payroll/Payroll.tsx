import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { PrintBox, Signs, inWords, longDay } from "@/components/Print";
import { toast } from "@/components/toast";
import { message, vnd } from "@/lib";
import { DEPARTMENT, FormEnd, Money, MonthPick, day, orNull, today, useData, useMonth, useSend } from "../company";
import { PayBox } from "../money";
import { Receipt } from "./Receipt";
import { num, plain, type Auto, type Payslip } from "./types";

interface Row { employee_id: string; full_name: string; department: string; position: string; left_on: string | null; base_salary: string | null; standard_days: string; paid_days: string; unmarked: number; slip: Payslip | null; stale: boolean; problem: string | null }
interface Month { period: string; rates: boolean; rows: Row[]; totals: Record<"gross" | "net" | "insurance" | "income_tax" | "employer_insurance" | "union_fee", string> }
interface Built { made: number; updated: number; skipped: { full_name: string; why: string }[] }

const lastMonth = () => { const [y, m] = today().split("-").map(Number); return m === 1 ? `${y! - 1}-12` : `${y}-${String(m! - 1).padStart(2, "0")}`; };

function headline(month: Month) {
  const name = `Lương tháng ${Number(month.period.slice(5))}`;
  if (!month.rows.length) return `${name} không có ai để trả`;
  const none = month.rows.filter((r) => !r.slip).length;
  const unpaid = month.rows.filter((r) => r.slip && !r.slip.paid_on).length;
  if (none === month.rows.length) return `${name} chưa tính cho ai`;
  if (none) return `${name} còn ${none} người chưa có phiếu`;
  return unpaid ? `${name} còn ${unpaid} phiếu chưa trả` : `${name} đã trả đủ ${month.rows.length} người`;
}

export function Payroll() {
  const { can } = useAuth();
  const ask = useAsk();
  const [period, setPeriod] = useMonth(lastMonth());
  const { data, error, reload } = useData<Month>(`/ops/company/payroll?period=${period}`);
  const { busy, error: failed, send } = useSend(reload);
  const [skipped, setSkipped] = useState<Built["skipped"]>([]);
  const [form, setForm] = useState<Row | null>(null);
  const [printing, setPrinting] = useState<Row | null>(null);
  const [paying, setPaying] = useState<Payslip | null>(null);
  const write = can("company:payroll:write");
  const todo = (data?.rows ?? []).filter((r) => !r.slip || r.stale).length;
  const t = data?.totals;
  const remit = t ? Number(t.insurance) + Number(t.income_tax) + Number(t.employer_insurance) + Number(t.union_fee) : 0;

  async function build() {
    const r = await api.post<Built>(`/ops/company/payroll/${period}/build`, {});
    setSkipped(r.skipped);
    toast([r.made && `Lập ${r.made} phiếu`, r.updated && `tính lại ${r.updated} phiếu`].filter(Boolean).join(", ") || "Không có phiếu nào thay đổi");
  }
  async function remove(s: Payslip) {
    if ((await ask({ title: `Xoá phiếu lương của ${s.employee_name}?`, confirm: "Xoá phiếu", danger: true })) !== null) await send(() => api.delete(`/ops/company/payslips/${s.id}`));
  }

  return (
    <>
      <Head note={data ? headline(data) : error ? "Chưa tải được bảng lương" : "Đang mở bảng lương…"}>
        <MonthPick value={period} onChange={(p) => { setPeriod(p); setSkipped([]); }} />
        {write && data?.rows.length ? <Button kind="primary" disabled={busy || !todo} onClick={() => void send(build)}>{todo ? "Tính lương cả tháng" : "Đã tính đủ"}</Button> : null}
      </Head>
      <ErrorText>{error || failed}</ErrorText>
      {data && !data.rates ? <p className="card unsure">Hệ thống chưa có mức bảo hiểm và thuế của năm {period.slice(0, 4)}, nên bốn số đó kế toán phải gõ tay trên từng phiếu.</p> : null}
      {skipped.length ? <div className="card unsure"><b>{skipped.length} người chưa tính được</b><ul className="why">{skipped.map((s) => <li key={s.full_name}>{s.full_name}: {s.why}</li>)}</ul></div> : null}
      {t && Number(t.gross) ? (
        <div className="stat-row">
          <div className="stat"><span className="stat-label">Tổng lương</span><span className="stat-value">{vnd(t.gross)}</span></div>
          <div className="stat"><span className="stat-label">Nhân viên thực nhận</span><span className="stat-value">{vnd(t.net)}</span></div>
          <div className="stat"><span className="stat-label">Bảo hiểm, thuế, công đoàn phải nộp</span><span className="stat-value">{vnd(remit)}</span></div>
          <div className="stat"><span className="stat-label">Công ty chi tất cả</span><span className="stat-value">{vnd(Number(t.gross) + Number(t.employer_insurance) + Number(t.union_fee))}</span></div>
        </div>
      ) : null}
      {data ? <Card title={`Bảng lương tháng ${Number(period.slice(5))} năm ${period.slice(0, 4)}`}>
      {data.rows.length ? (
        <div className="table-wrap stack"><table>
          <thead><tr><th>Nhân viên</th><th>Ngày công</th><th className="num">Tổng lương</th><th className="num">Bảo hiểm</th><th className="num">Thuế</th><th className="num">Thực nhận</th><th>Trạng thái</th><th /></tr></thead>
          <tbody>
            {data.rows.map((r) => {
              const s = r.slip;
              return (
                <tr key={r.employee_id}>
                  <td><b className="nowrap">{r.full_name}</b><div className="small muted">{r.position}, {DEPARTMENT[r.department]}</div></td>
                  <td className="nowrap" data-l="Ngày công">{num(s?.work_days ?? r.paid_days)} trên {num(s?.standard_days ?? r.standard_days)}{r.unmarked ? <div className="small"><Link to={`/payroll?xem=cong&tuan=${period}-01`}>{r.unmarked} ngày chưa chấm</Link></div> : null}</td>
                  {s ? <>
                    <td className="num nowrap" data-l="Tổng lương">{vnd(s.gross)}</td>
                    <td className="num nowrap" data-l="Bảo hiểm">{vnd(s.insurance)}</td>
                    <td className="num nowrap" data-l="Thuế">{vnd(s.income_tax)}</td>
                    <td className="num nowrap" data-l="Thực nhận"><b>{vnd(s.net)}</b></td>
                    <td data-l="Trạng thái">{s.paid_on ? <Badge kind="ok">Đã trả {day(s.paid_on)}</Badge> : r.stale ? <Badge kind="bad">Số liệu đã đổi, tính lại</Badge> : <Badge kind="warn">Chưa trả</Badge>}</td>
                  </> : <td colSpan={5} className="muted wrap">{r.problem ?? "Chưa lập phiếu lương"}</td>}
                  <td><div className="actions one-line fold">
                    {s && !s.paid_on && !r.stale && can("company:payroll:pay") ? <Button kind="primary" disabled={busy} onClick={() => setPaying(s)}>Đã chuyển lương</Button> : null}
                    {s ? <Button onClick={() => setPrinting(r)}>In phiếu</Button> : null}
                    {write && !s?.paid_on && r.base_salary ? <Button disabled={busy} onClick={() => setForm(r)}>{s ? "Sửa" : "Lập phiếu"}</Button> : null}
                    {write && s && !s.paid_on ? <Button disabled={busy} onClick={() => void remove(s)}>Xoá</Button> : null}
                  </div></td>
                </tr>
              );
            })}
          </tbody>
        </table></div>
      ) : <Empty>Tháng này chưa có nhân viên nào. Thêm ở thẻ Hồ sơ rồi quay lại.</Empty>}
      {remit ? <p className="foot">Nộp bảo hiểm và thuế xong thì ghi ở Thu chi, loại Bảo hiểm xã hội và thuế của lương.</p> : null}
      </Card> : null}
      {paying ? (
        <PayBox title={`Đã chuyển ${vnd(paying.net)} cho ${paying.employee_name}?`} amount={paying.net} kinds={["bank", "cash"]} save="Đã chuyển" on={paying.calc?.pay_on ?? undefined} onClose={() => setPaying(null)}
          onSend={async (p) => { await api.post(`/ops/company/payslips/${paying.id}/pay`, { paid_on: p.paid_on, net: paying.net, fund_id: p.fund_id }); setPaying(null); await reload(); }}>
          <p>GoAn không tự chuyển tiền. Bấm sau khi bạn đã chuyển xong, khoản này vào sổ thu chi.</p>
        </PayBox>
      ) : null}
      {printing?.slip ? <SlipPrint slip={printing.slip} work={`${printing.position}, ${DEPARTMENT[printing.department]}`} onClose={() => setPrinting(null)} /> : null}
      {form ? <SlipForm row={form} period={period} onClose={() => setForm(null)} onDone={() => { setForm(null); void reload(); }} /> : null}
    </>
  );
}

export function SlipPrint({ slip: s, work, onClose }: { slip: Payslip; work: string; onClose: () => void }) {
  return (
    <PrintBox name={`Phiếu lương ${s.period} ${s.employee_name}`} onClose={onClose}>
      <h1>Phiếu lương</h1>
      <p className="sub">Tháng {Number(s.period.slice(5))} năm {s.period.slice(0, 4)}</p>
      <dl><dt>Họ tên</dt><dd>{s.employee_name}</dd><dt>Công việc</dt><dd>{work}</dd></dl>
      <Receipt slip={s} />
      <p>Bằng chữ: <i>{inWords(s.net)}</i></p>
      <p className="sub left">{s.paid_on ? `Đã trả ${longDay(s.paid_on).toLowerCase()}, phiếu chi số ${s.voucher_no ?? ""}` : "Chưa trả"}. {s.note}</p>
      <Signs roles={["Người lập phiếu", "Người nhận"]} />
    </PrintBox>
  );
}

const AUTO: Record<Auto, string> = { work_days: "Ngày công hưởng lương", standard_days: "Ngày công chuẩn", insurance: "Bảo hiểm nhân viên đóng", income_tax: "Thuế thu nhập cá nhân", employer_insurance: "Bảo hiểm công ty đóng", union_fee: "Kinh phí công đoàn" };
const DAYS: Auto[] = ["work_days", "standard_days"];

function AutoField({ name, value, machine, onChange }: { name: Auto; value: string | null; machine: string; onChange: (v: string | null) => void }) {
  const days = DAYS.includes(name);
  if (value === null) return <div className="auto"><span>{AUTO[name]}</span><b>{machine === "" ? "Chưa có" : days ? num(machine) : vnd(machine)}</b><button type="button" className="link" aria-label={`Sửa tay ${AUTO[name].toLowerCase()}`} onClick={() => onChange(machine || "0")}>Sửa tay</button></div>;
  return (
    <div className="auto typed">
      {days ? <label>{AUTO[name]}<input type="number" required min={name === "standard_days" ? 1 : 0} max={31} step={0.5} value={value} onChange={(e) => onChange(e.target.value)} /></label> : <Money label={AUTO[name]} required zero value={value} onChange={onChange} />}
      <button type="button" className="link" onClick={() => onChange(null)}>Để máy tính</button>
    </div>
  );
}

function SlipForm({ row, period, onClose, onDone }: { row: Row; period: string; onClose: () => void; onDone: () => void }) {
  const old = row.slip;
  const { busy, error, send } = useSend(onDone);
  const [f, setF] = useState({ allowance: plain(old?.allowance), exempt_pay: plain(old?.exempt_pay), deduction: plain(old?.deduction), note: old?.note ?? "" });
  const [typed, setTyped] = useState(() => Object.fromEntries(Object.keys(AUTO).map((k) => [k, old?.manual.includes(k as Auto) ? plain(old[k as Auto]) : null])) as Record<Auto, string | null>);
  const [seen, setSeen] = useState<Payslip | null>(old);
  const [payOn, setPayOn] = useState(old?.calc?.pay_on ?? "");
  const [why, setWhy] = useState("");
  const [behind, setBehind] = useState(true);
  const body = useMemo(() => ({ employee_id: row.employee_id, period, ...typed, allowance: f.allowance || "0", exempt_pay: f.exempt_pay || "0", deduction: f.deduction || "0", note: orNull(f.note), pay_on: row.left_on ? orNull(payOn) : null }), [row.employee_id, row.left_on, period, typed, f, payOn]);
  useEffect(() => {
    let on = true;
    setBehind(true);
    const t = setTimeout(() => api.post<Payslip>("/ops/company/payslips/preview", body).then((s) => { if (on) { setSeen(s); setWhy(""); setBehind(false); } }, (e) => { if (on) setWhy(message(e)); }), 250);
    return () => { on = false; clearTimeout(t); };
  }, [body]);
  const field = (k: Auto) => <AutoField key={k} name={k} value={typed[k]} machine={plain(seen?.[k])} onChange={(v) => setTyped({ ...typed, [k]: v })} />;
  return (
    <Modal wide title={`Lương tháng ${Number(period.slice(5))} của ${row.full_name}`} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(() => api.put("/ops/company/payslips", body)); }}>
        <div className="slip">
          <div className="slip-in">
            {DAYS.map(field)}
            <Money label="Phụ cấp, thưởng" value={f.allowance} onChange={(allowance) => setF({ ...f, allowance })} />
            <Money label="Làm thêm giờ, tiền ăn, không tính thuế" hint="Tiền ăn miễn thuế tối đa 1.200.000đ một tháng." value={f.exempt_pay} onChange={(exempt_pay) => setF({ ...f, exempt_pay })} />
            <Money label="Trừ khác, tạm ứng" value={f.deduction} onChange={(deduction) => setF({ ...f, deduction })} />
            {(["insurance", "income_tax", "employer_insurance", "union_fee"] as Auto[]).map(field)}
            {row.left_on ? <label>Ngày trả lương<input type="date" max={today()} value={payOn} onChange={(e) => setPayOn(e.target.value)} /><span className="hint">Nghỉ việc từ {day(row.left_on)}. Trả sau ngày đó thì khấu trừ thuế 10%. Để trống là trả hôm nay.</span></label> : null}
            <label>Ghi chú<input maxLength={300} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
          </div>
          <div className="slip-out" aria-live="polite" data-behind={behind}>
            {seen ? <Receipt slip={seen} /> : why ? null : <Empty>Đang tính…</Empty>}
            {why ? <ErrorText>{why}</ErrorText> : seen?.calc?.notes.length ? <ul className="why">{seen.calc.notes.map((n) => <li key={n}>{n}</li>)}</ul> : null}
          </div>
        </div>
        <FormEnd busy={busy || behind} error={error} onClose={onClose} save="Lưu phiếu" />
      </form>
    </Modal>
  );
}
