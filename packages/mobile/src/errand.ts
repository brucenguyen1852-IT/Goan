import { useEffect, useMemo, useState } from "react";
import { lz, tr } from "./i18n";
import type { LL } from "./route";
import type { ErrandType, Hire, Trip } from "./types";

export const ERRAND_NAME = lz(() => ({
  inspection: tr("Đăng kiểm"), maintenance: tr("Bảo dưỡng"), wash: tr("Rửa xe"), charging: tr("Sạc điện"),
} as Record<ErrandType, string>));

type ErrandTrip = Pick<Trip, "service" | "errand_type" | "stop_lat" | "stop_lng" | "stop_address" | "errand_arrived_at" | "errand_left_at" | "dropoff_lat" | "dropoff_lng" | "dropoff_address" | "pickup_lat" | "pickup_lng">;

export const isErrand = (t: { service?: string } | null | undefined): boolean => t?.service === "errand";

export const isHourly = (t: { service?: string } | null | undefined): boolean => t?.service === "hourly";

export const hoursName = (minutes: number): string => tr("{0} giờ", minutes / 60);

export const serviceName = (t: { service?: string; errand_type?: ErrandType | null; errand_overnight?: boolean; hire?: Hire | null; hire_minutes?: number | null }): string =>
  isHourly(t) ? tr("Thuê {0} giờ", (t.hire?.minutes ?? t.hire_minutes ?? 0) / 60)
  : t.errand_overnight ? tr("Sạc xe qua đêm")
  : isErrand(t) && t.errand_type ? ERRAND_NAME[t.errand_type] : tr("GoAn Lái hộ");

export const workName = (t: { errand_type?: ErrandType | null }): string => (t.errand_type ? ERRAND_NAME[t.errand_type].toLowerCase() : "");

const sameSpot = (t: Pick<Trip, "pickup_lat" | "pickup_lng" | "dropoff_lat" | "dropoff_lng">): boolean => t.pickup_lat === t.dropoff_lat && t.pickup_lng === t.dropoff_lng;

export const tripPlace = (t: ErrandTrip): string | null => (isErrand(t) ? t.stop_address ?? null : isHourly(t) && sameSpot(t) ? tr("Về lại chỗ đón") : t.dropoff_address);

export const tripTitle = (t: ErrandTrip & Pick<Trip, "errand_overnight" | "hire">): string =>
  isHourly(t) ? serviceName(t) : isErrand(t) ? `${serviceName(t)}, ${tripPlace(t) ?? ""}` : t.dropoff_address ?? tr("Chuyến lái hộ");

export function spanText(minutes: number): string {
  const h = Math.floor(minutes / 60), m = minutes % 60;
  return !h ? tr("{0} phút", m) : m ? tr("{0} giờ {1} phút", h, m) : tr("{0} giờ", h);
}

export function useHire(hire: Hire | null | undefined): { used: number; left: number; over: number; fee: number } | null {
  const got = useMemo(() => Date.now(), [hire]);
  const [now, setNow] = useState(got);
  useEffect(() => {
    if (!hire?.running) return;
    const t = setInterval(() => setNow(Date.now()), 15_000);
    return () => clearInterval(t);
  }, [hire?.running]);
  if (!hire) return null;
  const used = Math.ceil((hire.elapsed_seconds + (hire.running ? Math.max(0, now - got) / 1000 : 0)) / 60);
  const over = Math.max(0, Math.min(used - hire.minutes, hire.overtime_max_minutes));
  return { used, left: Math.max(0, hire.minutes - used), over, fee: over * Number(hire.overtime_per_minute) };
}

export function stopOf(t: ErrandTrip): LL | null {
  if (isErrand(t)) return t.stop_lat != null && t.stop_lng != null ? { lat: t.stop_lat, lng: t.stop_lng } : null;
  return t.dropoff_lat != null && t.dropoff_lng != null && !(isHourly(t) && sameSpot(t)) ? { lat: t.dropoff_lat, lng: t.dropoff_lng } : null;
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
