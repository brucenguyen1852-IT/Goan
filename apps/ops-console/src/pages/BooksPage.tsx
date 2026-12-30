import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { PrintBox, Signs } from "@/components/Print";
import { toast } from "@/components/toast";
import { message, vnd, when } from "@/lib";
import { FormEnd, Pick, day, today, useData, useSend } from "./company";

interface Totals { income: string; expense: string; profit: string; money: string }
interface Period { period: string; closed: boolean; closed_at: string | null; closed_by_name: string | null; snapshot: Totals | null; now: Totals; drift: boolean; is_next: boolean }
interface Tax { year: number; vat_method: "percent" | "deduction"; cit_method: "percent" | "income"; vat_percent: string; cit_percent: string; output_vat_rate: string; cit_rate: string; revenue_basis: "commission" | "fare"; confirmed: boolean; confirmed_at: string | null; confirmed_by_name: string | null }
interface Info { code: string; form: string; title: string; applies: boolean; reason: string | null; fund_id: string | null; fund_name: string | null }
interface Book { code: string; form: string; title: string; period: string; unit: string; columns: { key: string; label: string }[]; rows: { kind: string; no: string; date: string | null; text: string; cells: (string | null)[] }[]; signers: string[]; confirmed: boolean; notes: string[]; parts: { code: string; label: string; amount: string }[]; gap: string | null }

const pct = (v: string) => `${Number(v).toLocaleString("vi-VN")}%`;
const FIX: [RegExp, (period: string) => string][] = [[/chứng từ/, (p) => `/ledger?thang=${p}`], [/tiền về/, () => "/debts?xem=tai-xe"], [/phiếu lương/, (p) => `/payroll?thang=${p}`], [/sao kê/, () => "/funds"]];

const monthOf = (period: string, seen: string) => `${Number(period.slice(5))}${period.slice(0, 4) === seen.slice(0, 4) ? "" : `/${period.slice(0, 4)}`}`;

export function BooksPage() {
  const now = today();
  const [params] = useSearchParams();
  const [asked, setYear] = useState<number | null>(() => { const y = Number(params.get("nam")); return y >= 2024 && y <= Number(now.slice(0, 4)) ? y : null; });
  const start = useData<Period[]>("/ops/company/periods");
  const first = Number(start.data?.[0]?.period.slice(0, 4) ?? 0);
  const found = asked ?? first;
  const other = useData<Period[]>(asked && asked !== first ? `/ops/company/periods?year=${asked}` : null);
  const months = found === first ? start : other;
  const year = found || Number(now.slice(0, 4));
  const tax = useData<Tax>(found ? `/ops/company/tax-years/${year}` : null);
  const books = useData<Info[]>(found ? `/ops/company/books?year=${year}` : null);
  const [picked, setPicked] = useState("");
  const [setting, setSetting] = useState(false);
  const rows = months.data ?? [];
  const next = start.data?.find((m) => m.is_next);
  const last = [...rows].reverse().find((m) => m.closed);
  const open = rows.find((m) => m.period === picked) ?? rows.find((m) => m.is_next) ?? last ?? rows[rows.length - 1];
  return (
    <>
      <Head note={!months.data ? (months.error ? "Chưa tải được sổ" : "Đang mở sổ…") : next ? `Tháng ${monthOf(next.period, `${year}`)} chưa khoá sổ` : last ? `Sổ năm ${year} đã khoá hết tới tháng ${Number(last.period.slice(5))}` : `Năm ${year} chưa có tháng nào để khoá`} />
      <ErrorText>{months.error || tax.error || books.error}</ErrorText>
      <Card title="Khoá sổ theo tháng" action={
        <div className="year" role="group" aria-label="Năm">
          <button type="button" aria-label="Năm trước" disabled={year <= 2024} onClick={() => { setYear(year - 1); setPicked(""); }}>‹</button>
          <b>{year}</b>
          <button type="button" aria-label="Năm sau" disabled={year >= Number(now.slice(0, 4))} onClick={() => { setYear(year + 1); setPicked(""); }}>›</button>
        </div>
      }>
      <ol className="strip">
        {Array.from({ length: 12 }, (_, i) => {
          const m = rows[i];
          return (
            <li key={i}>
              <button type="button" disabled={!m} aria-pressed={!!m && m.period === open?.period} onClick={() => m && setPicked(m.period)}>
                <b>Tháng {i + 1}</b>
                <small className={m?.drift ? "bad" : m && !m.closed && m.period !== now.slice(0, 7) ? "wait" : ""}>{!m ? "Chưa tới" : m.drift ? "Lệch số" : m.closed ? "Đã khoá" : m.period === now.slice(0, 7) ? "Đang chạy" : "Chưa khoá"}</small>
              </button>
            </li>
          );
        })}
      </ol>
      </Card>
      <div className="grid-2">
        <div className="col">
          {open ? <Month key={open.period} period={open.period} next={next?.period} onChange={() => { setYear(year); void start.reload(); void other.reload(); }} /> : null}
        </div>
        {tax.data ? <TaxCard tax={tax.data} onEdit={() => setSetting(true)} /> : null}
      </div>
      {books.data ? <Books rows={books.data} year={year} /> : null}
      {setting && tax.data ? <TaxForm tax={tax.data} onClose={() => setSetting(false)} onDone={() => { setSetting(false); toast("Đã lưu cách tính thuế"); void tax.reload(); void books.reload(); void start.reload(); void other.reload(); }} /> : null}
    </>
  );
}

