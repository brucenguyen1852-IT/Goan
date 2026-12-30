import { useCallback, useEffect, useState } from "react";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { useAsk } from "@/components/Ask";
import { FilesBox } from "@/components/Files";
import { Head } from "@/components/Head";
import { PhoneButton } from "@/components/PhoneButton";
import { message } from "@/lib";

interface Driver {
  driver_id: string;
  full_name: string;
  phone_masked: string | null;
  license_number: string;
  account_status: "active" | "suspended" | "banned";
  online_status: string;
  rating_avg: string;
  total_trips: number;
  fraud_strikes: number;
}

const ACCOUNT = { active: { text: "Hoạt động", kind: "ok" }, suspended: { text: "Tạm khoá", kind: "warn" }, banned: { text: "Khoá vĩnh viễn", kind: "bad" } } as const;
const ONLINE: Record<string, string> = { online: "Đang nhận chuyến", on_trip: "Đang chở khách", offline: "Ngoài ca" };
const FILTERS = [["active", "Hoạt động"], ["suspended", "Tạm khoá"], ["banned", "Khoá vĩnh viễn"]] as const;

export function DriversPage() {
  const { can } = useAuth();
  const ask = useAsk();
  const [filter, setFilter] = useState<string>("active");
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<Driver[] | null>(null);
  const [error, setError] = useState("");
  const [files, setFiles] = useState<Driver | null>(null);

  const load = useCallback(async () => {
    try {
      const p = new URLSearchParams({ approval_status: "approved", limit: "200" });
      if (q) p.set("q", q);
      else p.set("account_status", filter);
      setRows(await api.get<Driver[]>(`/ops/drivers?${p}`));
      setError("");
    } catch (e) {
      setError(message(e, "Không tải được danh sách"));
    }
  }, [filter, q]);
  useEffect(() => void load(), [load]);
  useEffect(() => {
    const t = setTimeout(() => setQ(text.trim()), 300);
    return () => clearTimeout(t);
  }, [text]);

  async function toggle(d: Driver) {
    const lock = d.account_status === "active";
    const reason = await ask({
      title: lock ? `Tạm khoá ${d.full_name}?` : `Mở khoá cho ${d.full_name}?`,
      body: lock ? "Tài xế bị ngắt khỏi ca ngay và nhận thông báo kèm lý do." : "Tài xế nhận chuyến lại được ngay.",
      confirm: lock ? "Tạm khoá" : "Mở khoá",
      danger: lock,
      field: { label: "Lý do", min: 10, quick: lock ? ["Khách khiếu nại, đang xác minh", "Tài xế xin nghỉ dài ngày", "Giấy tờ hết hạn, chờ cập nhật"] : ["Đã xác minh xong, không vi phạm", "Tài xế quay lại làm việc", "Đã cập nhật giấy tờ"] },
    });
    if (!reason) return;
    try {
      await api.post(`/ops/drivers/${d.driver_id}/${lock ? "lock" : "unlock"}`, { reason });
      await load();
    } catch (e) {
      setError(message(e));
    }
  }

  return (
    <>
      <Head note={rows ? `${rows.length} tài xế${q ? " khớp ô tìm" : ""}` : ""} />
      <ErrorText>{error}</ErrorText>
      <Card>
        <div className="tools">
          {q ? null : (
            <div className="tabs" role="group" aria-label="Lọc tài khoản">
              {FILTERS.map(([k, label]) => <button key={k} type="button" aria-pressed={filter === k} onClick={() => { setFilter(k); setRows(null); }}>{label}</button>)}
            </div>
          )}
          <div className="spacer" />
          <input type="search" aria-label="Tìm tài xế" placeholder="Tên hoặc số điện thoại" value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        {!rows ? <Empty>Đang tải…</Empty> : !rows.length ? <Empty>{q ? "Không có tài xế nào khớp." : filter === "active" ? "Chưa có tài xế nào. Hồ sơ được cấp mã kích hoạt ở mục Duyệt tài xế thì hiện ở đây." : "Không có tài xế nào ở mục này."}</Empty> : (
          <div className="stack"><div className="table-wrap"><table>
            <thead><tr><th>Tài xế</th><th>Điện thoại</th><th>Số GPLX</th><th>Đang</th><th className="num">Chuyến</th><th className="num">Đánh giá</th><th>Tài khoản</th><th /></tr></thead>
            <tbody>{rows.map((d) => (
              <tr key={d.driver_id}>
                <td><b>{d.full_name}</b>{d.fraud_strikes > 0 ? <div><Badge kind="bad">{d.fraud_strikes} vi phạm</Badge></div> : null}</td>
                <td data-l="Điện thoại"><PhoneButton userId={d.driver_id} masked={d.phone_masked} /></td>
                <td className="mono nowrap" data-l="Số GPLX">{d.license_number}</td>
                <td className="nowrap" data-l="Đang">{ONLINE[d.online_status] ?? d.online_status}</td>
                <td className="num" data-l="Chuyến">{d.total_trips}</td>
                <td className="num" data-l="Đánh giá">{d.total_trips ? Number(d.rating_avg).toLocaleString("vi-VN", { maximumFractionDigits: 1 }) : "—"}</td>
                <td data-l="Tài khoản"><Badge kind={ACCOUNT[d.account_status].kind}>{ACCOUNT[d.account_status].text}</Badge></td>
                <td><div className="actions one-line">{can("driver:profile:approve") ? <Button onClick={() => setFiles(d)}>Tệp hồ sơ</Button> : null}{can("driver:account:lock") ? <Button kind={d.account_status === "active" ? "danger" : "default"} onClick={() => void toggle(d)}>{d.account_status === "active" ? "Tạm khoá" : "Mở khoá"}</Button> : null}</div></td>
              </tr>
            ))}</tbody>
          </table></div></div>
        )}
      </Card>
      {files ? <FilesBox kind="driver" id={files.driver_id} title={`Hồ sơ của ${files.full_name}`} hint="Hợp đồng giấy, lý lịch, giấy khám sức khoẻ. Xoá tài khoản tài xế thì các tệp này cũng bị xoá." onClose={() => setFiles(null)} /> : null}
    </>
  );
}
