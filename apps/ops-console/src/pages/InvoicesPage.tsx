import { useEffect, useRef, useState, type InputHTMLAttributes } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { ApiError, api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { inWords } from "@/components/Print";
import { toast } from "@/components/toast";
import { message, vnd, when } from "@/lib";
import { FormEnd, Money, MonthPick, Pick, day, orNull, today, useData, useOnceKey, useSend } from "./company";

type State = "draft" | "sending" | "issued" | "failed" | "unsure" | "adjusted" | "replaced";
interface Item { name: string; unit: string; quantity: string; price: string; vat_rate: string | null }
interface Invoice {
  id: string; version: string; state: State; kind: "original" | "adjust" | "replace"; increase: boolean | null; original_id: string | null; original_no: string | null; text: string | null;
  buyer_name: string | null; buyer_company: string | null; buyer_tax_code: string | null; buyer_address: string | null; buyer_email: string | null; buyer_phone: string | null;
  lines: Item[]; amount: string; vat_amount: string; total: string; paid: boolean; note: string | null; bill_id: string | null;
  agreement_name: string | null; agreement_on: string | null; template_code: string | null; series: string | null; invoice_no: string | null; reservation_code: string | null;
  issued_at: string | null; sent_at: string | null; error: string | null; can_edit: boolean; settled_at: string | null; settled_by_name: string | null; settled_reason: string | null; created_at: string; created_by_name: string | null; sent_by_name: string | null;
  corrections: { id: string; kind: "adjust" | "replace"; invoice_no: string | null; state: State }[];
}
interface Listing { items: Invoice[]; total: number; counts: Partial<Record<State, number>> }
export type Seed = Partial<Record<"buyer_name" | "buyer_company" | "buyer_tax_code" | "buyer_address" | "buyer_email" | "buyer_phone" | "note", string | null>> & { line: string; total: string };
interface Status { on: boolean; provider: string; template: string | null; series: string | null; form: "1" | "2"; missing: string[] }
interface Bill { id: string; counterparty: string; tax_code: string | null; description: string; amount: string; left: string; vat_rate: string | null }

const BADGE: Record<State, [string, "ok" | "warn" | "bad" | "muted"]> = {
  draft: ["Nháp", "muted"],
  sending: ["Đang gửi", "warn"],
  issued: ["Đã phát hành", "ok"],
  failed: ["Bị từ chối", "bad"],
  unsure: ["Chưa rõ kết quả", "warn"],
  adjusted: ["Đã điều chỉnh", "muted"],
  replaced: ["Đã bị thay thế", "muted"],
};
const VIEWS: Record<string, string> = { "": "Tất cả", draft: "Nháp", unsure: "Chưa rõ", issued: "Đã xuất" };
const PAGE = 50;
const buyerOf = (v: Invoice) => v.buyer_company || v.buyer_name || "Bán cho người tiêu dùng";
const newKey = (v: Invoice) => `${v.id}-${Date.now()}`;
const sendIt = (v: Invoice) => api.post<Invoice>(`/ops/company/invoices/${v.id}/send`, { seen: v.version }, newKey(v));
const open = (v: Invoice) => v.state === "draft" || v.state === "failed";
const lost = (v: Invoice) => v.state === "failed" && !v.can_edit;
const settleable = (v: Invoice) => v.state === "unsure" || lost(v) || Boolean(v.invoice_no && v.settled_at);
const badgeOf = (v: Invoice) => (lost(v) ? (["Chưa phát hành", "warn"] as const) : BADGE[v.state]);
const nameOf = (v: Invoice) => (v.kind === "adjust" ? `Điều chỉnh ${v.increase ? "tăng" : "giảm"} hoá đơn ${v.original_no}` : v.kind === "replace" ? `Thay thế hoá đơn ${v.original_no}` : v.lines[0]?.name ?? "");

export function InvoicesPage() {
  const { can } = useAuth();
  const ask = useAsk();
  const [params, setParams] = useSearchParams();
  const seed = (useLocation().state as { seed?: Seed } | null)?.seed;
  const navigate = useNavigate();
  const view = params.get("xem") ?? "";
  const from = params.get("khoan");
  const write = can("company:ledger:write");
  const boss = can("company:invoice:settle");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const status = useData<Status>("/ops/company/invoices/status");
  const { data, error, reload } = useData<Listing>(`/ops/company/invoices?limit=${PAGE}&offset=${page * PAGE}${view ? `&state=${view}` : ""}${q.trim() ? `&q=${encodeURIComponent(q.trim())}` : ""}`);
  const bills = useData<Bill[]>(from ? "/ops/company/bills" : null);
  const bill = bills.data?.find((b) => b.id === from);
  const { busy, error: failed, send } = useSend(reload);
  const [box, setBox] = useState<{ way: "form" | "send" | "fix" | "see" | "settle"; v: Invoice | null } | { way: "month" } | null>(null);
  const [batch, setBatch] = useState("");
  const close = () => { setBox(null); if (seed) navigate("/invoices", { replace: true }); else if (from) setParams({}); void reload(); };
  const ready = status.data?.on && !status.data.missing.length;
  const sending = data?.items.some((v) => v.state === "sending");
  const here = useRef(true);
  useEffect(() => { here.current = true; return () => { here.current = false; }; }, []);
  useEffect(() => {
    if (!sending) return;
    const timer = setInterval(() => void reload(), 5000);
    return () => clearInterval(timer);
  }, [sending, reload]);
  const drafts = (data?.items ?? []).filter((v) => v.state === "draft");

  const waiting = (k: string) => (k === "draft" ? (data?.counts.draft ?? 0) + (data?.counts.failed ?? 0) : k === "unsure" ? data?.counts.unsure ?? 0 : 0);

  async function sendAll() {
    const sum = drafts.reduce((n, v) => n + Number(v.total), 0);
    if ((await ask({ title: `Gửi ${drafts.length} hoá đơn nháp đang hiện?`, body: `Tổng ${vnd(sum)}. Gửi rồi thì theo luật không huỷ được, sai chỉ có thể điều chỉnh hoặc thay thế.`, confirm: `Gửi ${drafts.length} hoá đơn` })) === null) return;
    let sent = 0;
    try {
      for (const v of drafts) {
        if (!here.current) return;
        setBatch(`Đang gửi ${sent + 1} trên ${drafts.length}…`);
        const stop = (why: string) => new Error(`${sent ? `Đã phát hành ${sent} hoá đơn, dừng` : "Dừng"} ở hoá đơn của ${buyerOf(v)}. ${why}`);
        const r = await sendIt(v).catch((e) => { throw stop(message(e)); });
        if (r.state !== "issued") throw stop(r.error ?? `${BADGE[r.state][0]}, xem lại rồi gửi tiếp`);
        sent += 1;
      }
      toast(`Đã phát hành ${sent} hoá đơn`);
    } finally {
      setBatch("");
      void reload();
    }
  }

  async function pdf(v: Invoice) {
    const url = URL.createObjectURL(await api.blob(`/ops/company/invoices/${v.id}/pdf`));
    window.open(url, "_blank", "noopener");
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  }

  return (
    <>
      <Head note={data ? [waiting("draft") ? `${waiting("draft")} hoá đơn chưa phát hành` : "Không có hoá đơn nào chờ gửi", waiting("unsure") ? `${waiting("unsure")} chưa rõ kết quả` : ""].filter(Boolean).join(", ") : error ? "Chưa tải được hoá đơn" : "Đang tải…"}>
        {write ? <><Button onClick={() => setBox({ way: "month" })}>Lập từ hoa hồng tháng</Button><Button kind="primary" onClick={() => setBox({ way: "form", v: null })}><Icon name="plus" />Lập hoá đơn</Button></> : null}
      </Head>
      {status.data && !ready ? (
        <div className="card unsure">
          <b>{status.data.on ? "Chưa gửi được hoá đơn" : "Chưa nối S-Invoice, mới soạn nháp được"}</b>
          <ul className="why">{status.data.missing.map((m) => <li key={m}>Thiếu {m}</li>)}</ul>
          {status.data.on ? null : <p>Có mã số thuế, gói hoá đơn và chữ ký số rồi thì chạy <code>deploy/set-einvoice.sh</code> trên máy chủ, làm một lần.</p>}
          {status.data.missing.some((m) => m.includes("cách tính thuế năm")) ? <p><Link to={`/books?nam=${today().slice(0, 4)}`}>Mở Sổ sách để chốt cách tính thuế năm nay</Link></p> : null}
        </div>
      ) : null}
      <ErrorText>{error || failed || status.error || bills.error}</ErrorText>
      <Card>
      <div className="tools">
        <div className="segmented" role="group" aria-label="Lọc hoá đơn">
          {Object.entries(VIEWS).map(([k, label]) => <button key={k} type="button" aria-pressed={view === k} onClick={() => { setPage(0); setParams(k ? { xem: k } : {}); }}>{label}{waiting(k) ? ` ${waiting(k)}` : ""}</button>)}
        </div>
        {write && ready && view === "draft" && drafts.length > 1 ? <Button disabled={busy} onClick={() => void send(sendAll)}>{batch || `Gửi ${drafts.length} hoá đơn nháp đang hiện`}</Button> : null}
        <div className="spacer" />
        <input type="search" aria-label="Tìm hoá đơn" placeholder="Tên, mã số thuế, số hoá đơn" value={q} onChange={(e) => { setPage(0); setQ(e.target.value); }} />
      </div>
      {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !data.items.length ? (
        <Empty>{q ? "Không tìm thấy hoá đơn nào." : view === "unsure" ? "Không có hoá đơn nào chưa rõ kết quả." : "Chưa có hoá đơn nào ở đây."} Bán dịch vụ thì lập hoá đơn, xem lại một lượt rồi mới gửi.</Empty>
      ) : (
        <div className="table-wrap stack"><table>
          <thead><tr><th>Người mua</th><th>Nội dung</th><th>Số hoá đơn</th><th>Trạng thái</th><th className="num">Tổng tiền</th><th /></tr></thead>
          <tbody>
            {data.items.map((v) => (
              <tr key={v.id} className={v.state === "replaced" ? "dim" : ""}>
                <td><b>{buyerOf(v)}</b><div className="small muted">{v.buyer_tax_code ? `Mã số thuế ${v.buyer_tax_code}` : v.buyer_company || v.buyer_name ? "Cá nhân" : ""}</div></td>
                <td className="wrap">{nameOf(v)}<div className="small muted">{v.issued_at ? `Phát hành ${when(v.issued_at)}` : `Lập ${when(v.created_at)}`}{v.error ? <span className="bad-text">{`. ${v.error}`}</span> : null}</div></td>
                <td className="nowrap" data-l="Số hoá đơn">{v.invoice_no ?? <span className="muted">Chưa có</span>}</td>
                <td data-l="Trạng thái"><Badge kind={badgeOf(v)[1]}>{badgeOf(v)[0]}</Badge></td>
                <td className="num nowrap" data-l="Tổng tiền"><b>{v.kind === "adjust" && !v.increase ? "−" : ""}{vnd(v.total)}</b>{Number(v.vat_amount) ? <div className="small muted">Thuế {vnd(v.vat_amount)}</div> : null}</td>
                <td><div className="actions one-line">
                  {write && open(v) ? <><Button kind="primary" disabled={busy || !ready} onClick={() => setBox({ way: "send", v })}>{v.state === "failed" ? "Gửi lại" : "Xem và gửi"}</Button>{v.can_edit ? <Button onClick={() => setBox({ way: "form", v })}>Sửa</Button> : null}</> : null}
                  {write && v.state === "unsure" ? <Button kind="primary" disabled={busy} onClick={() => void send(async () => { const r = await api.post<Invoice>(`/ops/company/invoices/${v.id}/check`, {}); toast(r.state === "issued" ? `Đã phát hành, số ${r.invoice_no}` : r.state === "failed" ? "Chưa có hoá đơn nào được lập, gửi lại được" : "Bên hoá đơn chưa trả lời rõ, lát nữa hỏi lại"); })}>Kiểm tra</Button> : null}
                  {v.invoice_no ? <Button disabled={busy} onClick={() => void send(() => pdf(v))}>Mở PDF</Button> : null}
                  <Button onClick={() => setBox({ way: "see", v })}>Chi tiết</Button>
                </div></td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
      {data && data.total > PAGE ? <div className="pager"><Button disabled={!page} onClick={() => setPage(page - 1)}>Trang trước</Button><span className="muted">{page * PAGE + 1} tới {page * PAGE + data.items.length}, trong {data.total} hoá đơn</span><Button disabled={(page + 1) * PAGE >= data.total} onClick={() => setPage(page + 1)}>Trang sau</Button></div> : null}
      </Card>
      {from && bill && !box ? <InvoiceForm key={bill.id} bill={bill} old={null} form={status.data?.form ?? "2"} onClose={close} onDone={close} /> : null}
      {seed && write && status.data && !box ? <InvoiceForm seed={seed} old={null} form={status.data.form} onClose={close} onDone={close} /> : null}
      {box?.way === "form" ? <InvoiceForm old={box.v} form={status.data?.form ?? "2"} onClose={() => setBox(null)} onDone={close} /> : null}
      {box?.way === "month" ? <FromMonth onClose={() => setBox(null)} onDone={(text) => { toast(text); setParams({ xem: "draft" }); close(); }} /> : null}
      {box && "v" in box && box.v && box.way === "send" ? <SendBox v={box.v} onClose={close} onDone={close} onChange={reload} /> : null}
      {box && "v" in box && box.v && box.way === "see" ? <SeeBox v={box.v} write={write} onSettle={boss && settleable(box.v) ? () => setBox({ way: "settle", v: box.v }) : undefined} onFix={() => setBox({ way: "fix", v: box.v })} onDrop={close} onClose={() => setBox(null)} /> : null}
      {box && "v" in box && box.v && box.way === "settle" ? <SettleBox v={box.v} onClose={close} onDone={close} /> : null}
      {box && "v" in box && box.v && box.way === "fix" ? <FixBox v={box.v} form={status.data?.form ?? "2"} onClose={() => setBox(null)} onDone={() => { setParams({ xem: "draft" }); close(); }} /> : null}
    </>
  );
}

const blank = (form: string): Item => ({ name: "", unit: "lần", quantity: "1", price: "", vat_rate: form === "1" ? "8" : null });
const lineSum = (l: Item) => Math.round(Number(l.quantity || 0) * Number(l.price || 0));

function Lines({ lines, form, onChange }: { lines: Item[]; form: string; onChange: (l: Item[]) => void }) {
  const set = (i: number, part: Partial<Item>) => onChange(lines.map((l, n) => (n === i ? { ...l, ...part } : l)));
  const sum = lines.reduce((n, l) => n + lineSum(l), 0);
  const vat = [...new Set(lines.map((l) => l.vat_rate))].reduce((n, r) => n + Math.round((lines.filter((l) => l.vat_rate === r).reduce((s, l) => s + lineSum(l), 0) * Number(r ?? 0)) / 100), 0);
  return (
    <fieldset className="inv-lines">
      <legend>Hàng hoá, dịch vụ</legend>
      {lines.map((l, i) => (
        <div key={i} className="inv-line">
          <label className="long">Tên<input required maxLength={500} value={l.name} onChange={(e) => set(i, { name: e.target.value })} /></label>
          <label>Đơn vị<input required maxLength={50} value={l.unit} onChange={(e) => set(i, { unit: e.target.value })} /></label>
          <label>Số lượng<input type="number" required min={0.001} step={0.001} value={l.quantity} onChange={(e) => set(i, { quantity: e.target.value })} /></label>
          <Money label={form === "1" ? "Đơn giá chưa thuế" : "Đơn giá"} required value={l.price} onChange={(price) => set(i, { price })} />
          {form === "1" ? <Pick label="Thuế" value={l.vat_rate ?? "8"} options={{ "0": "0%", "5": "5%", "8": "8%", "10": "10%" }} onChange={(vat_rate) => set(i, { vat_rate })} /> : null}
          {lines.length > 1 ? <button type="button" className="link" aria-label={`Bỏ dòng ${i + 1}`} onClick={() => onChange(lines.filter((_, n) => n !== i))}>Bỏ dòng</button> : null}
        </div>
      ))}
      <div className="bar">{lines.length < 50 ? <Button onClick={() => onChange([...lines, blank(form)])}>Thêm dòng</Button> : null}<div className="spacer" /><b>{vat ? `${vnd(sum)} và thuế ${vnd(vat)}, tổng ` : "Tổng "}{vnd(sum + vat)}</b></div>
    </fieldset>
  );
}

const clean = (lines: Item[]) => lines.map((l) => ({ ...l, name: l.name.trim(), unit: l.unit.trim(), quantity: String(Number(l.quantity)), price: String(Number(l.price || 0)), vat_rate: l.vat_rate === null ? null : Number(l.vat_rate) }));
const tidy = (lines: Item[], form: string) => lines.map((l) => ({ ...l, quantity: String(Number(l.quantity)), price: String(Number(l.price)), vat_rate: form === "1" ? String(Number(l.vat_rate ?? 8)) : null }));

function InvoiceForm({ old, bill, seed, form, onClose, onDone }: { old: Invoice | null; bill?: Bill; seed?: Seed; form: string; onClose: () => void; onDone: () => void }) {
  const [who, setWho] = useState<"none" | "person" | "company">(old ? (old.buyer_tax_code || old.buyer_company ? "company" : old.buyer_name ? "person" : "none") : bill || seed?.buyer_company ? "company" : "person");
  const [f, setF] = useState({ buyer_name: old?.buyer_name ?? seed?.buyer_name ?? "", buyer_company: old?.buyer_company ?? bill?.counterparty ?? seed?.buyer_company ?? "", buyer_tax_code: old?.buyer_tax_code ?? bill?.tax_code ?? seed?.buyer_tax_code ?? "", buyer_address: old?.buyer_address ?? seed?.buyer_address ?? "", buyer_email: old?.buyer_email ?? seed?.buyer_email ?? "", buyer_phone: old?.buyer_phone ?? seed?.buyer_phone ?? "", note: old?.note ?? seed?.note ?? "" });
  const [paid, setPaid] = useState(old?.paid ?? (bill ? !Number(bill.left) : true));
  const [lines, setLines] = useState<Item[]>(() => {
    if (old) return tidy(old.lines, form);
    if (seed) return [{ ...blank(form), name: seed.line, price: String(Math.round(form === "1" ? (Number(seed.total) * 100) / 108 : Number(seed.total))) }];
    if (!bill) return [blank(form)];
    const rate = Number(bill.vat_rate ?? 0);
    return [{ ...blank(form), name: bill.description, price: String(Math.round(form === "1" ? (Number(bill.amount) * 100) / (100 + rate) : Number(bill.amount))), ...(form === "1" ? { vat_rate: String(rate) } : {}) }];
  });
  const buyer = who === "none" ? { buyer_name: null, buyer_company: null, buyer_tax_code: null, buyer_address: null, buyer_email: null, buyer_phone: null }
    : { buyer_name: orNull(f.buyer_name), buyer_company: who === "company" ? orNull(f.buyer_company) : null, buyer_tax_code: who === "company" ? orNull(f.buyer_tax_code) : null, buyer_address: orNull(f.buyer_address), buyer_email: orNull(f.buyer_email), buyer_phone: orNull(f.buyer_phone) };
  const body = { ...buyer, lines: clean(lines), paid, note: orNull(f.note), bill_id: old?.bill_id ?? bill?.id ?? null, ...(old ? { seen: old.version } : {}) };
  const key = useOnceKey(body);
  const { busy, error, send } = useSend(onDone);
  const fixing = old && old.kind !== "original";
  const text = (k: keyof typeof f, label: string, more: InputHTMLAttributes<HTMLInputElement> = {}) => <label>{label}<input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} {...more} /></label>;
  return (
    <Modal wide title={old ? (old.kind === "original" ? "Sửa hoá đơn nháp" : nameOf(old)) : "Lập hoá đơn"} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(() => (old ? api.put(`/ops/company/invoices/${old.id}`, body) : api.post("/ops/company/invoices", body, key))); }}>
        {old?.kind === "adjust" ? <p className="muted">Người mua giữ nguyên theo hoá đơn {old.original_no}: {buyerOf(old)}.</p> : <>
        <div className="segmented" role="group" aria-label="Người mua là ai">
          {([["person", "Cá nhân"], ["company", "Công ty"], ["none", "Không lấy tên"]] as const).map(([k, label]) => <button key={k} type="button" aria-pressed={who === k} onClick={() => setWho(k)}>{label}</button>)}
        </div>
        {who === "none" ? <p className="muted">Hoá đơn ghi “Bán cho người tiêu dùng”, không có tên và địa chỉ.</p> : (
          <div className="form-2">
            {who === "company" ? <>{text("buyer_company", "Tên công ty", { required: true, maxLength: 300 })}{text("buyer_tax_code", "Mã số thuế", { required: true, pattern: "\\d{10}(-\\d{3})?|\\d{12}", title: "10 số, 10 số và 3 số chi nhánh, hoặc 12 số" })}</> : null}
            {text("buyer_name", who === "company" ? "Người mua hàng" : "Họ tên", { required: who === "person", maxLength: 160 })}
            {text("buyer_address", "Địa chỉ", { required: who === "company", maxLength: 300 })}
            {text("buyer_email", "Email nhận hoá đơn", { type: "email", maxLength: 160 })}
            {text("buyer_phone", "Số điện thoại", { type: "tel", maxLength: 20 })}
          </div>
        )}
        </>}
        <Lines lines={lines} form={form} onChange={setLines} />
        <label className="inline"><input type="checkbox" checked={paid} onChange={(e) => setPaid(e.target.checked)} />Khách đã trả tiền</label>
        {fixing ? text("note", "Sai ở đâu", { required: true, minLength: 5, maxLength: 225 }) : text("note", "Ghi chú nội bộ, không in lên hoá đơn", { maxLength: 300 })}
        <FormEnd busy={busy} error={error} onClose={onClose} save="Lưu nháp" />
      </form>
    </Modal>
  );
}

function Paper({ v }: { v: Invoice }) {
  return (
    <div className="inv-paper">
      <p className="inv-who"><b>{buyerOf(v)}</b>{v.buyer_tax_code ? <span>Mã số thuế {v.buyer_tax_code}</span> : null}{v.buyer_company && v.buyer_name ? <span>Người mua hàng: {v.buyer_name}</span> : null}{v.buyer_address ? <span>{v.buyer_address}</span> : null}{v.buyer_email ? <span>Gửi tới {v.buyer_email}</span> : null}</p>
      {v.text ? <p>{v.text}</p> : null}
      <table className="receipt">
        <tbody>{v.lines.map((l, i) => <tr key={i}><td>{l.name}<small>{Number(l.quantity).toLocaleString("vi-VN")} {l.unit}, {vnd(l.price)}{l.vat_rate === null ? "" : `, thuế ${Number(l.vat_rate)}%`}</small></td><td>{vnd(lineSum(l))}</td></tr>)}</tbody>
        <tbody>
          {Number(v.vat_amount) ? <><tr><td>Cộng tiền hàng</td><td>{vnd(v.amount)}</td></tr><tr><td>Thuế GTGT</td><td>{vnd(v.vat_amount)}</td></tr></> : null}
          <tr className="sum net"><td>{v.kind === "adjust" ? `Điều chỉnh ${v.increase ? "tăng" : "giảm"}` : "Tổng thanh toán"}<small>{inWords(v.total)}</small></td><td>{vnd(v.total)}</td></tr>
        </tbody>
      </table>
      <p className="muted">{v.paid ? "Ghi là khách đã trả tiền." : "Ghi là khách chưa trả tiền."}</p>
    </div>
  );
}

function SendBox({ v, onClose, onDone, onChange }: { v: Invoice; onClose: () => void; onDone: () => void; onChange: () => unknown }) {
  const [sure, setSure] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function go() {
    setBusy(true);
    setError("");
    try {
      const r = await sendIt(v);
      if (r.state === "failed") { setError(r.error ?? "S-Invoice không nhận hoá đơn này"); setBusy(false); void onChange(); return; }
      toast(r.state === "issued" ? `Đã phát hành, số ${r.invoice_no}` : "Chưa rõ đã phát hành hay chưa, đừng lập lại. Vài phút nữa bấm Kiểm tra.");
      onDone();
    } catch (e) {
      setError(e instanceof ApiError && e.status < 500 ? message(e) : `${message(e)}. Hoá đơn có thể đã đi: đóng lại, xem trạng thái trong danh sách rồi hãy bấm lần nữa.`);
      setBusy(false);
      void onChange();
    }
  }
  const leave = () => { if (!busy) onClose(); };
  return (
    <Modal plain wide title="Gửi hoá đơn này?" onClose={leave}>
      <form onSubmit={(e) => { e.preventDefault(); void go(); }}>
        <Paper v={v} />
        <label className="inline"><input type="checkbox" checked={sure} onChange={(e) => setSure(e.target.checked)} />Tôi đã xem tên người mua, mã số thuế và số tiền. Gửi rồi thì theo luật không huỷ được, sai chỉ điều chỉnh hoặc thay thế.</label>
        {busy ? <p className="hint">Đang chờ S-Invoice trả lời, có thể mất hơn một phút. Đừng đóng trang.</p> : null}
        <FormEnd busy={busy || !sure} error={error} onClose={leave} save={`Gửi hoá đơn ${vnd(v.total)}`} />
      </form>
    </Modal>
  );
}

function SeeBox({ v, write, onSettle, onFix, onDrop, onClose }: { v: Invoice; write: boolean; onSettle?: () => void; onFix: () => void; onDrop: () => void; onClose: () => void }) {
  const ask = useAsk();
  const { busy, error, send } = useSend(onDrop);
  const busyFix = v.corrections.some((c) => ["draft", "failed", "sending", "unsure"].includes(c.state));
  return (
    <Modal wide title={v.invoice_no ? `Hoá đơn ${v.invoice_no}` : v.state === "draft" ? "Hoá đơn nháp" : `Hoá đơn ${badgeOf(v)[0].toLowerCase()}`} onClose={onClose}>
      <Paper v={v} />
      <dl className="facts">
        <dt>Trạng thái</dt><dd><Badge kind={badgeOf(v)[1]}>{badgeOf(v)[0]}</Badge> {v.error}</dd>
        {v.reservation_code ? <><dt>Mã khách tra cứu</dt><dd className="mono">{v.reservation_code}</dd></> : null}
        {v.template_code ? <><dt>Mẫu số, ký hiệu</dt><dd>{v.template_code}, {v.series}</dd></> : null}
        <dt>Người lập</dt><dd>{v.created_by_name}, {when(v.created_at)}</dd>
        {v.sent_at ? <><dt>Người gửi</dt><dd>{v.sent_by_name}, {when(v.sent_at)}</dd></> : null}
        {v.settled_at ? <><dt>Chốt bằng tay</dt><dd>{v.settled_by_name}, {when(v.settled_at)}. {v.settled_reason}</dd></> : null}
        {v.agreement_name ? <><dt>Văn bản thoả thuận</dt><dd>{v.agreement_name}, {day(v.agreement_on)}</dd></> : null}
        {v.note ? <><dt>{v.kind === "original" ? "Ghi chú" : "Sai ở đâu"}</dt><dd>{v.note}</dd></> : null}
        {v.corrections.map((c) => <div key={c.id} style={{ display: "contents" }}><dt>{c.kind === "adjust" ? "Hoá đơn điều chỉnh" : "Hoá đơn thay thế"}</dt><dd>{c.invoice_no ?? "Chưa có số"}, {BADGE[c.state][0].toLowerCase()}</dd></div>)}
      </dl>
      {["issued", "adjusted"].includes(v.state) ? <p className="hint">Sai tên hoặc địa chỉ người mua mà mã số thuế và số tiền đúng thì không cần hoá đơn mới: vào trang S-Invoice lập thông báo sai sót 04/SS.</p> : null}
      <ErrorText>{error}</ErrorText>
      <footer>
        {write && open(v) ? <Button kind="danger" disabled={busy} onClick={() => void (async () => { if ((await ask({ title: "Xoá bản nháp này?", confirm: "Xoá nháp", danger: true })) !== null) await send(() => api.delete(`/ops/company/invoices/${v.id}`)); })()}>Xoá nháp</Button> : null}
        {write && ["issued", "adjusted"].includes(v.state) && v.kind !== "adjust" && !busyFix ? <Button onClick={onFix}>Điều chỉnh hoặc thay thế</Button> : null}
        {onSettle ? <Button onClick={onSettle}>{v.invoice_no ? "Sửa số đã gõ tay" : "Chốt kết quả bằng tay"}</Button> : null}
        <Button onClick={onClose}>Đóng</Button>
      </footer>
    </Modal>
  );
}

function SettleBox({ v, onClose, onDone }: { v: Invoice; onClose: () => void; onDone: () => void }) {
  const [out, setOut] = useState<boolean | null>(v.invoice_no ? true : null);
  const [no, setNo] = useState(v.invoice_no ?? "");
  const [reason, setReason] = useState("");
  const { busy, error, send } = useSend(onDone);
  return (
    <Modal title={v.invoice_no ? "Sửa số đã gõ tay" : "Chốt kết quả bằng tay"} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(async () => { const r = await api.post<Invoice>(`/ops/company/invoices/${v.id}/settle`, { invoice_no: out ? no.trim() : null, reason }); toast(r.invoice_no ? `Đã ghi số ${r.invoice_no}` : "Đã ghi là chưa phát hành, gửi lại được"); }); }}>
        <p>Mở trang S-Invoice, tìm hoá đơn của {buyerOf(v)}, {vnd(v.total)}. Chỉ chốt khi đã tận mắt thấy có hay không.</p>
        <fieldset className="choice"><legend>Trên S-Invoice</legend>
          <label><input type="radio" name="out" required checked={out === true} onChange={() => setOut(true)} /><span>Có hoá đơn này<small>Ghi số hoá đơn vào đây, không gửi lại nữa.</small></span></label>
          <label><input type="radio" name="out" required checked={out === false} onChange={() => setOut(false)} /><span>Không có<small>Chỉ chốt được sau 15 phút từ lúc gửi. Chốt nhầm là khách nhận hai hoá đơn.</small></span></label>
        </fieldset>
        {out ? <label>Số hoá đơn<input required maxLength={20} autoCapitalize="characters" placeholder="C27TGA123" value={no} onChange={(e) => setNo(e.target.value)} /></label> : null}
        <label>Đã kiểm thế nào<input required minLength={5} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
        <FormEnd busy={busy} error={error} onClose={onClose} save="Chốt" />
      </form>
    </Modal>
  );
}

function FixBox({ v, form, onClose, onDone }: { v: Invoice; form: string; onClose: () => void; onDone: () => void }) {
  const before = v.corrections.find((c) => c.state === "issued")?.kind ?? (v.kind === "replace" ? "replace" : undefined);
  const [way, setWay] = useState<"adjust" | "replace">(before ?? "adjust");
  const [up, setUp] = useState(false);
  const first = (w: "adjust" | "replace") => tidy(v.lines, form).map((l) => (w === "adjust" ? { ...l, quantity: "1", price: "" } : l));
  const [lines, setLines] = useState<Item[]>(() => first(way));
  const turn = (w: "adjust" | "replace") => { setWay(w); setLines(first(w)); };
  const [f, setF] = useState({ agreement_name: "", agreement_on: today(), reason: "" });
  const company = Boolean(v.buyer_tax_code);
  const body = { way, increase: way === "adjust" ? up : null, lines: clean(lines), agreement_name: orNull(f.agreement_name), agreement_on: f.agreement_name.trim() ? f.agreement_on : null, reason: f.reason };
  const key = useOnceKey(body);
  const { busy, error, send } = useSend(onDone);
  return (
    <Modal wide title={`Sửa sai hoá đơn ${v.invoice_no}`} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(() => api.post(`/ops/company/invoices/${v.id}/fix`, body, key)); }}>
        <fieldset className="choice"><legend>Cách sửa{before ? ", phải theo đúng cách đã dùng lần trước" : ""}</legend>
          <label><input type="radio" name="way" disabled={before === "replace"} checked={way === "adjust"} onChange={() => turn("adjust")} /><span>Điều chỉnh<small>Lập thêm một hoá đơn ghi phần chênh lệch, tờ cũ vẫn dùng.</small></span></label>
          <label><input type="radio" name="way" disabled={before === "adjust"} checked={way === "replace"} onChange={() => turn("replace")} /><span>Thay thế<small>Lập một hoá đơn đúng từ đầu, tờ cũ hết giá trị.</small></span></label>
        </fieldset>
        {way === "adjust" ? <div className="segmented" role="group" aria-label="Tăng hay giảm"><button type="button" aria-pressed={!up} onClick={() => setUp(false)}>Giảm tiền</button><button type="button" aria-pressed={up} onClick={() => setUp(true)}>Tăng tiền</button></div> : null}
        <p className="muted">{way === "adjust" ? "Dưới đây chỉ ghi phần chênh lệch, không ghi lại cả hoá đơn." : "Dưới đây ghi lại đầy đủ nội dung đúng. Người mua sửa được sau khi lưu nháp."}</p>
        <Lines lines={lines} form={form} onChange={setLines} />
        <div className="form-2">
          <label>Văn bản thoả thuận với người mua<input required={company} maxLength={200} placeholder="Biên bản điều chỉnh số 01" value={f.agreement_name} onChange={(e) => setF({ ...f, agreement_name: e.target.value })} /></label>
          <label>Ngày của văn bản<input type="date" max={today()} value={f.agreement_on} onChange={(e) => setF({ ...f, agreement_on: e.target.value })} /></label>
        </div>
        {company ? null : <p className="hint">Người mua là cá nhân thì không cần văn bản, nhưng phải báo cho họ biết.</p>}
        <label>Sai ở đâu<input required minLength={5} maxLength={225} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></label>
        <FormEnd busy={busy} error={error} onClose={onClose} save="Lưu nháp" />
      </form>
    </Modal>
  );
}

function FromMonth({ onClose, onDone }: { onClose: () => void; onDone: (text: string) => void }) {
  const [y, m] = today().split("-").map(Number);
  const [period, setPeriod] = useState(m === 1 ? `${y! - 1}-12` : `${y}-${String(m! - 1).padStart(2, "0")}`);
  const { busy, error, send } = useSend(() => undefined);
  return (
    <Modal title="Lập hoá đơn từ hoa hồng" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(async () => { const r = await api.post<{ made: number; skipped: number }>("/ops/company/invoices/from-commission", { period }); onDone(r.made ? `Đã lập ${r.made} hoá đơn nháp` : r.skipped ? "Tháng này đã lập đủ, không có gì thêm" : "Tháng này không có chuyến nào để lập hoá đơn"); }); }}>
        <p>Mỗi tài xế có chuyến trong tháng được một hoá đơn nháp, số tiền là phần hoa hồng GoAn giữ. Bấm lại lần nữa cũng không lập trùng.</p>
        <MonthPick value={period} onChange={setPeriod} />
        <FormEnd busy={busy} error={error} onClose={onClose} save="Lập nháp" />
      </form>
    </Modal>
  );
}