function Month({ period, next, onChange }: { period: string; next?: string; onChange: () => void }) {
  const { can } = useAuth();
  const ask = useAsk();
  const { data: m, error, reload } = useData<Period & { warnings: string[] }>(`/ops/company/periods/${period}`);
  const { busy, error: failed, send } = useSend(() => { onChange(); return reload(); });
  const n = Number(period.slice(5));
  const running = period === today().slice(0, 7);
  const early = !!next && period > next;
  if (!m) return <ErrorText>{error}</ErrorText>;
  async function shut() {
    const ok = await ask({ title: `Khoá sổ tháng ${n}?`, body: <><p>Khoá rồi thì không ghi thêm, không huỷ được phiếu nào của tháng này. Sai sót sau đó sửa bằng phiếu điều chỉnh ghi vào ngày sửa.</p>{m!.warnings.length ? <><p>Vẫn còn việc dở:</p><ul>{m!.warnings.map((w) => <li key={w}>{w}</li>)}</ul></> : null}</>, confirm: m!.warnings.length ? "Vẫn khoá sổ" : "Khoá sổ" });
    if (ok !== null) await send(async () => { await api.post(`/ops/company/periods/${period}/close`); toast(`Đã khoá sổ tháng ${n}`); });
  }
  async function reopen() {
    const reason = await ask({ title: `Mở lại sổ tháng ${n}?`, body: "Lý do được lưu lại. Sổ đã in hoặc đã nộp có thể không còn khớp.", confirm: "Mở lại", danger: true, field: { label: "Vì sao", min: 5 } });
    if (reason) await send(async () => { await api.post(`/ops/company/periods/${period}/reopen`, { reason }); toast(`Đã mở lại sổ tháng ${n}`); });
  }
  const t = m.closed && m.snapshot ? m.snapshot : m.now;
  return (
    <>
    <ErrorText>{failed}</ErrorText>
    <Card title={`Tháng ${n} năm ${period.slice(0, 4)}`} action={
      <div className="actions mid">
        {!m.closed && !running && early ? <span className="muted">Khoá tháng {monthOf(next, period)} trước</span> : null}
        {running && !m.closed ? <span className="muted">Hết tháng mới khoá sổ được</span> : null}
        {m.closed ? <Badge kind="ok">Đã khoá</Badge> : running ? <Badge>Đang chạy</Badge> : <Badge kind="warn">Chưa khoá</Badge>}
        {m.closed ? (can("company:period:reopen") ? <Button disabled={busy} onClick={() => void reopen()}>Mở lại</Button> : null)
          : !running && can("company:ledger:write") ? <Button kind="primary" disabled={busy || early} onClick={() => void shut()}>Khoá sổ tháng {n}</Button> : null}
      </div>
    }>
      <div className="stat-row">
        <div className="stat"><span className="stat-label">Thu</span><span className="stat-value">{vnd(t.income)}</span></div>
        <div className="stat"><span className="stat-label">Chi</span><span className="stat-value">{vnd(t.expense)}</span></div>
        <div className="stat"><span className="stat-label">{Number(t.profit) < 0 ? "Lỗ" : "Lãi"} trước thuế</span><span className={Number(t.profit) < 0 ? "stat-value bad" : "stat-value"}>{vnd(Math.abs(Number(t.profit)))}</span></div>
        <div className="stat"><span className="stat-label">Tiền trong các quỹ</span><span className="stat-value">{vnd(t.money)}</span></div>
      </div>
      {m.drift ? <p className="error">Số bây giờ khác số lúc khoá: lãi lúc khoá {vnd(m.snapshot?.profit)}, bây giờ {vnd(m.now.profit)}. Có chuyến hoặc khoản cũ vừa đổi, xem Nhật ký rồi báo kế toán.</p> : null}
      {!m.closed && m.warnings.length ? (
        <ul className="rows">{m.warnings.map((w) => { const to = FIX.find(([r]) => r.test(w))?.[1](period); const body = <><i className="tick" aria-hidden="true" /><span>{w}</span></>; return <li key={w}>{to ? <Link to={to}>{body}</Link> : <div>{body}</div>}</li>; })}</ul>
      ) : !m.closed ? <ul className="rows"><li><div><i className="tick on" aria-hidden="true" /><span>Không còn việc nào dở</span></div></li></ul> : null}
      {m.closed ? <p className="foot">{m.closed_by_name ? `${m.closed_by_name} khoá lúc ${when(m.closed_at)}.` : "Khoá theo tháng sau, tháng này không ai bấm khoá riêng."}</p> : null}
    </Card>
    </>
  );
}

