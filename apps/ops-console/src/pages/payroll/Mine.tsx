import { useState } from "react";
import { Button, Empty, ErrorText } from "@goan/ui";
import { Modal } from "@/components/Ask";
import { vnd } from "@/lib";
import { DEPARTMENT, MonthPick, day, today, useData } from "../company";
import { Requests } from "../RequestsPage";
import { SlipPrint } from "./Payroll";
import { Receipt } from "./Receipt";
import { Stamp } from "./Timesheet";
import { CONTRACT, WEEK, monthDays, nameOf, num, weekday, type Mark, type Payslip } from "./types";

interface Me { linked: boolean; full_name: string | null; position: string | null; department: string | null; contract_type: string | null; start_on: string | null; contract_ends_on: string | null; leave_total: string | null; leave_used: string | null; leave_left: string | null; marks: Mark[]; paid_days: string | null; standard_days: string | null; payslips: Payslip[] }
const VIEWS = { cong: "Công", luong: "Phiếu lương", don: "Đề xuất" };

export function Mine({ onClose }: { onClose: () => void }) {
  const [view, setView] = useState<keyof typeof VIEWS>("cong");
  const [period, setPeriod] = useState(today().slice(0, 7));
  const [open, setOpen] = useState<string | null>(null);
  const [printing, setPrinting] = useState<Payslip | null>(null);
  const { data: me, error } = useData<Me>(`/ops/company/me?period=${period}`);
  const work = me?.position ? `${me.position}, ${DEPARTMENT[me.department ?? ""] ?? ""}` : "";
  if (printing) return <SlipPrint slip={printing} work={work} onClose={() => setPrinting(null)} />;
  const days = monthDays(period);
  return (
    <Modal wide title="Hồ sơ của tôi" onClose={onClose}>
      <div className="segmented fit" role="group" aria-label="Xem">
        {(Object.keys(VIEWS) as (keyof typeof VIEWS)[]).map((k) => <button key={k} type="button" aria-pressed={view === k} onClick={() => setView(k)}>{VIEWS[k]}</button>)}
      </div>
      {view === "don" ? <Requests mine /> : !me ? (error ? <ErrorText>{error}</ErrorText> : <Empty>Đang tải…</Empty>) : !me.linked ? (
        <p>Tài khoản này chưa gắn với hồ sơ nhân viên nào. Nhờ kế toán hoặc Boss mở hồ sơ của bạn và chọn đúng tài khoản Console.</p>
      ) : view === "cong" ? (
        <>
          <div className="bar"><p className="muted">{work}. {CONTRACT[me.contract_type as keyof typeof CONTRACT]}, từ {day(me.start_on)}{me.contract_ends_on ? ` tới ${day(me.contract_ends_on)}` : ""}.</p><div className="spacer" /><MonthPick value={period} onChange={setPeriod} /></div>
          <div className="stat-row" style={{ margin: "4px 0 16px" }}>
            <div className="stat"><span className="stat-label">Công hưởng lương</span><span className="stat-value">{num(me.paid_days ?? 0)} trên {num(me.standard_days ?? 0)}</span></div>
            <div className="stat"><span className="stat-label">Phép còn lại năm {period.slice(0, 4)}</span><span className="stat-value">{num(me.leave_left ?? 0)} trên {num(me.leave_total ?? 0)} ngày</span></div>
          </div>
          <ol className="me-cal">
            {WEEK.map((w) => <li key={w} className="wd">{w}</li>)}
            {days.map((d) => { const m = me.marks.find((x) => x.day === d); return <li key={d} style={d === days[0] ? { gridColumnStart: weekday(d) + 1 } : undefined} title={m ? nameOf(m) + (m.note ? `, ${m.note}` : "") : undefined}><span>{Number(d.slice(8))}</span>{m ? <Stamp mark={m} /> : null}</li>; })}
          </ol>
        </>
      ) : !me.payslips.length ? <Empty>Chưa có phiếu lương nào đã trả.</Empty> : (
        <ul className="me-slips">
          {me.payslips.map((s) => (
            <li key={s.id}>
              <button type="button" aria-expanded={open === s.id} onClick={() => setOpen(open === s.id ? null : s.id)}><b>Tháng {Number(s.period.slice(5))}/{s.period.slice(0, 4)}</b><small>Đã trả {day(s.paid_on)}</small><strong>{vnd(s.net)}</strong></button>
              {open === s.id ? <div><Receipt slip={s} /><Button onClick={() => setPrinting(s)}>In phiếu</Button></div> : null}
            </li>
          ))}
        </ul>
      )}
    </Modal>
  );
}
