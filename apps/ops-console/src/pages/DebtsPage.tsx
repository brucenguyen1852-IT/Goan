import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { toast } from "@/components/toast";
import { vnd } from "@/lib";
import { FormEnd, Money, Pick, day, daysLeft, orNull, today, useData, useOnceKey, useSend } from "./company";
import { FinancePage } from "./FinancePage";
import { COST, EARN } from "./ledger";
import { PayBox, Vat } from "./money";

interface Debt { kind: "bill" | "driver_debt" | "advance" | "driver_wallet" | "payout" | "escrow" | "partner" | "loose"; id: string | null; name: string; detail: string; amount: string; due_on: string | null; overdue: boolean }
interface Board { owed_to_us: Debt[]; we_owe: Debt[]; total_owed_to_us: string; total_we_owe: string }
type Way = "receivable" | "payable";
interface Bill { id: string; direction: Way; invoice: { id: string; state: string; invoice_no: string | null } | null; counterparty: string; description: string; label: string; amount: string; vat_rate: string | null; invoice_no: string | null; issued_on: string; due_on: string | null; voided_at: string | null; void_reason: string | null; adjusts_id: string | null; paid: string; left: string; overdue: boolean }

const VIEWS = { "": "Tất cả", "hoa-don": "Hoá đơn", "tai-xe": "Tài xế nộp tiền" };
const GO: Partial<Record<Debt["kind"], (d: Debt) => string>> = {
  bill: () => "/debts?xem=hoa-don",
  driver_debt: () => "/debts?xem=tai-xe",
  loose: () => "/debts?xem=tai-xe",
  advance: () => "/requests",
  partner: () => "/qr-points",
  payout: (d) => `/support?phieu=${d.id}`,
};

export function DebtsPage() {
  const [params, setParams] = useSearchParams();
  const view = params.get("xem") ?? "";
  return (
    <>
      <div className="tabs" role="group" aria-label="Xem công nợ">
        {Object.entries(VIEWS).map(([k, label]) => <button key={k} type="button" aria-pressed={view === k} onClick={() => setParams(k ? { xem: k } : {})}>{label}</button>)}
      </div>
      {view === "hoa-don" ? <Bills /> : view === "tai-xe" ? <FinancePage /> : <Everything />}
    </>
  );
}

function Everything() {
  const { can } = useAuth();
  const { data, error } = useData<Board>("/ops/company/debts");
  if (!data) return error ? <ErrorText>{error}</ErrorText> : <Empty>Đang tải…</Empty>;
  const all = [...data.owed_to_us, ...data.we_owe];
  const late = all.filter((d) => d.overdue).length;
  const side = (title: string, rows: Debt[], none: string) => (
    <Card title={title} action={rows.length ? <span className="muted">{rows.length} khoản</span> : null}>
      {!rows.length ? <Empty>{none}</Empty> : (
        <ul className="rows">
          {rows.map((d, i) => {
            const boss = d.kind === "payout" && !can("support:ticket:write");
            const to = boss ? undefined : GO[d.kind]?.(d);
            const body = (
              <>
                <span>{d.name}<small>{d.detail}{d.due_on ? `, ${d.overdue ? `quá hạn ${-daysLeft(d.due_on)} ngày` : `hạn ${day(d.due_on)}`}` : ""}{boss ? ". Boss chuyển tiền rồi ghi ở Hỗ trợ" : ""}</small></span>
                <b className={d.overdue ? "bad" : ""}>{vnd(d.amount)}</b>
              </>
            );
            return <li key={d.kind + (d.id ?? i)}>{to ? <Link to={to}>{body}</Link> : <div>{body}</div>}</li>;
          })}
        </ul>
      )}
    </Card>
  );
  return (
    <>
      <Head note={all.length ? `${all.length} khoản chưa xong` : "Không còn khoản nợ nào"} />
      <div className="stat-row">
        <div className="stat"><span className="stat-label">Người khác nợ GoAn</span><span className="stat-value">{vnd(data.total_owed_to_us)}</span></div>
        <div className="stat"><span className="stat-label">GoAn đang nợ</span><span className="stat-value">{vnd(data.total_we_owe)}</span></div>
        <div className={late ? "stat alert" : "stat"}><span className="stat-label">Quá hạn</span><span className="stat-value">{late} khoản</span></div>
      </div>
      <div className="grid-2 even">
        {side("Người khác nợ GoAn", data.owed_to_us, "Không ai nợ GoAn. Bán chưa thu tiền thì ghi khoản phải thu ở mục Hoá đơn.")}
        {side("GoAn đang nợ", data.we_owe, "GoAn không nợ ai. Mua chịu hay thuê trả sau thì ghi hoá đơn phải trả ở mục Hoá đơn.")}
      </div>
    </>
  );
}