function TaxCard({ tax: t, onEdit }: { tax: Tax; onEdit: () => void }) {
  const { can } = useAuth();
  return (
    <Card title={`Cách tính thuế năm ${t.year}`} action={can("company:ledger:write") ? <Button kind={t.confirmed ? "default" : "primary"} onClick={onEdit}>{t.confirmed ? "Sửa" : "Kế toán đã trả lời"}</Button> : null}>
      {t.confirmed ? null : <p className="notice"><b>Chưa hỏi kế toán</b>Đang dùng số mặc định, sổ in ra chỉ để xem trước.</p>}
      <ul className="rows">
        <li><div><span>Thuế GTGT</span><b>{t.vat_method === "percent" ? `${pct(t.vat_percent)} trên doanh thu` : `Khấu trừ, đầu ra ${pct(t.output_vat_rate)}`}</b></div></li>
        <li><div><span>Thuế TNDN</span><b>{t.cit_method === "percent" ? `${pct(t.cit_percent)} trên doanh thu` : `${pct(t.cit_rate)} trên lãi`}</b></div></li>
        <li><div><span>Doanh thu là</span><b>{t.revenue_basis === "commission" ? "Phần hoa hồng GoAn giữ" : "Cả cước khách trả"}</b></div></li>
        {t.confirmed ? <li><div><span>Chốt lúc {when(t.confirmed_at)}</span><b>{t.confirmed_by_name}</b></div></li> : null}
      </ul>
    </Card>
  );
}

