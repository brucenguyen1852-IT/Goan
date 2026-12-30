import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";
import { LooseTransfers } from "./LooseTransfers";
import { toast } from "@/components/toast";
import { vnd } from "@/lib";
import { PayBox } from "./money";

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

export function FinancePage() {
  const { can } = useAuth();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<Row | null>(null);
  const load = useCallback(async () => {
    try {
      setRows(await api.get<Row[]>("/ops/finance/driver-balances"));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  useEffect(() => void load(), [load]);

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
                <td>{can("finance:payout:create") ? <Button onClick={() => setEditing(r)}>Ghi nhận nộp tiền</Button> : null}</td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      {editing ? (
        <PayBox title={`${editing.full_name} nộp tiền`} amount={editing.owes} edit note="Cách nộp, người nhận" kinds={["cash", "bank"]} into fundLabel="Vào quỹ" save="Đã nhận tiền" most={{ amount: editing.owes, why: "Phần dư vào ví tài xế. Tôi đã đếm lại và nhận đúng số này." }} onClose={() => setEditing(null)}
          onSend={async (p, key) => { await api.post(`/ops/finance/drivers/${editing.driver_id}/settle`, p, key); toast(`Đã ghi ${vnd(p.amount)} của ${editing.full_name}`); setEditing(null); await load(); }}>
          <p>Đang nợ {vnd(editing.owes)}. Chỉ bấm khi đã cầm tiền hoặc tiền đã về tài khoản. Ghi rồi không huỷ được vì tiền vào thẳng ví tài xế.</p>
        </PayBox>
      ) : null}
    </>
  );
}
