import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { LooseTransfers } from "./LooseTransfers";
import { Head } from "@/components/Head";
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
      <Head note={rows ? (rows.length ? `${rows.length} tài xế đang nợ hoa hồng` : "Không tài xế nào đang nợ") : error ? "Chưa tải được công nợ" : "Đang tải…"} />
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
          <Empty>Không tài xế nào đang nợ. Khách trả tiền mặt cho tài xế thì phần hoa hồng GoAn chưa nhận hiện ở đây.</Empty>
        ) : (
          <div className="table-wrap stack"><table>
            <thead><tr><th>Tài xế</th><th className="num">Đang nợ</th><th>Trạng thái</th><th>Lần nộp gần nhất</th><th /></tr></thead>
            <tbody>
            {rows.map((r) => (
              <tr key={r.driver_id}>
                <td><b>{r.full_name}</b><div className="small muted">{r.phone}</div></td>
                <td className="num" data-l="Đang nợ"><b>{vnd(r.owes)}</b><div className="small muted">gồm {vnd(r.pending)} thu nhập chờ 24 giờ</div></td>
                <td data-l="Trạng thái">{r.blocked ? <Badge kind="bad">Chặn nhận chuyến</Badge> : <Badge kind="warn">Còn trong hạn mức</Badge>}</td>
                <td data-l="Lần nộp gần nhất">{r.last_settled_at ? new Date(r.last_settled_at).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" }) : "Chưa nộp lần nào"}</td>
                <td>{can("finance:payout:create") ? <div className="actions one-line"><Button onClick={() => setEditing(r)}>Ghi nhận nộp tiền</Button></div> : null}</td>
              </tr>
            ))}
            </tbody>
          </table></div>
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
