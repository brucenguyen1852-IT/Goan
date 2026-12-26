/**
 * Công nợ tài xế: giai đoạn khách trả thẳng cho tài xế (tiền mặt/chuyển khoản), tài xế giữ
 * toàn bộ tiền cước; phần của GoAn ghi thành số âm trên ví. Trang này để xem ai đang nợ bao nhiêu
 * và ghi nhận khi tài xế nộp tiền. Nợ quá hạn mức thì tài xế tự bị chặn bật nhận chuyến.
 */
import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";
import { LooseTransfers } from "./LooseTransfers";

interface Row {
  driver_id: string;
  full_name: string;
  phone: string | null;
  available: string;
  pending: string;
  balance: string;
  owes: string;
  blocked: boolean;
  last_settled_at: string | null;
}

const vnd = (v: string | number) => `${Math.round(Number(v)).toLocaleString("vi-VN")}đ`;

export function FinancePage() {
  const { can } = useAuth();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<Row | null>(null);
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setRows(await api.get<Row[]>("/ops/finance/driver-balances"));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  useEffect(() => void load(), [load]);

  async function settle() {
    if (!editing) return;
    setBusy(true);
    try {
      await api.post(`/ops/finance/drivers/${editing.driver_id}/settle`, { amount: amount.replace(/\D/g, ""), note });
      setEditing(null);
      setAmount("");
      setNote("");
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const total = (rows ?? []).reduce((s, r) => s + Number(r.owes), 0);
  return (
    <>
      <div className="stat-row">
        <div className="stat"><span className="stat-value">{vnd(total)}</span><span className="stat-label">Tổng tài xế đang nợ</span></div>
        <div className="stat"><span className="stat-value">{rows?.length ?? 0}</span><span className="stat-label">Tài xế có công nợ</span></div>
        <div className={`stat${rows?.some((r) => r.blocked) ? " alert" : ""}`}><span className="stat-value">{rows?.filter((r) => r.blocked).length ?? 0}</span><span className="stat-label">Đang bị chặn nhận chuyến</span><span className="stat-sub">Nợ quá 500.000đ</span></div>
      </div>
      <ErrorText>{error}</ErrorText>
      <LooseTransfers onChange={() => void load()} />
      <Card title="Tài xế đang nợ hoa hồng">
        {!rows ? (
          <Empty>Đang tải…</Empty>
        ) : !rows.length ? (
          <Empty>Không tài xế nào đang nợ.</Empty>
        ) : (
          <Table head={["Tài xế", "Đang nợ", "Trạng thái", "Lần nộp gần nhất", ""]}>
            {rows.map((r) => (
              <tr key={r.driver_id}>
                <td>{r.full_name}<div className="small muted">{r.phone}</div></td>
                <td><b>{vnd(r.owes)}</b><div className="small muted">gồm {vnd(r.pending)} thu nhập chờ 24 giờ</div></td>
                <td>{r.blocked ? <Badge kind="bad">Chặn nhận chuyến</Badge> : <Badge kind="warn">Còn trong hạn mức</Badge>}</td>
                <td>{r.last_settled_at ? new Date(r.last_settled_at).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" }) : "Chưa nộp lần nào"}</td>
                <td>{can("finance:payout:create") ? <Button onClick={() => { setEditing(r); setAmount(String(Math.round(Number(r.owes)))); }}>Ghi nhận nộp tiền</Button> : null}</td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      {editing ? (
        <Card title={`Ghi nhận ${editing.full_name} nộp tiền`}>
          <div className="form-row">
            <label>Số tiền đã nhận (đ)<input value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ""))} inputMode="numeric" /></label>
            <label style={{ flex: 1 }}>Ghi chú (cách nộp, người nhận)<input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Chuyển khoản Vietcombank, mã GD …" /></label>
            <Button kind="primary" disabled={busy || !amount || note.trim().length < 3} onClick={() => void settle()}>Xác nhận đã nhận tiền</Button>
            <Button onClick={() => setEditing(null)}>Huỷ</Button>
          </div>
          <p className="hint">Chỉ bấm xác nhận khi tiền đã thực sự về tài khoản công ty hoặc đã cầm tiền mặt. Thao tác được ghi vào nhật ký.</p>
        </Card>
      ) : null}
    </>
  );
}