function TaxForm({ tax, onClose, onDone }: { tax: Tax; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState(() => ({ vat_method: tax.vat_method, cit_method: tax.cit_method, revenue_basis: tax.revenue_basis, vat_percent: String(Number(tax.vat_percent)), cit_percent: String(Number(tax.cit_percent)), output_vat_rate: String(Number(tax.output_vat_rate)), cit_rate: String(Number(tax.cit_rate)) }));
  const { busy, error, send } = useSend(onDone);
  const rate = (label: string, k: "vat_percent" | "cit_percent" | "output_vat_rate" | "cit_rate") => <label>{label}<input type="number" required min={0} max={100} step={0.1} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>;
  return (
    <Modal title={`Cách tính thuế năm ${tax.year}`} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(() => api.put(`/ops/company/tax-years/${tax.year}`, f)); }}>
        <p className="muted">Hỏi kế toán rồi mới điền. Đổi mục này là đổi cả bộ sổ phải giữ.</p>
        <div className="form-2">
          <Pick label="Thuế GTGT" value={f.vat_method} options={{ percent: "Tỷ lệ trên doanh thu", deduction: "Khấu trừ" }} onChange={(v) => setF({ ...f, vat_method: v as Tax["vat_method"] })} />
          {f.vat_method === "percent" ? rate("Tỷ lệ thuế GTGT, %", "vat_percent") : rate("Thuế suất đầu ra, %", "output_vat_rate")}
          <Pick label="Thuế thu nhập doanh nghiệp" value={f.cit_method} options={{ income: "Trên lãi", percent: "Tỷ lệ trên doanh thu" }} onChange={(v) => setF({ ...f, cit_method: v as Tax["cit_method"] })} />
          {f.cit_method === "percent" ? rate("Tỷ lệ thuế TNDN, %", "cit_percent") : rate("Thuế suất TNDN, %", "cit_rate")}
        </div>
        <Pick label="Doanh thu của GoAn tính theo" value={f.revenue_basis} options={{ commission: "Phần hoa hồng GoAn giữ", fare: "Cả cước khách trả" }} onChange={(v) => setF({ ...f, revenue_basis: v as Tax["revenue_basis"] })} />
        <FormEnd busy={busy} error={error} onClose={onClose} save="Lưu, kế toán đã chốt" />
      </form>
    </Modal>
  );
}

function Books({ rows, year }: { rows: Info[]; year: number }) {
  const [month, setMonth] = useState("");
  const [view, setView] = useState<Info | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const keep = rows.filter((b) => b.applies);
  const not = rows.filter((b) => !b.applies);
  const last = year < Number(today().slice(0, 4)) ? 12 : Number(today().slice(5, 7));
  const query = (b: Info) => `?year=${year}${month && b.code[0] !== "b" ? `&month=${month}` : ""}${b.fund_id ? `&fund_id=${b.fund_id}` : ""}`;
  const keyOf = (b: Info) => b.code + (b.fund_id ?? "");
  async function save(b: Info) {
    setBusy(keyOf(b));
    setError("");
    try {
      const url = URL.createObjectURL(await api.blob(`/ops/company/books/${b.code}.xlsx${query(b)}`));
      const a = document.createElement("a");
      a.href = url;
      a.download = `${b.code.toUpperCase()}${b.fund_name ? ` ${b.fund_name}` : ""} ${month && b.code[0] !== "b" ? `tháng ${month} ` : ""}${year}.xlsx`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy("");
    }
  }
  return (
    <Card title="Sổ và báo cáo theo Thông tư 58" action={
        <select aria-label="Sổ của" value={month} onChange={(e) => setMonth(e.target.value)}>
          <option value="">Cả năm {year}</option>
          {Array.from({ length: last }, (_, i) => <option key={i} value={i + 1}>Tháng {i + 1}</option>)}
        </select>
      }>
      <ErrorText>{error}</ErrorText>
      <div className="table-wrap stack"><table>
        <thead><tr><th>Sổ</th><th>Mẫu</th><th>Kỳ</th><th /></tr></thead>
        <tbody>
          {keep.map((b) => (
            <tr key={keyOf(b)}>
              <td><b>{b.title}{b.fund_name ? `, ${b.fund_name}` : ""}</b></td>
              <td className="nowrap" data-l="Mẫu">{b.form}</td>
              <td data-l="Kỳ">{b.code[0] === "b" ? `Luôn lập cho cả năm ${year}` : month ? `Tháng ${month} năm ${year}` : `Cả năm ${year}`}</td>
              <td><div className="actions one-line"><Button onClick={() => setView(b)}>Xem và in</Button><Button disabled={busy === keyOf(b)} onClick={() => void save(b)}>Excel</Button></div></td>
            </tr>
          ))}
        </tbody>
      </table></div>
      {not.length ? (
        <details className="skipped">
          <summary>{not.length} sổ không cần giữ năm nay</summary>
          <ul>{not.map((b) => <li key={keyOf(b)}><b>{b.title}</b> <span className="muted">{b.form}{b.reason ? `. ${b.reason}` : ""}</span></li>)}</ul>
        </details>
      ) : null}
      {view ? <BookPrint info={view} path={`/ops/company/books/${view.code}${query(view)}`} onClose={() => setView(null)} /> : null}
    </Card>
  );
}

