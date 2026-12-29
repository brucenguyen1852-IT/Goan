import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/api/client";
import { when } from "@/lib";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";

function asList<T>(value: unknown): T[] {
  return Array.isArray(value) ? (value as T[]) : [];
}

interface AuditRow {
  id: string;
  actor_role: string | null;
  actor_name: string | null;
  action: string;
  status_code: number;
  resource_type: string | null;
  resource_id: string | null;
  ip_address: string | null;
  reason: string | null;
  created_at: string;
}

const WHAT: [RegExp, string][] = [
  [/auth\/login/, "Đăng nhập"], [/auth\/logout/, "Đăng xuất"], [/auth\/password/, "Đổi mật khẩu"],
  [/tickets\/[^/]+\/claim/, "Nhận phiếu"], [/tickets\/[^/]+\/reply/, "Trả lời phiếu"], [/tickets\/[^/]+\/note/, "Ghi chú phiếu"], [/tickets\/[^/]+\/transfer/, "Chuyển phiếu"], [/tickets\/[^/]+\/resolve/, "Đóng phiếu"], [/tickets\/[^/]+\/reopen/, "Mở lại phiếu"], [/support\/tickets$/, "Mở phiếu cho người gọi"], [/support\/presence/, "Bật tắt trực"], [/canned/, "Sửa mẫu trả lời"],
  [/video-call/, "Gọi video tài xế"], [/video-verified/, "Xác nhận giấy tờ khớp"], [/\/appointment/, "Hẹn lên văn phòng"], [/checklist/, "Đánh dấu thủ tục"], [/portrait/, "Ảnh chân dung văn phòng"], [/\/vneid/, "Đối chiếu VNeID"], [/issue-code/, "Cấp mã kích hoạt"], [/request-changes/, "Yêu cầu bổ sung hồ sơ"], [/driver-applications\/[^/]+\/reject/, "Từ chối hồ sơ"],
  [/drivers\/[^/]+\/lock/, "Khoá tài xế"], [/drivers\/[^/]+\/unlock/, "Mở khoá tài xế"], [/reveal-pii/, "Xem số điện thoại đầy đủ"], [/\/erase/, "Xoá tài khoản khách"],
  [/desk-assign/, "Gán tài xế cho chuyến"], [/desk-cancel/, "Huỷ chuyến hộ khách"], [/alerts\/[^/]+\/acknowledge/, "Nhận SOS"], [/alerts\/[^/]+\/resolve/, "Đóng SOS"], [/risk\/queue/, "Xử lý nghi gian lận"],
  [/staff\/[^/]+\/roles/, "Đổi vai trò nhân viên"], [/reset-access/, "Cấp lại đăng nhập"], [/staff\/[^/]+\/deactivate/, "Cho nhân viên nghỉ"], [/staff\/[^/]+\/reactivate/, "Cho nhân viên làm lại"], [/ops\/staff$/, "Thêm nhân viên"],
  [/pricing/, "Sửa bảng giá"], [/promotions/, "Sửa voucher"], [/qr-points/, "Sửa mã QR quán"], [/finance/, "Sửa công nợ"], [/app-links/, "Đổi link tải app"],
];
const what = (action: string) => WHAT.find(([re]) => re.test(action))?.[1] ?? action;

export function AuditPage() {
  const [rows, setRows] = useState<AuditRow[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [staffId, setStaffId] = useState("");
  const [staff, setStaff] = useState<{ id: string; full_name: string }[]>([]);
  useEffect(() => { api.get<{ id: string; full_name: string }[]>("/ops/staff?include_inactive=true").then(setStaff).catch(() => setStaff([])); }, []);
  const [error, setError] = useState("");

  const turn = useRef(0);
  const more = useRef(false);
  const load = useCallback(async () => {
    const mine = ++turn.current;
    try {
      const query = new URLSearchParams({ limit: "50", staff_only: "true" });
      if (staffId) query.set("actor_staff_id", staffId);
      const page = await api.get<{ items: AuditRow[]; next_cursor: string | null }>(
        `/ops/audit-logs?${query}`,
      );
      if (mine !== turn.current) return;
      setRows(asList<AuditRow>(page.items));
      setCursor(page.next_cursor);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không đọc được nhật ký");
    }
  }, [staffId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function loadMore() {
    if (!cursor || more.current) return;
    more.current = true;
    const mine = turn.current;
    const query = new URLSearchParams({ limit: "50", staff_only: "true", cursor });
    if (staffId) query.set("actor_staff_id", staffId);
    try {
      const page = await api.get<{ items: AuditRow[]; next_cursor: string | null }>(`/ops/audit-logs?${query}`);
      if (mine !== turn.current) return;
      setRows((prev) => [...prev, ...asList<AuditRow>(page.items)]);
      setCursor(page.next_cursor);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải thêm được");
    } finally {
      more.current = false;
    }
  }

  return (
    <Card
      title="Việc nhân viên đã làm"
      action={
        <select aria-label="Nhân viên" value={staffId} onChange={(e) => setStaffId(e.target.value)}>
          <option value="">Mọi nhân viên</option>
          {staff.map((x) => <option key={x.id} value={x.id}>{x.full_name}</option>)}
        </select>
      }
    >
      <ErrorText>{error}</ErrorText>
      {rows.length === 0 ? (
        <Empty>Chưa có bản ghi nào.</Empty>
      ) : (
        <>
          <Table head={["Lúc", "Ai", "Làm gì", "Kết quả", "Lý do", "Từ máy"]}>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="nowrap">{when(r.created_at)}</td>
                <td>{r.actor_name ?? "Không rõ"}</td>
                <td title={r.action}>{what(r.action)}</td>
                <td><Badge kind={r.status_code < 400 ? "ok" : "bad"}>{r.status_code < 400 ? "Xong" : r.status_code === 403 ? "Không có quyền" : "Không thành"}</Badge></td>
                <td>{r.reason ?? "—"}</td>
                <td className="mono small">{r.ip_address ?? "—"}</td>
              </tr>
            ))}
          </Table>
          {cursor && <Button onClick={() => void loadMore()}>Tải thêm</Button>}
        </>
      )}
    </Card>
  );
}
