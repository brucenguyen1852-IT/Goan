/**
 * Tiền đã vào tài khoản GoAn nhưng không tự khớp: khách gõ sai mã, chuyển thiếu, hoặc trả hai lần.
 * Không có chỗ này thì khách mất tiền mà không nhân viên nào biết.
 */
import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Button, Card, ErrorText, Table } from "@goan/ui";

interface Loose { id: string; amount: string; content: string; created_at: string }
const vnd = (v: string) => `${Math.round(Number(v)).toLocaleString("vi-VN")}đ`;

export function LooseTransfers({ onChange }: { onChange: () => void }) {
  const { can } = useAuth();
  const [rows, setRows] = useState<Loose[]>([]);
  const [open, setOpen] = useState<{ row: Loose; way: "match" | "close" } | null>(null);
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

  async function send() {
    if (!open) return;
    setBusy(true);
    try {
      await api.post(`/ops/finance/loose-transfers/${open.row.id}/${open.way}`, open.way === "match" ? { code: text.trim() } : { note: text.trim() });
      setOpen(null);
      await load();
      onChange();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!rows.length) return <ErrorText>{error}</ErrorText>;
  const pick = (row: Loose, way: "match" | "close") => { setOpen({ row, way }); setText(""); setError(null); };
  return (
    <Card title={`${rows.length} khoản tiền về chưa biết của ai`}>
      <p style={{ marginTop: 0 }}>Khách gõ sai mã, chuyển thiếu hoặc trả hai lần. Tìm ra mã đúng thì gắn vào; không thì chuyển trả khách rồi đóng lại.</p>
      <ErrorText>{error}</ErrorText>
      <Table head={["Lúc", "Số tiền", "Nội dung chuyển khoản", ""]}>
        {rows.map((r) => (
          <tr key={r.id}>
            <td className="small">{new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(r.created_at) ? r.created_at : `${r.created_at}Z`).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })}</td>
            <td><b>{vnd(r.amount)}</b></td>
            <td>{r.content}</td>
            <td className="actions">{can("finance:payout:create") ? <><Button onClick={() => pick(r, "match")}>Gắn mã</Button><Button onClick={() => pick(r, "close")}>Đã trả lại</Button></> : null}</td>
          </tr>
        ))}
      </Table>
      {open ? (
        <form className="form-row" onSubmit={(e) => { e.preventDefault(); void send(); }}>
          <label style={{ flex: 1 }}>
            {open.way === "match" ? `Mã đúng cho khoản ${vnd(open.row.amount)}` : `Đã xử lý khoản ${vnd(open.row.amount)} thế nào`}
            <input autoFocus required minLength={open.way === "match" ? 8 : 5} maxLength={open.way === "match" ? 20 : 300} value={text} onChange={(e) => setText(e.target.value)} placeholder={open.way === "match" ? "TX… của tài xế hoặc MH… của đơn" : "Ví dụ: chuyển trả khách, mã giao dịch …"} />
          </label>
          <Button type="submit" kind="primary" disabled={busy}>{open.way === "match" ? "Gắn mã" : "Đóng khoản này"}</Button>
          <Button onClick={() => setOpen(null)}>Bỏ</Button>
        </form>
      ) : null}
    </Card>
  );
}