function Bills() {
  const { can } = useAuth();
  const go = useNavigate();
  const ask = useAsk();
  const write = can("company:ledger:write");
  const [unpaid, setUnpaid] = useState(true);
  const { data, error, reload } = useData<Bill[]>(`/ops/company/bills?unpaid=${unpaid}`);
  const { busy, error: failed, send } = useSend(reload);
  const [box, setBox] = useState<{ add: Way } | { pay: Bill } | null>(null);
  const done = () => { setBox(null); void reload(); };
  const fixed = new Set((data ?? []).map((b) => b.adjusts_id));

  async function drop(b: Bill) {
    const reason = await ask({ title: `Huỷ hoá đơn ${vnd(b.amount)}?`, body: "Hoá đơn vẫn nằm trong danh sách, có gạch ngang. Tháng đã khoá sổ thì GoAn ghi điều chỉnh giảm vào hôm nay.", confirm: "Huỷ hoá đơn", danger: true, field: { label: "Lý do", min: 5, quick: ["Ghi nhầm số tiền", "Bên bán đổi hoá đơn"] } });
    if (reason) await send(async () => { await api.post(`/ops/company/bills/${b.id}/void`, { reason }); toast("Đã huỷ hoá đơn"); });
  }

  const left = data?.filter((b) => !b.voided_at && !fixed.has(b.id) && Number(b.left) > 0).length;
  return (
    <>
      <Head note={data ? (left ? `${left} khoản chưa trả xong` : "Không có khoản nào chưa trả") : error ? "Chưa tải được hoá đơn" : "Đang tải…"}>
        {write ? <><Button onClick={() => setBox({ add: "receivable" })}><Icon name="plus" />Ghi khoản phải thu</Button><Button kind="primary" onClick={() => setBox({ add: "payable" })}><Icon name="plus" />Ghi hoá đơn phải trả</Button></> : null}
      </Head>
      <ErrorText>{error || failed}</ErrorText>
      <Card>
        <div className="tools">
          <div className="segmented" role="group" aria-label="Lọc hoá đơn">
            <button type="button" aria-pressed={unpaid} onClick={() => setUnpaid(true)}>Chưa trả xong</button>
            <button type="button" aria-pressed={!unpaid} onClick={() => setUnpaid(false)}>Tất cả</button>
          </div>
        </div>
      {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !data.length ? (
        <Empty>{unpaid ? "Không có hoá đơn nào chưa trả." : "Chưa ghi hoá đơn nào."} Mua chịu, thuê trả sau hay bán chưa thu tiền thì ghi ở đây, tới hạn GoAn nhắc.</Empty>
      ) : (
        <div className="table-wrap stack"><table>
          <thead><tr><th>Bên kia</th><th>Nội dung</th><th>Hạn</th><th className="num">Số tiền</th><th className="num">Còn lại</th><th /></tr></thead>
          <tbody>
            {data.map((b) => (
              <tr key={b.id} className={b.voided_at || b.adjusts_id || fixed.has(b.id) ? "dim" : ""}>
                <td><b>{b.counterparty}</b><div className="small muted">{b.direction === "payable" ? "GoAn phải trả" : "GoAn phải thu"}</div></td>
                <td className="wrap">{b.voided_at ? <s>{b.description}</s> : b.description}<div className="small muted">{[b.label, b.invoice_no ? `hoá đơn ${b.invoice_no}` : "", b.vat_rate ? `thuế ${Number(b.vat_rate)}%` : ""].filter(Boolean).join(", ")}</div></td>
                <td className="nowrap" data-l="Hạn">{b.due_on ? day(b.due_on) : <span className="muted">Không có</span>}{b.overdue ? <div><Badge kind="bad">Quá hạn {-daysLeft(b.due_on!)} ngày</Badge></div> : null}</td>
                <td className="num nowrap" data-l="Số tiền">{vnd(b.amount)}</td>
                <td className="num nowrap" data-l="Còn lại"><b>{vnd(b.left)}</b></td>
                <td>{b.voided_at ? <span title={b.void_reason ?? ""}><Badge>Đã huỷ</Badge></span> : b.adjusts_id ? <Badge>Điều chỉnh</Badge> : fixed.has(b.id) ? <Badge>Đã điều chỉnh</Badge> : Number(b.left) === 0 ? <Badge kind="ok">Xong</Badge> : write && Number(b.left) > 0 ? <div className="actions one-line"><Button kind="primary" onClick={() => setBox({ pay: b })}>{b.direction === "payable" ? "Trả tiền" : "Đã thu"}</Button>{b.direction !== "receivable" ? null : b.invoice ? <Button onClick={() => go(`/invoices${b.invoice!.invoice_no ? "" : b.invoice!.state === "unsure" ? "?xem=unsure" : "?xem=draft"}`)}>Xem hoá đơn</Button> : b.invoice_no ? null : <Button onClick={() => go(`/invoices?khoan=${b.id}`)}>Lập hoá đơn</Button>}{Number(b.paid) ? null : <Button disabled={busy} onClick={() => void drop(b)}>Huỷ</Button>}</div> : null}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
      </Card>
      {box && "add" in box ? <BillForm way={box.add} onClose={() => setBox(null)} onDone={done} /> : null}
      {box && "pay" in box ? (
        <PayBox title={box.pay.direction === "payable" ? `Trả ${box.pay.counterparty}` : `Thu của ${box.pay.counterparty}`} amount={box.pay.left} edit into={box.pay.direction !== "payable"} fundLabel={box.pay.direction === "payable" ? "Trả từ quỹ" : "Vào quỹ"} kinds={["bank", "cash"]} save="Ghi sổ" onClose={() => setBox(null)}
          onSend={async (p, key) => { await api.post(`/ops/company/bills/${box.pay.id}/pay`, { amount: p.amount, paid_on: p.paid_on, fund_id: p.fund_id }, key); toast(box.pay.direction === "payable" ? "Đã ghi phiếu chi" : "Đã ghi phiếu thu"); done(); }}>
          <p>{box.pay.description}</p>
          <p className="muted">Còn {vnd(box.pay.left)}. Trả một phần thì sửa số tiền.</p>
        </PayBox>
      ) : null}
    </>
  );
}

function BillForm({ way, onClose, onDone }: { way: Way; onClose: () => void; onDone: () => void }) {
  const owe = way === "payable";
  const options = owe ? COST : EARN;
  const [f, setF] = useState({ counterparty: "", tax_code: "", description: "", category: Object.keys(options)[0]!, amount: "", vat_rate: "", invoice_no: "", issued_on: today(), due_on: "" });
  const body = { ...f, direction: way, tax_code: orNull(f.tax_code), vat_rate: orNull(f.vat_rate), invoice_no: orNull(f.invoice_no), due_on: orNull(f.due_on) };
  const key = useOnceKey(body);
  const { busy, error, send } = useSend(onDone);
  return (
    <Modal title={owe ? "Ghi hoá đơn phải trả" : "Ghi khoản phải thu"} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(async () => { await api.post("/ops/company/bills", body, key); toast(owe ? "Đã ghi hoá đơn phải trả" : "Đã ghi khoản phải thu"); }); }}>
        <div className="form-2">
          <label>{owe ? "Nợ ai" : "Ai nợ GoAn"}<input autoFocus required minLength={2} maxLength={160} value={f.counterparty} onChange={(e) => setF({ ...f, counterparty: e.target.value })} /></label>
          <label>Mã số thuế của họ<input maxLength={20} value={f.tax_code} onChange={(e) => setF({ ...f, tax_code: e.target.value })} /></label>
          <Money label="Tổng tiền, gồm cả thuế" required value={f.amount} onChange={(amount) => setF({ ...f, amount })} />
          <Vat rate={f.vat_rate} onChange={(vat_rate) => setF({ ...f, vat_rate })} />
          <Pick label="Loại" value={f.category} options={options} onChange={(category) => setF({ ...f, category })} />
          <label>Số hoá đơn<input maxLength={60} value={f.invoice_no} onChange={(e) => setF({ ...f, invoice_no: e.target.value })} /></label>
          <label>Ngày hoá đơn<input type="date" required max={today()} value={f.issued_on} onChange={(e) => setF({ ...f, issued_on: e.target.value })} /></label>
          <label>Hạn trả<input type="date" min={f.issued_on} value={f.due_on} onChange={(e) => setF({ ...f, due_on: e.target.value })} /></label>
        </div>
        <label>Nội dung<input required minLength={3} maxLength={300} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
        <p className="hint">{owe ? "Chi phí tính vào tháng của ngày hoá đơn. Lúc trả tiền thì bấm Trả tiền, đừng ghi thêm phiếu chi." : "Doanh thu tính vào tháng của ngày hoá đơn. Lúc nhận tiền thì bấm Đã thu, đừng ghi thêm phiếu thu."}</p>
        <FormEnd busy={busy} error={error} onClose={onClose} />
      </form>
    </Modal>
  );
}
