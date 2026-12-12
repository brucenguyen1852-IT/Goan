/**
 * Định dạng hiển thị. Backend trả tiền dưới dạng CHUỖI Decimal (xem CLAUDE.md) — không ép về
 * number để tính toán ở client; chỉ đổi sang số tại đúng lúc in ra màn hình.
 */
export function formatVnd(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(n)) return "—";
  return `${Math.round(n).toLocaleString("vi-VN")}đ`;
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

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "";
  return new Date(iso).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}`;
}

export const TIME_BAND_LABEL: Record<string, string> = {
  normal: "Giờ thường 06–21h",
  night: "Giờ đêm 21–06h",
  peak: "Cao điểm",
};

export const TRIP_STATUS_LABEL: Record<string, string> = {
  requested: "Vừa tạo",
  matching: "Đang tìm tài xế",
  matched: "Đã có tài xế",
  driver_arriving: "Tài xế đang đến",
  qr_verified: "Đã quét QR",
  in_progress: "Đang chạy",
  completed: "Hoàn tất",
  rated: "Đã đánh giá",
  cancelled_by_rider: "Khách huỷ",
  cancelled_by_driver: "Tài xế huỷ",
  no_driver_found: "Không có tài xế",
};

/** Khoảng cách đường chim bay (km) — chỉ dùng để hiển thị, KHÔNG dùng để tính cước. */
export function haversineKm(a: { lat: number; lng: number }, b: { lat: number; lng: number }): number {
  const r = (x: number) => (x * Math.PI) / 180;
  const dLat = r(b.lat - a.lat);
  const dLng = r(b.lng - a.lng);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(r(a.lat)) * Math.cos(r(b.lat)) * Math.sin(dLng / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}
