import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/api/client";
import { Head } from "@/components/Head";
import { when } from "@/lib";
import { Badge, Card, Empty, ErrorText, Table } from "@goan/ui";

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
  [/parties\/[^/]+\/paid/, "Nhận tiền gói tiệc"], [/parties\/[^/]+\/refund/, "Hoàn tiền gói tiệc"], [/parties\/[^/]+\/void/, "Huỷ gói tiệc"], [/PUT.*ops\/parties/, "Sửa gói tiệc"], [/parties\/[^/]+\/drop/, "Khách bỏ gói tiệc chưa trả tiền"], [/ops\/parties/, "Tạo gói tiệc"],
  [/auth\/login/, "Đăng nhập"], [/auth\/logout/, "Đăng xuất"], [/auth\/password/, "Đổi mật khẩu"], [/auth\/devices/, "Quên các máy đã nhớ"], [/auth\/(handoff|redeem)/, "Sang phòng khác"], [/auth\/refresh/, "Gia hạn phiên"],
  [/approvals\/[^/]+\/approve/, "Duyệt yêu cầu"], [/approvals\/[^/]+\/reject/, "Không duyệt yêu cầu"], [/approvals\/[^/]+\/cancel/, "Rút yêu cầu"], [/ops\/approvals/, "Gửi yêu cầu duyệt"],
  [/ops\/calls/, "Cuộc gọi với tài xế"],
  [/tickets\/[^/]+\/claim/, "Nhận phiếu hỗ trợ"], [/tickets\/[^/]+\/reply/, "Trả lời phiếu hỗ trợ"], [/tickets\/[^/]+\/note/, "Ghi chú phiếu hỗ trợ"], [/tickets\/[^/]+\/transfer/, "Chuyển phiếu hỗ trợ"], [/tickets\/[^/]+\/resolve/, "Đóng phiếu hỗ trợ"], [/tickets\/[^/]+\/reopen/, "Mở lại phiếu hỗ trợ"], [/support\/tickets/, "Mở phiếu cho người gọi"], [/canned-responses/, "Sửa mẫu trả lời"], [/support\/presence/, "Bật tắt trực"],
  [/video-call/, "Gọi video tài xế"], [/video-verified/, "Xác nhận giấy tờ khớp"], [/\/appointment/, "Hẹn lên văn phòng"], [/checklist/, "Đánh dấu thủ tục"], [/portrait/, "Ảnh chân dung văn phòng"], [/\/vneid/, "Đối chiếu VNeID"], [/issue-code/, "Cấp mã kích hoạt"], [/request-changes/, "Yêu cầu bổ sung hồ sơ"], [/driver-applications\/[^/]+\/reject/, "Từ chối hồ sơ"],
  [/drivers\/[^/]+\/lock/, "Khoá tài xế"], [/drivers\/[^/]+\/unlock/, "Mở khoá tài xế"], [/drivers\/[^/]+\/approve/, "Duyệt tài xế"], [/drivers\/[^/]+\/reject/, "Từ chối tài xế"],
  [/customers\/[^/]+\/lock/, "Khoá khách"], [/customers\/[^/]+\/unlock/, "Mở khoá khách"], [/reveal-pii/, "Xem số điện thoại đầy đủ"], [/\/erase/, "Xoá tài khoản theo yêu cầu"],
  [/(desk-assign|assign-driver)/, "Gán tài xế cho chuyến"], [/desk-release/, "Đổi tài xế của chuyến"], [/trips\/[^/]+\/(desk-)?cancel/, "Huỷ chuyến hộ khách"], [/alerts\/[^/]+\/acknowledge/, "Nhận SOS"], [/alerts\/[^/]+\/resolve/, "Đóng SOS"], [/(risk\/queue|review-queue)/, "Xử lý nghi gian lận"],
  [/staff\/[^/]+\/roles/, "Đổi vai trò nhân viên"], [/reset-access/, "Cấp lại đăng nhập"], [/forget-devices/, "Quên máy của nhân viên"], [/staff\/[^/]+\/unlock/, "Mở khoá đăng nhập nhân viên"], [/staff\/[^/]+\/deactivate/, "Cho nhân viên nghỉ"], [/staff\/[^/]+\/reactivate/, "Cho nhân viên làm lại"], [/ops\/staff$/, "Thêm nhân viên"],
  [/pricing\/editors/, "Sửa người được đổi giá"], [/pricing\/preview/, "Tính thử giá"], [/tables\/[^/]+\/publish/, "Xuất bản bảng giá"], [/tables\/[^/]+\/retire/, "Ngừng bảng giá"], [/DELETE.*pricing/, "Xoá bảng giá nháp"], [/pricing/, "Soạn bảng giá"],
  [/promotions\/[^/]+\/approve/, "Duyệt voucher"], [/promotions\/[^/]+\/reject/, "Không duyệt voucher"], [/promotions\/[^/]+\/deactivate/, "Ngừng voucher"], [/promotions\/[^/]+\/featured/, "Đưa voucher lên trang chủ"], [/DELETE.*promotions/, "Xoá voucher"], [/PUT.*promotions/, "Sửa voucher"], [/promotions/, "Tạo voucher"],
  [/DELETE.*\/portal/, "Thu hồi cổng của quán"], [/\/portal/, "Tạo cổng cho quán"], [/qr-points/, "Sửa mã QR quán"], [/DELETE.*venue-banners\/[^/]+$/, "Xoá banner quán"], [/venue-banners/, "Sửa banner quán"],
  [/drivers\/[^/]+\/settle/, "Ghi tài xế nộp nợ"], [/loose-transfers\/[^/]+\/match/, "Gắn tiền về đúng người"], [/loose-transfers\/[^/]+\/close/, "Xử lý tiền về chưa khớp"], [/commission-paid/, "Trả hoa hồng quán"], [/payouts\/[^/]+\/paid/, "Chuyển tiền rút ví"], [/reconciliation/, "Chạy đối soát"],
  [/company\/attendance/, "Chấm công"], [/DELETE.*payslips/, "Xoá phiếu lương"], [/payslips\/[^/]+\/pay/, "Trả lương"], [/payslips\/preview/, "Tính thử lương"], [/payslips/, "Lập phiếu lương"], [/payroll\/[^/]+\/build/, "Tính lương cả tháng"], [/POST.*employees/, "Thêm hồ sơ nhân viên"], [/employees/, "Sửa hồ sơ nhân viên"],
  [/bank-lines\/[^/]+\/entry/, "Ghi phiếu từ sao kê"], [/bank-lines/, "Sửa dòng sao kê"], [/funds\/[^/]+\/statement/, "Nhập sao kê"], [/POST.*company\/funds/, "Thêm quỹ"], [/company\/funds/, "Sửa quỹ"], [/company\/transfers/, "Chuyển quỹ"],
  [/bills\/[^/]+\/pay/, "Trả hoá đơn"], [/bills\/[^/]+\/void/, "Huỷ khoản công nợ"], [/company\/bills/, "Ghi khoản công nợ"], [/entries\/[^/]+\/void/, "Huỷ phiếu thu chi"], [/company\/entries/, "Ghi phiếu thu chi"],
  [/invoices\/from-commission/, "Lập hoá đơn từ hoa hồng"], [/invoices\/[^/]+\/check/, "Kiểm tra hoá đơn"], [/invoices\/[^/]+\/fix/, "Điều chỉnh hoá đơn"], [/invoices\/[^/]+\/send/, "Gửi hoá đơn đi xuất"], [/invoices\/[^/]+\/settle/, "Chốt tay hoá đơn"], [/DELETE.*invoices/, "Xoá hoá đơn nháp"], [/PUT.*invoices/, "Sửa hoá đơn nháp"], [/company\/invoices/, "Soạn hoá đơn"],
  [/periods\/[^/]+\/close/, "Khoá sổ tháng"], [/periods\/[^/]+\/reopen/, "Mở lại sổ tháng"], [/tax-years/, "Chọn cách tính thuế"],
  [/requests\/[^/]+\/approve/, "Duyệt đề xuất"], [/requests\/[^/]+\/reject/, "Không duyệt đề xuất"], [/requests\/[^/]+\/cancel/, "Rút đề xuất"], [/requests\/[^/]+\/pay/, "Chi tiền theo đề xuất"], [/company\/requests/, "Gửi đề xuất"],
  [/DELETE.*company\/files/, "Xoá tệp"], [/company\/files/, "Tải tệp lên"], [/POST.*company\/documents/, "Thêm giấy tờ"], [/company\/documents/, "Sửa giấy tờ"],
  [/DELETE.*company\/tasks/, "Xoá việc"], [/PUT.*company\/tasks/, "Cập nhật việc"], [/company\/tasks/, "Thêm việc"], [/DELETE.*company\/leads/, "Xoá nơi chào mời"], [/PUT.*company\/leads/, "Cập nhật nơi chào mời"], [/company\/leads/, "Thêm nơi chào mời"],
  [/campaigns\/[^/]+\/approve/, "Duyệt tin gửi khách"], [/campaigns\/[^/]+\/reject/, "Không duyệt tin gửi khách"], [/campaigns\/[^/]+\/stop/, "Dừng tin gửi khách"], [/campaigns\/[^/]+\/submit/, "Trình tin gửi khách"], [/campaigns/, "Soạn tin gửi khách"],
  [/DELETE.*marketing\/banners/, "Xoá banner trang chủ"], [/PUT.*marketing\/banners/, "Sửa banner trang chủ"], [/marketing\/banners/, "Thêm banner trang chủ"], [/marketing\/channels/, "Sửa kênh marketing"], [/links\/[^/]+\/close/, "Đóng link quảng bá"], [/marketing\/links/, "Tạo link quảng bá"], [/notices\/[^/]+\/stop/, "Gỡ tin trên website"], [/notices/, "Đăng tin lên website"], [/posts\/photo/, "Tải ảnh bài đăng"], [/posts\/starter/, "Nạp lịch bài mẫu"], [/posts\/[^/]+\/posted/, "Ghi bài đã đăng tay"], [/DELETE.*marketing\/posts/, "Xoá bài đăng"], [/PUT.*marketing\/posts/, "Sửa bài đăng"], [/marketing\/posts/, "Soạn bài đăng"],
  [/app-links/, "Đổi link tải app"],
];
const what = (action: string) => WHAT.find(([re]) => re.test(action))?.[1] ?? action;

