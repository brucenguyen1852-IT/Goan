export const ROLE_LABEL: Record<string, string> = { super_admin: "Boss", call_center: "Tổng đài", hr: "Nhân sự", accountant: "Kế toán", sales: "Kinh doanh", marketing: "Marketing" };
export const TEAM_LABEL: Record<string, string> = { cs: "Tổng đài", driver_ops: "Nhân sự", finance: "Boss", risk: "Boss" };

export const TRIP_STATUS: Record<string, string> = {
  requested: "Mới đặt",
  matching: "Đang tìm tài xế",
  matched: "Đã có tài xế",
  driver_arriving: "Tài xế đang tới",
  qr_verified: "Đã quét mã",
  in_progress: "Đang chở",
  completed: "Hoàn thành",
  rated: "Đã đánh giá",
  cancelled_by_rider: "Khách huỷ",
  cancelled_by_driver: "Tài xế huỷ",
  no_driver_found: "Không có tài xế",
};

export const utc = (s: string) => new Date(/Z$|[+-]\d\d:\d\d$/.test(s) ? s : `${s}Z`);

export const when = (s: string | null | undefined) =>
  s ? `${utc(s).toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit" })}, ${utc(s).toLocaleDateString("en-GB", { timeZone: "Asia/Ho_Chi_Minh", day: "2-digit", month: "2-digit" })}` : "—";

export function ago(s: string): string {
  const m = Math.max(0, Math.round((Date.now() - utc(s).getTime()) / 60_000));
  if (m < 1) return "vừa xong";
  if (m < 60) return `${m} phút`;
  if (m < 48 * 60) return `${Math.floor(m / 60)} giờ`;
  return `${Math.floor(m / 1440)} ngày`;
}

export const vnd = (v: string | number | null | undefined) => (v == null || v === "" ? "—" : `${(Math.round(Number(v)) || 0).toLocaleString("vi-VN")}đ`);
export const message = (e: unknown, fallback = "Thao tác thất bại") => (e instanceof Error ? e.message : fallback);
