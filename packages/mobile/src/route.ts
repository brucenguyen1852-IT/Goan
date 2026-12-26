/**
 * Đường đi theo đường bộ. Backend trả `route_polyline` dạng "lat,lng;lat,lng;…" (OSRM/OpenStreetMap);
 * chặng tài xế → điểm đón thì app tự hỏi OSRM. Mất mạng thì dùng đường thẳng, app vẫn chạy.
 */
import { haversineKm } from "./format";

export type LL = { lat: number; lng: number };

const OSRM = process.env.EXPO_PUBLIC_OSRM_URL ?? "https://router.project-osrm.org";

export function parsePolyline(s?: string | null): LL[] {
  if (!s) return [];
  return s
    .split(";")
    .map((p) => p.split(",").map(Number))
    .filter((p): p is [number, number] => p.length === 2 && p.every(Number.isFinite))
    .map(([lat, lng]) => ({ lat, lng }));
}

export function toCoords(points: LL[]) {
  return points.map((p) => ({ latitude: p.lat, longitude: p.lng }));
}

export interface RouteInfo { points: LL[]; km: number; min: number; road: boolean }

export async function fetchRoute(a: LL, b: LL): Promise<LL[]> {
  return (await fetchRouteInfo(a, b)).points;
}

/** Đường đi kèm quãng đường và số phút. `road: false` = không hỏi được đường, chỉ là ước lượng thẳng. */
export async function fetchRouteInfo(a: LL, b: LL): Promise<RouteInfo> {
  try {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), 4000);
    const r = await fetch(`${OSRM}/route/v1/driving/${a.lng},${a.lat};${b.lng},${b.lat}?overview=full&geometries=geojson`, { signal: ctl.signal });
    clearTimeout(t);
    const j = await r.json();
    const coords: [number, number][] = j.routes?.[0]?.geometry?.coordinates ?? [];
    if (coords.length >= 2) {
      // Cộng 25% cho đèn đỏ và đường nội đô, cùng cách tính với máy chủ.
      return { points: coords.map(([lng, lat]) => ({ lat, lng })), km: j.routes[0].distance / 1000, min: Math.max(1, (j.routes[0].duration * 1.25) / 60), road: true };
    }
  } catch {
    /* rơi về đường thẳng */
  }
  const km = haversineKm(a, b) * 1.3;
  return { points: [a, b], km, min: Math.max(1, (km / 22) * 60), road: false };
}

/** Cắt đường tại chỗ xe đang ở: phần đã đi, phần còn lại, và xe lệch khỏi đường bao nhiêu mét. */
export function splitRoute(points: LL[], pos: LL): { done: LL[]; left: LL[]; offM: number; leftKm: number } {
  if (points.length < 2) return { done: [], left: points, offM: Infinity, leftKm: 0 };
  const kx = 111320 * Math.cos((pos.lat * Math.PI) / 180), ky = 110540;
  let best = { d: Infinity, i: 0, at: points[0]! };
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i]!, b = points[i + 1]!;
    const ax = (a.lng - pos.lng) * kx, ay = (a.lat - pos.lat) * ky, bx = (b.lng - pos.lng) * kx, by = (b.lat - pos.lat) * ky;
    const len = (bx - ax) ** 2 + (by - ay) ** 2;
    const t = len ? Math.max(0, Math.min(1, -(ax * (bx - ax) + ay * (by - ay)) / len)) : 0;
    const d = Math.hypot(ax + t * (bx - ax), ay + t * (by - ay));
    if (d < best.d) best = { d, i, at: { lat: a.lat + (b.lat - a.lat) * t, lng: a.lng + (b.lng - a.lng) * t } };
  }
  const left = [best.at, ...points.slice(best.i + 1)];
  let leftKm = 0;
  for (let i = 1; i < left.length; i++) leftKm += haversineKm(left[i - 1]!, left[i]!);
  return { done: [...points.slice(0, best.i + 1), best.at], left, offM: best.d, leftKm };
}

/** Chia đường thành n điểm cách đều theo quãng đường (dùng cho giả lập xe chạy). */
export function resample(points: LL[], n: number): LL[] {
  if (points.length < 2) return points;
  const seg: number[] = [];
  let total = 0;
  for (let i = 1; i < points.length; i++) {
    const d = haversineKm(points[i - 1]!, points[i]!);
    seg.push(d);
    total += d;
  }
  if (total === 0) return [points[points.length - 1]!];
  const out: LL[] = [];
  for (let k = 1; k <= n; k++) {
    let target = (total * k) / n;
    let i = 0;
    while (i < seg.length - 1 && target > seg[i]!) target -= seg[i++]!;
    const f = seg[i] === 0 ? 1 : Math.min(1, target / seg[i]!);
    const a = points[i]!, b = points[i + 1]!;
    out.push({ lat: a.lat + (b.lat - a.lat) * f, lng: a.lng + (b.lng - a.lng) * f });
  }
  return out;
}
