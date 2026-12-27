import { lz, tr } from "./i18n";
import type { LL } from "./route";
import type { ErrandType, Trip } from "./types";

export const ERRAND_NAME = lz(() => ({
  inspection: tr("Đăng kiểm"), maintenance: tr("Bảo dưỡng"), wash: tr("Rửa xe"), charging: tr("Sạc điện"),
} as Record<ErrandType, string>));

type ErrandTrip = Pick<Trip, "service" | "errand_type" | "stop_lat" | "stop_lng" | "stop_address" | "errand_arrived_at" | "errand_left_at" | "dropoff_lat" | "dropoff_lng" | "dropoff_address">;

export const isErrand = (t: { service?: string } | null | undefined): boolean => t?.service === "errand";

export const serviceName = (t: { service?: string; errand_type?: ErrandType | null }): string =>
  isErrand(t) && t.errand_type ? ERRAND_NAME[t.errand_type] : tr("GoAn Lái hộ");

export const tripPlace = (t: ErrandTrip): string | null => (isErrand(t) ? t.stop_address ?? null : t.dropoff_address);

export function stopOf(t: ErrandTrip): LL | null {
  if (isErrand(t)) return t.stop_lat != null && t.stop_lng != null ? { lat: t.stop_lat, lng: t.stop_lng } : null;
  return t.dropoff_lat != null && t.dropoff_lng != null ? { lat: t.dropoff_lat, lng: t.dropoff_lng } : null;
}

export function headingTo(t: ErrandTrip): LL | null {
  if (isErrand(t) && !t.errand_left_at) return stopOf(t);
  return t.dropoff_lat != null && t.dropoff_lng != null ? { lat: t.dropoff_lat, lng: t.dropoff_lng } : null;
}

export const atErrand = (t: ErrandTrip): boolean => isErrand(t) && !!t.errand_arrived_at && !t.errand_left_at;

export function errandWait(t: Pick<Trip, "errand_arrived_at" | "errand_tariff">, now: number, parse: (s: string) => Date): { waited: number; free: number; fee: number } {
  const free = t.errand_tariff?.free_minutes ?? 0;
  const waited = t.errand_arrived_at ? Math.max(0, Math.floor((now - parse(t.errand_arrived_at).getTime()) / 60000)) : 0;
  const billable = Math.max(0, Math.min(waited - free, t.errand_tariff?.max_minutes ?? 0));
  return { waited, free, fee: billable * Number(t.errand_tariff?.fee_per_minute ?? 0) };
}