function BookPrint({ info, path, onClose }: { info: Info; path: string; onClose: () => void }) {
  const { data: b, error } = useData<Book>(path);
  const report = info.code[0] === "b";
  return (
    <PrintBox name={`${info.form} ${info.title}`} onClose={onClose}>
      <p className="form-no"><b>{info.form}</b><br />(Kèm theo Thông tư số 58/2026/TT-BTC)</p>
      {!b ? (error ? <ErrorText>{error}</ErrorText> : <Empty>Đang lập sổ…</Empty>) : (
        <>
          <h1>{b.title}</h1>
          <p className="sub">{b.period}<br />Đơn vị tính: {b.unit}</p>
          {b.confirmed ? null : <p className="void">Bản xem trước: cách tính thuế năm này chưa hỏi kế toán</p>}
          <table className={report ? "book report" : "book"}>
            <thead><tr>{report ? <th>Chỉ tiêu</th> : <><th>Số hiệu</th><th>Ngày</th><th>Diễn giải</th></>}{report ? <th>Mã số</th> : null}{b.columns.map((c) => <th key={c.key}>{c.label}</th>)}</tr></thead>
            <tbody>
              {b.rows.map((r, i) => (
                <tr key={i} className={r.kind === "entry" ? "" : "strong"}>
                  {report ? <><td>{r.text}</td><td>{r.no}</td></> : <><td className="nowrap">{r.no}</td><td className="nowrap">{day(r.date)}</td><td>{r.text}</td></>}
                  {b.columns.map((c, k) => <td key={c.key}>{r.cells[k] == null ? "" : Math.round(Number(r.cells[k])).toLocaleString("vi-VN")}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
          {!report && !b.rows.some((r) => r.kind === "entry") ? <p className="sub">Kỳ này không phát sinh.</p> : null}
          {b.gap && Number(b.gap) ? <p className="void">Tổng tài sản và tổng nguồn vốn lệch {vnd(b.gap)}. Báo kế toán trước khi dùng bản này.</p> : null}
          {b.notes.map((n) => <p key={n} className="sub left">{n}</p>)}
          <Signs roles={b.signers} />
          {b.parts.length ? (
            <div className="screen-only">
              <h2>Các con số gồm những gì</h2>
              <table><tbody>{b.parts.map((p, i) => <tr key={i}><td>{p.label}</td><td>Mã {p.code}</td><td>{vnd(p.amount)}</td></tr>)}</tbody></table>
            </div>
          ) : null}
        </>
      )}
    </PrintBox>
  );
}