export function AuditPage() {
  const [rows, setRows] = useState<AuditRow[] | null>(null);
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
      setRows((prev) => [...(prev ?? []), ...asList<AuditRow>(page.items)]);
      setCursor(page.next_cursor);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải thêm được");
    } finally {
      more.current = false;
    }
  }

  return (
    <>
      <Head note="Mọi việc nhân viên đã làm, mới nhất ở trên" />
      <ErrorText>{error}</ErrorText>
      <Card>
        <div className="tools">
          <select aria-label="Nhân viên" value={staffId} onChange={(e) => setStaffId(e.target.value)}>
            <option value="">Mọi nhân viên</option>
            {staff.map((x) => <option key={x.id} value={x.id}>{x.full_name}</option>)}
          </select>
        </div>
        {rows === null ? (error ? null : <Empty>Đang tải…</Empty>) : !rows.length ? <Empty>Chưa có bản ghi nào.</Empty> : (
          <Table head={["Lúc", "Nhân viên", "Đã làm", "Kết quả", "Lý do", "Từ máy"]}>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="nowrap">{when(r.created_at)}</td>
                <td>{r.actor_name ?? "Không rõ"}</td>
                <td title={r.action}><b>{what(r.action)}</b></td>
                <td><Badge kind={r.status_code < 400 ? "ok" : "bad"}>{r.status_code < 400 ? "Xong" : r.status_code === 403 ? "Không có quyền" : "Không thành"}</Badge></td>
                <td>{r.reason}</td>
                <td className="muted nowrap">{r.ip_address}</td>
              </tr>
            ))}
          </Table>
        )}
        {cursor ? <button type="button" className="more" onClick={() => void loadMore()}>Xem thêm</button> : null}
      </Card>
    </>
  );
}
