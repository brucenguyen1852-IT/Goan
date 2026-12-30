import { useState, type ReactNode } from "react";
import { ErrorText } from "@goan/ui";
import { Modal } from "@/components/Ask";
import { vnd } from "@/lib";
import { FormEnd, Money, today, useData, useOnceKey, useSend } from "./company";

export type FundKind = "cash" | "bank" | "escrow" | "advance";
export interface Fund { id: string; name: string; kind: FundKind; bank_bin: string | null; account_no: string | null; is_default: boolean; archived_at: string | null; balance: string }

export const useFunds = (on = true) => useData<Fund[]>(on ? "/ops/company/funds" : null);
export const usable = (funds: Fund[] | null, kinds: FundKind[] = ["bank", "cash", "escrow"]) =>
  (funds ?? []).filter((f) => !f.archived_at && kinds.includes(f.kind)).sort((a, b) => kinds.indexOf(a.kind) - kinds.indexOf(b.kind) || Number(b.is_default) - Number(a.is_default));

export function FundPick({ label = "Quỹ", funds, value, onChange }: { label?: string; funds: Fund[]; value: string; onChange: (v: string) => void }) {
  const at = funds.find((f) => f.id === value);
  return (
    <label>
      {label}
      <select required value={value} onChange={(e) => onChange(e.target.value)}>
        {funds.length ? null : <option value="">Chưa có quỹ nào</option>}
        {funds.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
      </select>
      {at ? <small className="muted">Còn {vnd(at.balance)}</small> : null}
    </label>
  );
}

export function Vat({ rate, onChange }: { rate: string; onChange: (v: string) => void }) {
  return (
    <label>
      Thuế GTGT trên hoá đơn
      <select value={rate} onChange={(e) => onChange(e.target.value)}>
        <option value="">Không ghi thuế</option>
        {["0", "5", "8", "10"].map((r) => <option key={r} value={r}>{r}%</option>)}
      </select>
    </label>
  );
}

export interface Paid { amount: string; fund_id: string; paid_on: string; note: string }
interface PayProps {
  title: string;
  children?: ReactNode;
  amount: string;
  edit?: boolean;
  note?: string;
  kinds?: FundKind[];
  fundLabel?: string;
  save: string;
  into?: boolean;
  most?: { amount: string; why: string };
  on?: string;
  onSend: (p: Paid, key: string) => Promise<unknown>;
  onClose: () => void;
}

export function PayBox({ title, children, amount, edit, note, kinds, fundLabel = "Trả từ quỹ", save, into, most, on, onSend, onClose }: PayProps) {
  const { data, error: failed } = useFunds();
  const funds = usable(data, kinds);
  const [f, setF] = useState<Paid>({ amount: String(Math.round(Number(amount)) || ""), fund_id: "", paid_on: on ?? today(), note: "" });
  const paid = { ...f, fund_id: f.fund_id || funds[0]?.id || "" };
  const key = useOnceKey(paid);
  const { busy, error, send } = useSend(() => undefined);
  const over = most ? Number(f.amount) - Math.round(Number(most.amount)) : 0;
  const fund = funds.find((x) => x.id === paid.fund_id);
  const short = into || !fund ? 0 : Number(f.amount) - Number(fund.balance);
  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(() => onSend(paid, key)); }}>
        {children ? <div className="modal-body">{children}</div> : null}
        <div className="form-2">
          {edit ? <Money label="Số tiền" required value={f.amount} onChange={(v) => setF({ ...f, amount: v })} /> : null}
          <label>Ngày<input type="date" required max={today()} value={f.paid_on} onChange={(e) => setF({ ...f, paid_on: e.target.value })} /></label>
          <FundPick label={fundLabel} funds={funds} value={paid.fund_id} onChange={(fund_id) => setF({ ...f, fund_id })} />
        </div>
        {note ? <label>{note}<input required minLength={3} maxLength={300} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label> : null}
        {over > 0 ? <label key={f.amount} className="inline warn"><input type="checkbox" required />Nhiều hơn {vnd(over)} so với số đang nợ. {most!.why}</label> : null}
        {short > 0 ? <p className="hint warn-text">{fund!.name} đang thiếu {vnd(short)} so với khoản này, ghi xong quỹ sẽ âm. Xem lại đã ghi đủ tiền vào quỹ chưa.</p> : null}
        <ErrorText>{failed}</ErrorText>
        <FormEnd busy={busy || !paid.fund_id} error={error} onClose={onClose} save={save} />
      </form>
    </Modal>
  );
}
