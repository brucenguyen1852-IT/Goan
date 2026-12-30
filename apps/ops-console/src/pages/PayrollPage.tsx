import { useEffect, useState } from "react";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { FilesBox, FilesButton } from "@/components/Files";
import { PrintBox, Signs, inWords, longDay } from "@/components/Print";
import { vnd } from "@/lib";
import { PayBox } from "./money";
import { DEPARTMENT, FormEnd, Money, MonthPick, Pick, day, daysLeft, orNull, today, useData, useMonth, useSend } from "./company";

interface Employee {
  id: string;
  full_name: string;
  department: string;
  position: string;
  phone: string | null;
  contract_type: string;
  start_on: string;
  contract_ends_on: string | null;
  left_on: string | null;
  base_salary: string | null;
  note: string | null;
  staff_id: string | null;
  files: number;
}
interface Payslip {
  id: string;
  employee_id: string;
  employee_name: string;
  base_salary: string;
  standard_days: string;
  work_days: string;
  allowance: string;
  insurance: string;
  income_tax: string;
  deduction: string;
  employer_insurance: string;
  gross: string;
  net: string;
  note: string | null;
  paid_on: string | null;
  voucher_no: string | null;
}

const CONTRACT = { probation: "Thử việc", fixed: "Có thời hạn", indefinite: "Không thời hạn", part_time: "Bán thời gian", service: "Khoán việc" };
const plain = (v: string | undefined) => (v === undefined ? "" : String(Number(v)));

