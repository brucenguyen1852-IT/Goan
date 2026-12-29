import { tr, lz } from "./i18n";
export function formatVnd(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(n)) return "—";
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

export function normalizePhone(input: string): string | null {
  let d = input.replace(/\D/g, "");
  if (d.startsWith("84")) d = `0${d.slice(2)}`;
  return /^0\d{9}$/.test(d) ? d : null;
}

export function parseServerDate(iso: string): Date {
  return new Date(/[zZ]|[+-]\d{2}:?\d{2}$/.test(iso) ? iso : `${iso}Z`);
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(parseServerDate(iso).getTime() + 7 * 3600_000);
  return `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(parseServerDate(iso).getTime() + 7 * 3600_000);
  const day = `${String(d.getUTCDate()).padStart(2, "0")}/${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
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

export function haversineKm(a: { lat: number; lng: number }, b: { lat: number; lng: number }): number {
  const r = (x: number) => (x * Math.PI) / 180;
  const dLat = r(b.lat - a.lat);
  const dLng = r(b.lng - a.lng);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(r(a.lat)) * Math.cos(r(b.lat)) * Math.sin(dLng / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}

export function paidAmount(t: { final_fare: string | null; estimated_fare?: string | null; discount_amount?: string }): number {
  const gross = Number(t.final_fare ?? t.estimated_fare ?? 0);
  return Math.max(0, gross - Number(t.discount_amount ?? 0));
}

export const parseTs = (iso: string) => parseServerDate(iso);

export const dayText = (iso: string | null | undefined) => (iso ? iso.split("-").reverse().join("/") : "");
export const typeDay = (v: string) => { const d = v.replace(/\D/g, "").slice(0, 8); return [d.slice(0, 2), d.slice(2, 4), d.slice(4)].filter(Boolean).join("/"); };
export function dayToIso(v: string): string | null {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(v);
  if (!m) return null;
  const iso = `${m[3]}-${m[2]}-${m[1]}`;
  const d = new Date(`${iso}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().startsWith(iso) ? iso : null;
}
