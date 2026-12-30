import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Button, Card, ErrorText, Table } from "@goan/ui";
import { IN } from "./ledger";
import { Pick } from "./company";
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
      <p style={{ marginTop: 0 }}>Khách gõ sai mã, chuyển thiếu hoặc trả hai lần. Tìm ra mã đúng thì gắn vào. Không thì chuyển trả khách, hoặc ghi rõ đây là tiền gì của công ty.</p>
      <ErrorText>{error}</ErrorText>
      <Table head={["Lúc", "Số tiền", "Nội dung chuyển khoản", ""]}>
        {rows.map((r) => (
          <tr key={r.id}>
            <td className="small">{new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(r.created_at) ? r.created_at : `${r.created_at}Z`).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })}</td>
            <td><b>{vnd(r.amount)}</b></td>
            <td>{r.content}</td>
            <td className="actions">{can("finance:payout:create") ? <><Button onClick={() => pick(r, "match")}>Gắn mã</Button><Button onClick={() => pick(r, "back")}>Đã trả lại</Button><Button onClick={() => pick(r, "keep")}>Tiền của công ty</Button></> : null}</td>
          </tr>
        ))}
      </Table>
      {open?.way === "match" ? (
        <form className="form-row" onSubmit={(e) => { e.preventDefault(); void send(); }}>
          <label style={{ flex: 1 }}>
            {`Mã đúng cho khoản ${vnd(open.row.amount)}`}
            <input autoFocus required minLength={8} maxLength={20} value={text} onChange={(e) => setText(e.target.value)} placeholder="TX… của tài xế hoặc MH… của đơn" />
          </label>
          <Button type="submit" kind="primary" disabled={busy}>Gắn mã</Button>
          <Button onClick={() => setOpen(null)}>Bỏ</Button>
        </form>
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
