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

export async function fetchRoute(a: LL, b: LL): Promise<LL[]> {
  try {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), 4000);
    const r = await fetch(`${OSRM}/route/v1/driving/${a.lng},${a.lat};${b.lng},${b.lat}?overview=full&geometries=geojson`, { signal: ctl.signal });
    clearTimeout(t);
    const j = await r.json();
    const coords: [number, number][] = j.routes?.[0]?.geometry?.coordinates ?? [];
    if (coords.length >= 2) return coords.map(([lng, lat]) => ({ lat, lng }));
  } catch {
    /* rơi về đường thẳng */
  }
  return [a, b];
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
