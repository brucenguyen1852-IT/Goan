import { tr, lz } from "./i18n";
/**
 * Định dạng hiển thị. Backend trả tiền dưới dạng CHUỖI Decimal (xem CLAUDE.md) — không ép về
 * number để tính toán ở client; chỉ đổi sang số tại đúng lúc in ra màn hình.
 */
export function formatVnd(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(n)) return "—";
  // Tự chèn dấu chấm hàng nghìn: không phụ thuộc Intl của từng máy (Hermes/Android cũ).
  const r = Math.round(n);
  return tr("{0}{1}đ", r < 0 ? "−" : "", String(Math.abs(r)).replace(/\B(?=(\d{3})+(?!\d))/g, "."));
}

export function formatKm(km: string | number | null | undefined): string {
  if (km === null || km === undefined) return "—";
  const n = Number(km);
  if (n < 1) return `${Math.round(n * 1000)} m`;
  return `${n.toFixed(1).replace(".", ",")} km`;
}

export function formatPhone(phone: string): string {
  const d = phone.replace(/\D/g, "");
  return d.length === 10 ? `${d.slice(0, 4)} ${d.slice(4, 7)} ${d.slice(7)}` : phone;
}

/** Chuẩn hoá về dạng 0xxxxxxxxx; trả null nếu không phải số di động Việt Nam hợp lệ. */
export function normalizePhone(input: string): string | null {
  let d = input.replace(/\D/g, "");
  if (d.startsWith("84")) d = `0${d.slice(2)}`;
  return /^0\d{9}$/.test(d) ? d : null;
}

/**
 * Máy chủ lưu giờ UTC; với SQLite chuỗi trả về không kèm múi giờ ("2026-12-12T17:56:00").
 * Thiếu múi giờ thì hiểu là UTC, nếu không trình duyệt coi là giờ địa phương và lệch 7 tiếng.
 */
export function parseServerDate(iso: string): Date {
  return new Date(/[zZ]|[+-]\d{2}:?\d{2}$/.test(iso) ? iso : `${iso}Z`);
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "";
  // Tự cộng 7 giờ thay vì dùng Intl timeZone: Hermes trên một số máy Android không hỗ trợ tuỳ chọn này.
  const d = new Date(parseServerDate(iso).getTime() + 7 * 3600_000);
  return `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "";
  // Giờ Việt Nam (UTC+7) cố định, không đổi theo múi giờ máy.
  const d = new Date(parseServerDate(iso).getTime() + 7 * 3600_000);
  const day = `${String(d.getUTCDate()).padStart(2, "0")}/${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
  // Khác năm thì phải ghi năm: thẻ quà hạn đúng một năm từng hiện như hết hạn ngay hôm nay.
  return d.getUTCFullYear() === new Date(Date.now() + 7 * 3600_000).getUTCFullYear() ? day : `${day}/${d.getUTCFullYear()}`;
}


export const TIME_BAND_LABEL: Record<string, string> = lz(() => ({
  normal: tr("Giờ thường 06–21h"),
  night: tr("Giờ đêm 21–06h"),
  peak: tr("Cao điểm"),
}));

export const TRIP_STATUS_LABEL: Record<string, string> = lz(() => ({
  requested: tr("Vừa tạo"),
  matching: tr("Đang tìm tài xế"),
  matched: tr("Đã có tài xế"),
  driver_arriving: tr("Tài xế đang đến"),
  qr_verified: tr("Đã quét QR"),
  in_progress: tr("Đang chạy"),
  completed: tr("Hoàn tất"),
  rated: tr("Đã đánh giá"),
  cancelled_by_rider: tr("Khách huỷ"),
  cancelled_by_driver: tr("Tài xế huỷ"),
  no_driver_found: tr("Không có tài xế"),
}));

/** Khoảng cách đường chim bay (km) — chỉ dùng để hiển thị, KHÔNG dùng để tính cước. */
export function haversineKm(a: { lat: number; lng: number }, b: { lat: number; lng: number }): number {
  const r = (x: number) => (x * Math.PI) / 180;
  const dLat = r(b.lat - a.lat);
  const dLng = r(b.lng - a.lng);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(r(a.lat)) * Math.cos(r(b.lat)) * Math.sin(dLng / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}

/** Số tiền khách thực trả: cước gộp trừ khuyến mãi (phần giảm do nền tảng chịu). */
export function paidAmount(t: { final_fare: string | null; estimated_fare?: string | null; discount_amount?: string }): number {
  const gross = Number(t.final_fare ?? t.estimated_fare ?? 0);
  return Math.max(0, gross - Number(t.discount_amount ?? 0));
}

/** Tên ngắn của parseServerDate cho mã giao diện. */
export const parseTs = (iso: string) => parseServerDate(iso);
