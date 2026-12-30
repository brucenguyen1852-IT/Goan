import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Button, Card, ErrorText } from "@goan/ui";
import { Modal } from "@/components/Ask";
import { IN } from "./ledger";
import { FormEnd, Pick } from "./company";
import { toast } from "@/components/toast";
import { PayBox } from "./money";

interface Loose { id: string; amount: string; content: string; created_at: string }
const vnd = (v: string) => `${Math.round(Number(v)).toLocaleString("vi-VN")}đ`;

export function LooseTransfers({ onChange }: { onChange: () => void }) {
  const { can } = useAuth();
  const [rows, setRows] = useState<Loose[]>([]);
  const [open, setOpen] = useState<{ row: Loose; way: "match" | "back" | "keep" } | null>(null);
  const [category, setCategory] = useState("other_income");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setRows(await api.get<Loose[]>("/ops/finance/loose-transfers"));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  useEffect(() => void load(), [load]);

  const closed = async () => { toast("Đã ghi, khoản này rời hàng chờ"); setOpen(null); await load(); onChange(); };

  async function send() {
    if (!open) return;
    setBusy(true);
    try {
      await api.post(`/ops/finance/loose-transfers/${open.row.id}/match`, { code: text.trim() });
      await closed();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!rows.length) return <ErrorText>{error}</ErrorText>;
  const pick = (row: Loose, way: "match" | "back" | "keep") => { setOpen({ row, way }); setText(""); setCategory("other_income"); setError(null); };
  return (
    <Card title={`${rows.length} khoản tiền về chưa biết của ai`}>
      {open ? null : <ErrorText>{error}</ErrorText>}
      <div className="table-wrap stack"><table>
        <thead><tr><th>Lúc</th><th>Nội dung chuyển khoản</th><th className="num">Số tiền</th><th /></tr></thead>
        <tbody>
        {rows.map((r) => (
          <tr key={r.id}>
            <td className="nowrap">{new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(r.created_at) ? r.created_at : `${r.created_at}Z`).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })}</td>
            <td className="wrap">{r.content}</td>
            <td className="num nowrap" data-l="Số tiền"><b>{vnd(r.amount)}</b></td>
            <td><div className="actions one-line">{can("finance:payout:create") ? <><Button onClick={() => pick(r, "match")}>Gắn mã</Button><Button onClick={() => pick(r, "back")}>Đã trả lại</Button><Button onClick={() => pick(r, "keep")}>Tiền của công ty</Button></> : null}</div></td>
          </tr>
        ))}
        </tbody>
      </table></div>
      <p className="foot">Khách gõ sai mã, chuyển thiếu hoặc trả hai lần. Tìm ra mã đúng thì gắn vào, không thì trả lại khách hoặc ghi rõ là tiền gì của công ty.</p>
      {open?.way === "match" ? (
        <Modal title={`Gắn mã cho khoản ${vnd(open.row.amount)}`} onClose={() => setOpen(null)}>
          <form onSubmit={(e) => { e.preventDefault(); void send(); }}>
            <p className="modal-body">{open.row.content}</p>
            <label>Mã đúng<input autoFocus required minLength={8} maxLength={20} value={text} onChange={(e) => setText(e.target.value)} placeholder="TX… của tài xế hoặc MH… của đơn" /></label>
            <FormEnd busy={busy} error={error ?? ""} onClose={() => setOpen(null)} save="Gắn mã" />
          </form>
        </Modal>
      ) : null}
      {open?.way === "back" ? (
        <PayBox title={`Đã trả lại ${vnd(open.row.amount)}?`} amount={open.row.amount} note="Trả cho ai, mã giao dịch" kinds={["bank", "cash"]} save="Đã trả lại" onClose={() => setOpen(null)}
          onSend={async (p) => { await api.post(`/ops/finance/loose-transfers/${open.row.id}/close`, { note: p.note, returned: true, fund_id: p.fund_id, paid_on: p.paid_on }); await closed(); }}>
          <p>{open.row.content}</p>
        </PayBox>
      ) : null}
      {open?.way === "keep" ? (
        <PayBox title={`Giữ ${vnd(open.row.amount)} cho công ty`} amount={open.row.amount} note="Tiền này từ đâu" kinds={["bank"]} into fundLabel="Đang nằm ở" save="Ghi sổ" onClose={() => setOpen(null)}
          onSend={async (p) => { await api.post(`/ops/finance/loose-transfers/${open.row.id}/close`, { note: p.note, returned: false, category, fund_id: p.fund_id, paid_on: p.paid_on }); await closed(); }}>
          <p>{open.row.content}</p>
          <Pick label="Ghi là" value={category} options={IN} onChange={setCategory} />
        </PayBox>
      ) : null}
    </Card>
  );
}
