import { useRef, useState, type CSSProperties } from "react";
import { flushSync } from "react-dom";
import { useSearchParams } from "react-router-dom";
import { Button, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { PrintBox, Signs } from "@/components/Print";
import { toast } from "@/components/toast";
import { DEPARTMENT, day, today, useData, useSend } from "../company";
import { LEAVE, WEEK, monthDays, nameOf, num, paidPart, plus, signOf, weekday, type Leave, type Mark } from "./types";

interface Person { id: string; full_name: string; department: string; position: string; start_on: string; left_on: string | null; workdays: string[]; paid_months: string[]; marks: Mark[]; waiting: { from_on: string; to_on: string; days: string; leave_kind: Leave }[] }
interface Sheet { start: string; end: string; people: Person[] }
interface Cell { person: Person; day: string }
type Choice = { worked: "0" | "0.5" | "1" | null; leave: Leave | null };

const CHOICES: [string, string, Choice][] = [
  ["X", "Đủ công", { worked: "1", leave: null }],
  ["½", "Nửa ngày, nửa còn lại không lương", { worked: "0.5", leave: "unpaid" }],
  ["½ P", "Nửa ngày, nửa còn lại nghỉ phép", { worked: "0.5", leave: "paid" }],
  ...(Object.entries(LEAVE) as [Leave, [string, string]][]).map(([k, [sign, name]]): [string, string, Choice] => [sign, name, { worked: "0", leave: k }]),
];
const kindOf = (m: Mark) => (Number(m.worked) === 1 ? "full" : Number(m.worked) === 0.5 ? "half" : m.leave ?? "");
const short = (iso: string) => iso.split("-").reverse().slice(0, 2).join("/");
const inJob = (p: Person, d: string) => p.start_on <= d && (!p.left_on || d <= p.left_on);
const works = (p: Person, d: string) => p.workdays.includes(d);
const asked = (p: Person, d: string) => p.waiting.find((w) => w.from_on <= d && d <= w.to_on && works(p, d));

export const Stamp = ({ mark }: { mark: Mark }) => <i className="stamp" data-kind={kindOf(mark)}>{signOf(mark)}</i>;

export function Timesheet() {
  const { can } = useAuth();
  const write = can("company:staff:write");
  const now = today();
  const thisWeek = plus(now, -weekday(now));
  const [params] = useSearchParams();
  const [start, setStart] = useState(() => { const from = params.get("tuan") ?? ""; return /^20\d\d-\d\d-\d\d$/.test(from) && !Number.isNaN(Date.parse(from)) ? plus(from, -weekday(from)) : thisWeek; });
  const days = WEEK.map((_, i) => plus(start, i));
  const sheet = useData<Sheet>(`/ops/company/attendance?start=${start}&end=${days[6]}`);
  const { busy, error, send } = useSend(sheet.reload);
  const menu = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<Cell | null>(null);
  const [note, setNote] = useState("");
  const [printing, setPrinting] = useState(false);
  const people = sheet.data?.people ?? [];
  const markOf = (c: Cell) => c.person.marks.find((m) => m.day === c.day);
  const locked = (c: Cell) => c.person.paid_months.includes(c.day.slice(0, 7));
  const blanks = people.flatMap((person) => days.filter((d) => d <= now && inJob(person, d) && works(person, d) && !person.marks.some((m) => m.day === d) && !asked(person, d) && !person.paid_months.includes(d.slice(0, 7))).map((d) => ({ employee_id: person.id, day: d, worked: "1", leave: null, note: null })));

  function open(cell: Cell, el: HTMLElement) {
    const box = el.getBoundingClientRect();
    flushSync(() => { setAt(cell); setNote(markOf(cell)?.note ?? ""); });
    const pop = menu.current!;
    pop.showPopover();
    pop.style.left = `${Math.max(8, Math.min(box.left + box.width / 2 - pop.offsetWidth / 2, innerWidth - pop.offsetWidth - 8))}px`;
    pop.style.top = `${Math.max(8, Math.min(box.bottom + 6, innerHeight - pop.offsetHeight - 8))}px`;
    pop.querySelector("button")?.focus();
  }
  function pick(c: Choice) {
    menu.current?.hidePopover();
    if (at) void send(() => api.put("/ops/company/attendance", { marks: [{ employee_id: at.person.id, day: at.day, ...c, note: c.worked === null ? null : note.trim() || null }] }));
  }

  return (
    <div className="hm">
      <div className="hm-top">
        <h1>{!sheet.data ? (sheet.error ? "Chưa tải được bảng công." : "Đang mở bảng công…") : !people.length ? "Tuần này chưa có nhân viên nào." : blanks.length ? `Còn ${blanks.length} ô chưa chấm${start === thisWeek ? " tới hôm nay" : ""}.` : start > now ? "Tuần này chưa tới." : "Tuần này đã chấm đủ."}</h1>
        {write && blanks.length ? <Button kind="primary" disabled={busy} onClick={() => void send(async () => { const r = await api.put<{ saved: number }>("/ops/company/attendance", { marks: blanks }); toast(`Đã điền ${r.saved} ngày công`); })}>Điền đủ công các ô trống</Button> : null}
      </div>
      <div className="bar">
        <div className="year" role="group" aria-label="Tuần">
          <button type="button" aria-label="Tuần trước" onClick={() => setStart(plus(start, -7))}>‹</button>
          <b>{short(start)} tới {day(days[6]!)}</b>
          <button type="button" aria-label="Tuần sau" disabled={start >= plus(thisWeek, 28)} onClick={() => setStart(plus(start, 7))}>›</button>
        </div>
        {start === thisWeek ? null : <Button onClick={() => setStart(thisWeek)}>Tuần này</Button>}
        <div className="spacer" />
        <Button onClick={() => setPrinting(true)}>In bảng công tháng {Number(days[3]!.slice(5, 7))}</Button>
      </div>
      <ErrorText>{sheet.error || error}</ErrorText>
      {!sheet.data ? (sheet.error ? null : <Empty>Đang tải…</Empty>) : !people.length ? <p className="card hm-none">Thêm hồ sơ nhân viên ở thẻ Hồ sơ trước, rồi quay lại chấm công.</p> : (
        <div className="card ts" role="table" aria-label="Bảng chấm công">
          <div className="ts-row ts-head" role="row">
            <span role="columnheader">Nhân viên</span>
            {days.map((d, i) => <span key={d} role="columnheader" className={d === now ? "now" : ""}>{WEEK[i]}<small>{short(d)}</small></span>)}
            <span role="columnheader">Công</span>
          </div>
          {people.map((p) => {
            const ask = p.waiting.find((w) => w.from_on <= days[6]! && w.to_on >= start);
            return (
              <div key={p.id} className="ts-row" role="row">
                <span role="rowheader"><b>{p.full_name}</b><small>{ask ? `Xin nghỉ ${num(ask.days)} ngày từ ${short(ask.from_on)}, chờ duyệt` : `${p.position}, ${DEPARTMENT[p.department]}`}</small></span>
                {days.map((d, i) => {
                  const cell = { person: p, day: d };
                  const m = markOf(cell);
                  const out = !inJob(p, d);
                  const wish = asked(p, d);
                  const say = `${p.full_name}, ${WEEK[i]} ${short(d)}: ${m ? nameOf(m) + (m.note ? `, ${m.note}` : "") : out ? "ngoài thời gian làm việc" : wish ? `xin ${LEAVE[wish.leave_kind][1].toLowerCase()}, chờ duyệt` : works(p, d) ? "chưa chấm" : "ngày nghỉ tuần"}${locked(cell) ? ". Tháng này đã trả lương nên không sửa được" : ""}`;
                  return (
                    <span key={d} role="cell" style={{ "--n": i } as CSSProperties}>
                      <button type="button" title={say} aria-label={say} className={`ts-cell${works(p, d) ? "" : " off"}${m?.note ? " noted" : ""}`} disabled={!write || out || locked(cell) || busy} onClick={(e) => open(cell, e.currentTarget)}>
                        {m ? <Stamp key={signOf(m)} mark={m} /> : wish ? <i className="stamp" data-kind="wish">{LEAVE[wish.leave_kind][0]}?</i> : null}
                      </button>
                    </span>
                  );
                })}
                <span role="cell" className="ts-sum">{num(p.marks.reduce((n, m) => n + paidPart(m), 0))}</span>
              </div>
            );
          })}
        </div>
      )}
      <ul className="ts-key">{CHOICES.map(([sign, name, c]) => <li key={sign}><Stamp mark={{ ...c, worked: c.worked!, day: "", note: null, from_request: false }} />{name}</li>)}</ul>
      <p className="hint">Nghỉ phép và nghỉ lễ vẫn tính đủ lương. Nghỉ ốm do bảo hiểm xã hội trả nên không cộng vào công. Đơn nghỉ được Boss duyệt thì tự vào bảng này. Tháng đã trả lương thì không sửa được.</p>
      <div ref={menu} className="ts-menu" {...{ popover: "auto" }}>
        {at ? <>
          <b>{at.person.full_name}, {WEEK[weekday(at.day)]} {short(at.day)}</b>
          {CHOICES.filter(([, , c]) => at.day <= now || c.worked === "0").map(([sign, name, c]) => <button key={sign} type="button" onClick={() => pick(c)}><Stamp mark={{ ...c, worked: c.worked!, day: "", note: null, from_request: false }} />{name}</button>)}
          <input aria-label="Ghi chú" placeholder="Ghi chú, gõ trước khi chọn" maxLength={200} value={note} onChange={(e) => setNote(e.target.value)} />
          {markOf(at) ? <button type="button" onClick={() => pick({ worked: null, leave: null })}><i className="stamp" />Xoá ô này</button> : null}
        </> : null}
      </div>
      {printing ? <MonthPrint period={days[3]!.slice(0, 7)} onClose={() => setPrinting(false)} /> : null}
    </div>
  );
}

function MonthPrint({ period, onClose }: { period: string; onClose: () => void }) {
  const days = monthDays(period);
  const { data, error } = useData<Sheet>(`/ops/company/attendance?start=${days[0]}&end=${days[days.length - 1]}`);
  return (
    <PrintBox wide name={`Bảng chấm công ${period}`} onClose={onClose}>
      <h1>Bảng chấm công</h1>
      <p className="sub">Tháng {Number(period.slice(5))} năm {period.slice(0, 4)}</p>
      <ErrorText>{error}</ErrorText>
      {data ? (
        <table className="book month-sheet">
          <thead><tr><th>Họ tên</th>{days.map((d) => <th key={d} className={weekday(d) === 6 ? "sun" : ""}>{Number(d.slice(8))}<small>{WEEK[weekday(d)]}</small></th>)}<th>Công hưởng lương</th></tr></thead>
          <tbody>{data.people.map((p) => (
            <tr key={p.id}><td>{p.full_name}</td>{days.map((d) => { const m = p.marks.find((x) => x.day === d); return <td key={d} className={weekday(d) === 6 ? "sun" : ""}>{m ? signOf(m) : ""}</td>; })}<td>{num(p.marks.reduce((n, m) => n + paidPart(m), 0))}</td></tr>
          ))}</tbody>
        </table>
      ) : null}
      <p className="sub left">{CHOICES.map(([sign, name]) => `${sign}: ${name.toLowerCase()}`).join("; ")}.</p>
      <Signs roles={["Người chấm công", "Người duyệt"]} />
    </PrintBox>
  );
}