export function PayrollPage() {
  const { can } = useAuth();
  const [left, setLeft] = useState(false);
  const people = useData<Employee[]>(`/ops/company/employees?include_left=${left}`);
  const [editing, setEditing] = useState<Employee | "new" | null>(null);
  const [files, setFiles] = useState<Employee | null>(null);
  const seeSalary = can("company:payroll:read");

  return (
    <>
      <Card title="Hồ sơ nhân viên" action={
        <div className="actions">
          <label className="inline"><input type="checkbox" checked={left} onChange={(e) => setLeft(e.target.checked)} />Hiện cả người đã nghỉ</label>
          {can("company:staff:write") ? <Button kind="primary" onClick={() => setEditing("new")}>Thêm hồ sơ</Button> : null}
        </div>
      }>
        <ErrorText>{people.error}</ErrorText>
        {!people.data ? (people.error ? null : <Empty>Đang tải…</Empty>) : !people.data.length ? <Empty>Chưa có nhân viên nào. Tài xế không nằm ở đây, xem mục Danh sách tài xế.</Empty> : (
          <Table head={["Họ tên", "Phòng ban", "Hợp đồng", ...(seeSalary ? ["Lương tháng"] : []), ""]}>
            {people.data.map((p) => (
              <tr key={p.id}>
                <td><b>{p.full_name}</b><div className="small muted">{p.phone}</div></td>
                <td>{p.position}<div className="small muted">{DEPARTMENT[p.department]}</div></td>
                <td>{CONTRACT[p.contract_type as keyof typeof CONTRACT]}, từ {day(p.start_on)}
                  {p.left_on ? <div><Badge>Nghỉ từ {day(p.left_on)}</Badge></div> : p.contract_ends_on ? <div>{daysLeft(p.contract_ends_on) <= 30 ? <Badge kind={daysLeft(p.contract_ends_on) < 0 ? "bad" : "warn"}>{daysLeft(p.contract_ends_on) < 0 ? "Đã hết hạn" : "Hết hạn"} {day(p.contract_ends_on)}</Badge> : <span className="small muted">Tới {day(p.contract_ends_on)}</span>}</div> : null}
                </td>
                {seeSalary ? <td className="nowrap">{p.base_salary ? vnd(p.base_salary) : <span className="muted">Chưa đặt</span>}</td> : null}
                <td><div className="actions one-line">{seeSalary ? <FilesButton count={p.files} onClick={() => setFiles(p)} /> : null}{can("company:staff:write") ? <Button onClick={() => setEditing(p)}>Sửa</Button> : null}</div></td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      {seeSalary ? <Payroll version={people.data} /> : null}
      {editing ? <EmployeeForm person={editing === "new" ? null : editing} onClose={() => setEditing(null)} onDone={() => { setEditing(null); void people.reload(); }} /> : null}
      {files ? <FilesBox kind="employee" id={files.id} title={`Hồ sơ của ${files.full_name}`} hint="Hợp đồng lao động, CCCD, bằng cấp. Chỉ người được xem lương mới mở được." onClose={() => { setFiles(null); void people.reload(); }} /> : null}
    </>
  );
}

function Payroll({ version }: { version: Employee[] | null }) {
  const { can } = useAuth();
  const ask = useAsk();
  const [period, setPeriod] = useMonth();
  const all = useData<Employee[]>("/ops/company/employees?include_left=true");
  const reloadAll = all.reload;
  useEffect(() => { if (version) void reloadAll(); }, [version, reloadAll]);
  const slips = useData<Payslip[]>(`/ops/company/payslips?period=${period}`);
  const { busy, error, send } = useSend(slips.reload);
  const [form, setForm] = useState<{ person: Employee; slip: Payslip | null } | null>(null);
  const [printing, setPrinting] = useState<Payslip | null>(null);
  const [paying, setPaying] = useState<Payslip | null>(null);
  const write = can("company:payroll:write");

  const people = new Map((all.data ?? []).map((p) => [p.id, p]));
  const waiting = [...people.values()].filter((p) => p.start_on.slice(0, 7) <= period && (!p.left_on || p.left_on.slice(0, 7) >= period) && !slips.data?.some((s) => s.employee_id === p.id));
  const remit = (slips.data ?? []).reduce((n, s) => n + Number(s.insurance) + Number(s.income_tax) + Number(s.employer_insurance), 0);

  async function remove(s: Payslip) {
    if ((await ask({ title: `Xoá phiếu lương của ${s.employee_name}?`, confirm: "Xoá phiếu", danger: true })) !== null) await send(() => api.delete(`/ops/company/payslips/${s.id}`));
  }

  return (
    <Card title="Bảng lương" action={<MonthPick value={period} onChange={setPeriod} />}>
      <ErrorText>{slips.error || all.error || error}</ErrorText>
      {!slips.data || !all.data ? (slips.error || all.error ? null : <Empty>Đang tải…</Empty>) : !slips.data.length && !waiting.length ? <Empty>Tháng này không có ai để trả lương.</Empty> : (
        <Table head={["Nhân viên", "Ngày công", "Tổng lương", "Trừ", "Thực nhận", "Trạng thái", ""]}>
          {slips.data.map((s) => {
            const person = people.get(s.employee_id);
            return (
              <tr key={s.id}>
                <td><b>{s.employee_name}</b>{s.note ? <div className="small muted">{s.note}</div> : null}</td>
                <td className="nowrap">{Number(s.work_days).toLocaleString("vi-VN")} trên {Number(s.standard_days).toLocaleString("vi-VN")}</td>
                <td className="nowrap">{vnd(s.gross)}</td>
                <td className="nowrap">{vnd(Number(s.gross) - Number(s.net))}</td>
                <td className="nowrap"><b>{vnd(s.net)}</b></td>
                <td>{s.paid_on ? <Badge kind="ok">Đã trả {day(s.paid_on)}</Badge> : <Badge kind="warn">Chưa trả</Badge>}</td>
                <td><div className="actions"><Button onClick={() => setPrinting(s)}>In phiếu</Button>{s.paid_on ? null : <>
                  {can("company:payroll:pay") ? <Button kind="primary" disabled={busy} onClick={() => setPaying(s)}>Đã chuyển lương</Button> : null}
                  {write && person ? <Button disabled={busy} onClick={() => setForm({ person, slip: s })}>Sửa</Button> : null}
                  {write ? <Button kind="danger" disabled={busy} onClick={() => void remove(s)}>Xoá</Button> : null}
                </>}</div></td>
              </tr>
            );
          })}
          {waiting.map((p) => (
            <tr key={p.id}>
              <td><b>{p.full_name}</b></td>
              <td colSpan={4} className="muted">{p.base_salary ? "Chưa lập phiếu lương" : "Chưa có mức lương, sửa hồ sơ trước"}</td>
              <td />
              <td>{write && p.base_salary ? <Button onClick={() => setForm({ person: p, slip: null })}>Lập phiếu</Button> : null}</td>
            </tr>
          ))}
        </Table>
      )}
      {remit ? <p className="hint">Còn phải nộp cho tháng này: {vnd(remit)} bảo hiểm và thuế. Nộp xong thì ghi ở Thu chi, loại Bảo hiểm xã hội và thuế của lương.</p> : null}
      {paying ? (
        <PayBox title={`Đã chuyển ${vnd(paying.net)} cho ${paying.employee_name}?`} amount={paying.net} kinds={["bank", "cash"]} save="Đã chuyển" onClose={() => setPaying(null)}
          onSend={async (p) => { await api.post(`/ops/company/payslips/${paying.id}/pay`, { paid_on: p.paid_on, net: paying.net, fund_id: p.fund_id }); setPaying(null); await slips.reload(); }}>
          <p>GoAn không tự chuyển tiền. Bấm sau khi bạn đã chuyển xong, khoản này vào sổ thu chi.</p>
        </PayBox>
      ) : null}
      {printing ? <SlipPrint slip={printing} period={period} person={people.get(printing.employee_id)} onClose={() => setPrinting(null)} /> : null}
      {form ? <SlipForm {...form} period={period} onClose={() => setForm(null)} onDone={() => { setForm(null); void slips.reload(); }} /> : null}
    </Card>
  );
}

function SlipPrint({ slip: s, period, person, onClose }: { slip: Payslip; period: string; person?: Employee; onClose: () => void }) {
  const byDays = Number(s.gross) - Number(s.allowance);
  const rows: [string, string | number][] = [
    ["Lương theo ngày công", byDays],
    ["Phụ cấp, thưởng, làm thêm", s.allowance],
    ["Bảo hiểm nhân viên đóng", -Number(s.insurance)],
    ["Thuế thu nhập cá nhân", -Number(s.income_tax)],
    ["Trừ khác, tạm ứng", -Number(s.deduction)],
  ];
  return (
    <PrintBox name={`Phiếu lương ${period} ${s.employee_name}`} onClose={onClose}>
      <h1>Phiếu lương</h1>
      <p className="sub">Tháng {Number(period.slice(5))} năm {period.slice(0, 4)}</p>
      <dl>
        <dt>Họ tên</dt><dd>{s.employee_name}</dd>
        <dt>Công việc</dt><dd>{person ? `${person.position}, ${DEPARTMENT[person.department]}` : ""}</dd>
        <dt>Mức lương tháng</dt><dd>{vnd(s.base_salary)}</dd>
        <dt>Ngày công</dt><dd>{Number(s.work_days).toLocaleString("vi-VN")} trên {Number(s.standard_days).toLocaleString("vi-VN")}</dd>
      </dl>
      <table>
        <thead><tr><th>Khoản</th><th>Số tiền</th></tr></thead>
        <tbody>{rows.map(([k, v]) => <tr key={k}><td>{k}</td><td>{vnd(v)}</td></tr>)}</tbody>
        <tfoot><tr><td>Thực nhận</td><td>{vnd(s.net)}</td></tr></tfoot>
      </table>
      <p>Bằng chữ: <i>{inWords(s.net)}</i></p>
      <p className="sub left">{s.paid_on ? `Đã trả ${longDay(s.paid_on).toLowerCase()}, phiếu chi số ${s.voucher_no ?? ""}` : "Chưa trả"}. Công ty đóng thêm {vnd(s.employer_insurance)} bảo hiểm cho nhân viên.</p>
      <Signs roles={["Người lập phiếu", "Người nhận"]} />
    </PrintBox>
  );
}

function SlipForm({ person, slip, period, onClose, onDone }: { person: Employee; slip: Payslip | null; period: string; onClose: () => void; onDone: () => void }) {
  const { busy, error, send } = useSend(onDone);
  const [f, setF] = useState({
    standard_days: plain(slip?.standard_days) || "26",
    work_days: plain(slip?.work_days) || "26",
    allowance: plain(slip?.allowance) || "0",
    insurance: plain(slip?.insurance),
    income_tax: plain(slip?.income_tax),
    deduction: plain(slip?.deduction) || "0",
    employer_insurance: plain(slip?.employer_insurance),
    note: slip?.note ?? "",
  });
  const set = (k: keyof typeof f) => (v: string) => setF({ ...f, [k]: v });
  const gross = Math.round((Number(person.base_salary) * Number(f.work_days)) / (Number(f.standard_days) || 1)) + Number(f.allowance);
  const net = gross - Number(f.insurance) - Number(f.income_tax) - Number(f.deduction);
  return (
    <Modal title={`Lương tháng ${Number(period.slice(5))} của ${person.full_name}`} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(() => api.put("/ops/company/payslips", { ...f, allowance: f.allowance || "0", deduction: f.deduction || "0", note: orNull(f.note), employee_id: person.id, period })); }}>
        <p>Mức lương {vnd(person.base_salary)} một tháng.</p>
        <div className="form-2">
          <label>Ngày công chuẩn<input type="number" required min={1} max={31} step={0.5} value={f.standard_days} onChange={(e) => set("standard_days")(e.target.value)} /></label>
          <label>Ngày đã làm<input type="number" required min={0} max={Number(f.standard_days) || 31} step={0.5} value={f.work_days} onChange={(e) => set("work_days")(e.target.value)} /></label>
          <Money label="Phụ cấp, thưởng, làm thêm" value={f.allowance} onChange={set("allowance")} />
          <Money label="Trừ khác, tạm ứng" value={f.deduction} onChange={set("deduction")} />
          <Money label="Bảo hiểm nhân viên đóng" required zero value={f.insurance} onChange={set("insurance")} />
          <Money label="Thuế thu nhập cá nhân" required zero value={f.income_tax} onChange={set("income_tax")} />
          <Money label="Bảo hiểm công ty đóng" required zero value={f.employer_insurance} onChange={set("employer_insurance")} />
        </div>
        <p className="hint">Ba ô bảo hiểm và thuế lấy số từ kế toán, không có thì gõ 0. Hệ thống không tự tính vì tỉ lệ và mức giảm trừ thay đổi theo luật.</p>
        <label>Ghi chú<input maxLength={300} value={f.note} onChange={(e) => set("note")(e.target.value)} /></label>
        <dl className="facts"><dt>Tổng lương</dt><dd>{vnd(gross)}</dd><dt>Thực nhận</dt><dd><b>{vnd(net)}</b></dd></dl>
        <FormEnd busy={busy} error={error} onClose={onClose} save="Lưu phiếu" />
      </form>
    </Modal>
  );
}

function EmployeeForm({ person, onClose, onDone }: { person: Employee | null; onClose: () => void; onDone: () => void }) {
  const { can } = useAuth();
  const { busy, error, send } = useSend(onDone);
  const link = can("company:payroll:write");
  const accounts = useData<{ id: string; full_name: string }[]>(link ? "/ops/company/accounts" : null);
  const [staff, setStaff] = useState(person?.staff_id ?? "");
  const [f, setF] = useState({
    full_name: person?.full_name ?? "",
    department: person?.department ?? "call_center",
    position: person?.position ?? "",
    phone: person?.phone ?? "",
    contract_type: person?.contract_type ?? "probation",
    start_on: person?.start_on ?? today(),
    contract_ends_on: person?.contract_ends_on ?? "",
    left_on: person?.left_on ?? "",
    base_salary: person?.base_salary ? plain(person.base_salary) : "",
    note: person?.note ?? "",
  });
  const save = () => {
    const data = { ...f, ...(link ? { staff_id: orNull(staff) } : {}), phone: orNull(f.phone), contract_ends_on: orNull(f.contract_ends_on), left_on: orNull(f.left_on), base_salary: orNull(f.base_salary), note: orNull(f.note) };
    return person ? api.put(`/ops/company/employees/${person.id}`, data) : api.post("/ops/company/employees", data);
  };
  return (
    <Modal title={person ? `Hồ sơ của ${person.full_name}` : "Thêm hồ sơ nhân viên"} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(save); }}>
        <div className="form-2">
          <label>Họ tên<input autoFocus required minLength={2} maxLength={120} value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></label>
          <label>Số điện thoại<input type="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></label>
          <Pick label="Phòng ban" value={f.department} options={DEPARTMENT} onChange={(department) => setF({ ...f, department })} />
          <label>Công việc<input required minLength={2} maxLength={120} value={f.position} onChange={(e) => setF({ ...f, position: e.target.value })} /></label>
          <Pick label="Loại hợp đồng" value={f.contract_type} options={CONTRACT} onChange={(contract_type) => setF({ ...f, contract_type })} />
          {accounts.data ? <Pick label="Tài khoản Console của người này" value={staff} options={{ "": "Chưa có", ...Object.fromEntries(accounts.data.map((a) => [a.id, a.full_name])) }} onChange={setStaff} /> : null}
          {can("company:payroll:write") ? <Money label="Lương tháng" value={f.base_salary} onChange={(base_salary) => setF({ ...f, base_salary })} /> : null}
          <label>Ngày vào làm<input type="date" required value={f.start_on} onChange={(e) => setF({ ...f, start_on: e.target.value })} /></label>
          <label>Hợp đồng tới ngày<input type="date" min={f.start_on} value={f.contract_ends_on} onChange={(e) => setF({ ...f, contract_ends_on: e.target.value })} /></label>
          {person ? <label>Ngày nghỉ việc<input type="date" min={f.start_on} value={f.left_on} onChange={(e) => setF({ ...f, left_on: e.target.value })} /></label> : null}
        </div>
        <label>Ghi chú<textarea rows={2} maxLength={500} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
        <p className="hint">Hồ sơ này không tạo tài khoản đăng nhập, việc đó Boss làm ở mục Nhân viên và quyền. Gắn tài khoản thì người này gửi được đơn nghỉ phép.</p>
        <FormEnd busy={busy} error={error} onClose={onClose} />
      </form>
    </Modal>
  );
}
