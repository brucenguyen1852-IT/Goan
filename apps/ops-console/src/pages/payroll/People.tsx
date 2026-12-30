import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal } from "@/components/Ask";
import { FilesBox, FilesButton } from "@/components/Files";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { vnd } from "@/lib";
import { DEPARTMENT, FormEnd, Money, Pick, day, daysLeft, orNull, today, useData, useSend } from "../company";
import { CONTRACT, WEEK, plain, plus, type Employee } from "./types";

const monthOf = (period: string) => `tháng ${Number(period.slice(5))}/${period.slice(0, 4)}`;

export function People() {
  const { can } = useAuth();
  const [left, setLeft] = useState(false);
  const { data, error, reload } = useData<Employee[]>(`/ops/company/employees?include_left=${left}`);
  const [editing, setEditing] = useState<Employee | "new" | null>(null);
  const [files, setFiles] = useState<Employee | null>(null);
  const seeSalary = can("company:payroll:read");
  const write = can("company:staff:write");
  return (
    <>
      <Head note={!data ? (error ? "Chưa tải được hồ sơ" : "Đang mở hồ sơ…") : `${data.filter((p) => !p.left_on || p.left_on >= today()).length || "Chưa có"} nhân viên đang làm`}>
        {write ? <Button kind="primary" onClick={() => setEditing("new")}><Icon name="plus" />Thêm hồ sơ</Button> : null}
      </Head>
      <ErrorText>{error}</ErrorText>
      <Card>
        <div className="tools">
          <div className="segmented" role="group" aria-label="Lọc nhân viên">
            <button type="button" aria-pressed={!left} onClick={() => setLeft(false)}>Đang làm</button>
            <button type="button" aria-pressed={left} onClick={() => setLeft(true)}>Cả người đã nghỉ</button>
          </div>
        </div>
      {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !data.length ? <Empty>Chưa có hồ sơ nhân viên nào. Có hồ sơ rồi mới chấm công và tính lương được. Tài xế không nằm ở đây, xem mục Tài xế.{write ? <Button onClick={() => setEditing("new")}>Thêm hồ sơ đầu tiên</Button> : null}</Empty> : (
        <div className="table-wrap stack"><table>
          <thead><tr><th>Họ tên</th><th>Công việc</th><th>Hợp đồng</th>{seeSalary ? <th className="num">Lương tháng</th> : null}<th /></tr></thead>
          <tbody>
            {data.map((p) => (
              <tr key={p.id}>
                <td><b>{p.full_name}</b><div className="small muted">{p.phone}</div></td>
                <td>{p.position}<div className="small muted">{DEPARTMENT[p.department]}</div></td>
                <td>{CONTRACT[p.contract_type as keyof typeof CONTRACT]}, từ {day(p.start_on)}
                  {p.left_on ? <div><Badge>Nghỉ từ {day(p.left_on)}</Badge></div> : p.contract_ends_on ? <div>{daysLeft(p.contract_ends_on) <= 30 ? <Badge kind={daysLeft(p.contract_ends_on) < 0 ? "bad" : "warn"}>{daysLeft(p.contract_ends_on) < 0 ? "Đã hết hạn" : "Hết hạn"} {day(p.contract_ends_on)}</Badge> : <span className="small muted">Tới {day(p.contract_ends_on)}</span>}</div> : null}
                  {p.terms_since && p.terms_since > today().slice(0, 7) ? <div className="small muted">Mức đang ghi áp dụng từ {monthOf(p.terms_since)}</div> : null}
                </td>
                {seeSalary ? <td className="num nowrap" data-l="Lương tháng">{p.base_salary ? vnd(p.base_salary) : <span className="muted">Chưa đặt</span>}{p.dependants ? <div className="small muted">{p.dependants} người phụ thuộc</div> : null}</td> : null}
                <td><div className="actions one-line">{seeSalary ? <FilesButton count={p.files} onClick={() => setFiles(p)} /> : null}{write ? <Button onClick={() => setEditing(p)}>Sửa</Button> : null}</div></td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
      </Card>
      {editing ? <EmployeeForm person={editing === "new" ? null : editing} onClose={() => setEditing(null)} onDone={() => { setEditing(null); void reload(); }} /> : null}
      {files ? <FilesBox kind="employee" id={files.id} title={`Hồ sơ của ${files.full_name}`} hint="Hợp đồng lao động, CCCD, bằng cấp. Chỉ người được xem lương mới mở được." onClose={() => { setFiles(null); void reload(); }} /> : null}
    </>
  );
}

function EmployeeForm({ person, onClose, onDone }: { person: Employee | null; onClose: () => void; onDone: () => void }) {
  const { can } = useAuth();
  const { busy, error, send } = useSend(onDone);
  const money = can("company:payroll:write");
  const accounts = useData<{ id: string; full_name: string }[]>(money ? "/ops/company/accounts" : null);
  const [f, setF] = useState({
    full_name: person?.full_name ?? "",
    department: person?.department ?? "call_center",
    position: person?.position ?? "",
    phone: person?.phone ?? "",
    contract_type: person?.contract_type ?? "probation",
    start_on: person?.start_on ?? today(),
    contract_ends_on: person?.contract_ends_on ?? "",
    left_on: person?.left_on ?? "",
    work_week: person?.work_week ?? "1111110",
    note: person?.note ?? "",
  });
  const [pay, setPay] = useState({
    base_salary: plain(person?.base_salary),
    insurance_salary: plain(person?.insurance_salary),
    dependants: String(person?.dependants ?? 0),
    insurance_exempt: person?.insurance_exempt ?? "",
    tax_commitment: person?.tax_commitment ?? false,
    staff_id: person?.staff_id ?? "",
  });
  const thisMonth = today().slice(0, 7);
  const nextMonth = plus(`${thisMonth}-28`, 7).slice(0, 7);
  const since = person?.terms_since ?? "";
  const [picked, setPicked] = useState<string | null>(null);
  const terms = ({ contract_type, contract_ends_on, work_week }: typeof f, { base_salary, insurance_salary, dependants, insurance_exempt, tax_commitment }: typeof pay) => JSON.stringify([contract_type, contract_ends_on, work_week, base_salary, insurance_salary, dependants, insurance_exempt, tax_commitment]);
  const [before] = useState(() => terms(f, pay));
  const changed = terms(f, pay) !== before;
  const from = picked ?? (changed && since < thisMonth ? thisMonth : since);
  const save = () => {
    const data = {
      ...(person ? { seen: person.updated_at } : {}), ...(person && (changed || from !== since) ? { terms_from: from } : {}),
      ...f, phone: orNull(f.phone), contract_ends_on: orNull(f.contract_ends_on), left_on: orNull(f.left_on), note: orNull(f.note),
      ...(money ? { ...pay, base_salary: orNull(pay.base_salary), insurance_salary: orNull(pay.insurance_salary), dependants: Number(pay.dependants), insurance_exempt: orNull(pay.insurance_exempt), staff_id: orNull(pay.staff_id) } : {}),
    };
    return person ? api.put(`/ops/company/employees/${person.id}`, data) : api.post("/ops/company/employees", data);
  };
  const soon = new Date(`${f.start_on || today()}T00:00:00Z`);
  soon.setUTCMonth(soon.getUTCMonth() + 3, soon.getUTCDate() - 1);
  const insured = ["fixed", "indefinite", "part_time"].includes(f.contract_type);
  return (
    <Modal wide title={person ? `Hồ sơ của ${person.full_name}` : "Thêm hồ sơ nhân viên"} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(save); }}>
        <div className="form-2">
          <label>Họ tên<input required minLength={2} maxLength={120} value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></label>
          <label>Số điện thoại<input type="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></label>
          <Pick label="Phòng ban" value={f.department} options={DEPARTMENT} onChange={(department) => setF({ ...f, department })} />
          <label>Công việc<input required minLength={2} maxLength={120} value={f.position} onChange={(e) => setF({ ...f, position: e.target.value })} /></label>
          <Pick label="Loại hợp đồng" value={f.contract_type} options={CONTRACT} onChange={(contract_type) => setF({ ...f, contract_type })} />
          <label>Ngày vào làm<input type="date" required value={f.start_on} onChange={(e) => setF({ ...f, start_on: e.target.value })} /></label>
          <label>Hợp đồng tới ngày<input type="date" min={f.start_on} value={f.contract_ends_on} onChange={(e) => setF({ ...f, contract_ends_on: e.target.value })} /></label>
          {person ? <label>Ngày nghỉ việc<input type="date" min={f.start_on} value={f.left_on} onChange={(e) => setF({ ...f, left_on: e.target.value })} /></label> : null}
        </div>
        <fieldset className="week"><legend>Ngày làm trong tuần</legend>{WEEK.map((w, i) => <label key={w}><input type="checkbox" checked={f.work_week[i] === "1"} disabled={f.work_week === "0000000".slice(0, i) + "1" + "0000000".slice(i + 1)} onChange={(e) => setF({ ...f, work_week: f.work_week.slice(0, i) + (e.target.checked ? "1" : "0") + f.work_week.slice(i + 1) })} />{w}</label>)}</fieldset>
        {money ? (
          <div className="form-2 pay-part">
            <Money label="Lương tháng" value={pay.base_salary} onChange={(base_salary) => setPay({ ...pay, base_salary })} />
            <Money label="Lương đóng bảo hiểm" hint="Để trống thì đóng theo lương tháng." value={pay.insurance_salary} onChange={(insurance_salary) => setPay({ ...pay, insurance_salary })} />
            <label>Người phụ thuộc đã đăng ký<input type="number" min={0} max={20} required value={pay.dependants} onChange={(e) => setPay({ ...pay, dependants: e.target.value })} /></label>
            {accounts.data ? <Pick label="Tài khoản Console của người này" value={pay.staff_id} options={{ "": "Chưa có", ...Object.fromEntries(accounts.data.map((a) => [a.id, a.full_name])) }} onChange={(staff_id) => setPay({ ...pay, staff_id })} /> : null}
            {insured ? <Pick label="Bảo hiểm xã hội" value={pay.insurance_exempt} options={{ "": "Đóng ở GoAn", elsewhere: "Đã đóng ở công ty khác", pension: "Đang hưởng lương hưu, không đóng" }} onChange={(insurance_exempt) => setPay({ ...pay, insurance_exempt })} /> : null}
            {!insured || (f.contract_ends_on && f.contract_ends_on < soon.toISOString().slice(0, 10)) ? <label className="inline"><input type="checkbox" checked={pay.tax_commitment} onChange={(e) => setPay({ ...pay, tax_commitment: e.target.checked })} />Đã nộp cam kết 08/CK-TNCN, không khấu trừ 10%</label> : null}
          </div>
        ) : null}
        {person && (changed || since) ? (
          <label className="from-month">{changed ? "Hợp đồng, lương mới áp dụng từ tháng" : "Lần đổi hợp đồng, lương gần nhất áp dụng từ tháng"}
            <input type="month" required max={nextMonth} value={from} onChange={(e) => setPicked(e.target.value)} />
            <span className="hint">{changed ? "Các tháng trước vẫn tính theo mức cũ. Đổi giữa tháng thì chọn tháng sau, phần chênh của tháng này gõ vào phụ cấp." : "Chọn nhầm tháng thì sửa ở đây."}</span>
          </label>
        ) : null}
        <label>Ghi chú<textarea rows={2} maxLength={500} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
        <p className="hint">Hồ sơ này không tạo tài khoản đăng nhập, việc đó Boss làm ở mục Nhân viên và quyền. Gắn tài khoản thì người này tự xem được công, phiếu lương và gửi đơn nghỉ.</p>
        <FormEnd busy={busy} error={error} onClose={onClose} />
      </form>
    </Modal>
  );
}
