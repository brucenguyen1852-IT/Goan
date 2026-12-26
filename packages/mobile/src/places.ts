import * as Location from "expo-location";
import { Platform } from "react-native";
import { tr } from "./i18n";
/**
 * Tìm địa chỉ thật bằng OpenStreetMap (Nominatim) — chạy được trên iOS, Android và trình duyệt.
 * Dùng cho bản demo và giai đoạn đầu; lên production thay bằng Goong/Mapbox Places (có SLA,
 * dữ liệu số nhà Việt Nam tốt hơn) — chỉ cần đổi hai hàm dưới, màn hình không đổi.
 */
import { CITY_CENTER } from "./demo";

export interface FoundPlace { lat: number; lng: number; name: string; address: string }

/** Vùng phục vụ hiện tại: Đà Nẵng và Hội An (minLon, minLat, maxLon, maxLat). */
export const SERVICE_BBOX = [107.85, 15.75, 108.45, 16.25] as const;

const BASE = "https://nominatim.openstreetmap.org";

function shorten(display: string): { name: string; address: string } {
  const parts = display.split(",").map((s) => s.trim()).filter((s) => s && !/^\d{5,6}$/.test(s) && s !== "Việt Nam");
  return { name: parts[0] ?? display, address: parts.slice(1, 4).join(", ") };
}

interface PhotonFeature {
  geometry: { coordinates: [number, number] };
  properties: { name?: string; housenumber?: string; street?: string; district?: string; locality?: string; city?: string; state?: string; countrycode?: string };
}

/** Photon (komoot) — cũng là dữ liệu OpenStreetMap, cho phép gọi thẳng từ trình duyệt. */
async function searchPhoton(query: string, near?: { lat: number; lng: number }, local = false): Promise<FoundPlace[]> {
  const params = new URLSearchParams({ q: query, limit: "10" });
  if (local) params.set("bbox", SERVICE_BBOX.join(","));
  if (near) {
    params.set("lat", String(near.lat));
    params.set("lon", String(near.lng));
  }
  const res = await fetch(`https://photon.komoot.io/api/?${params}`);
  if (!res.ok) throw new Error(String(res.status));
  const data = (await res.json()) as { features: PhotonFeature[] };
  return data.features
    .filter((f) => (f.properties.countrycode ?? "VN").toUpperCase() === "VN")
    .slice(0, 8)
    .map((f) => {
      const p = f.properties;
      const street = [p.housenumber, p.street].filter(Boolean).join(" ");
      const name = p.name ?? (street || query);
      const address = [p.name ? street : "", p.district ?? p.locality, p.city ?? p.state].filter(Boolean).join(", ");
      return { lat: f.geometry.coordinates[1], lng: f.geometry.coordinates[0], name, address };
    });
}

export async function searchPlaces(query: string, nearIn?: { lat: number; lng: number }): Promise<FoundPlace[]> {
  const near = nearIn ?? CITY_CENTER;
  try {
    // Trong vùng phục vụ trước; ít kết quả quá thì bổ sung kết quả nơi khác (khách đi tỉnh).
    const local = await searchPhoton(query, near, true);
    if (local.length >= 3) return local;
    const wide = await searchPhoton(query, near).catch(() => [] as FoundPlace[]);
    const seen = new Set(local.map((p) => `${p.lat.toFixed(4)},${p.lng.toFixed(4)}`));
    const hits = [...local, ...wide.filter((p) => !seen.has(`${p.lat.toFixed(4)},${p.lng.toFixed(4)}`))].slice(0, 8);
    if (hits.length) return hits;
  } catch {
    /* thử Nominatim */
  }
  return searchNominatim(query, near);
}

async function searchNominatim(query: string, near: { lat: number; lng: number } = CITY_CENTER): Promise<FoundPlace[]> {
  const params = new URLSearchParams({ q: query, format: "jsonv2", countrycodes: "vn", limit: "8", "accept-language": "vi", addressdetails: "0" });
  if (near) {
    const d = 0.35; // ưu tiên kết quả trong khoảng ~40 km quanh điểm đón
    params.set("viewbox", `${near.lng - d},${near.lat + d},${near.lng + d},${near.lat - d}`);
  }
  const res = await fetch(`${BASE}/search?${params}`).catch(() => null);
  if (!res || !res.ok) throw new Error(tr("Không tìm được địa chỉ lúc này. Thử lại sau ít giây."));
  const rows = (await res.json()) as { lat: string; lon: string; display_name: string; name?: string }[];
  return rows.map((r) => {
    const s = shorten(r.display_name);
    return { lat: Number(r.lat), lng: Number(r.lon), name: r.name || s.name, address: s.address };
  });
}

export async function reversePlace(lat: number, lng: number): Promise<FoundPlace | null> {
  const params = new URLSearchParams({ lat: String(lat), lon: String(lng), format: "jsonv2", "accept-language": "vi", zoom: "18" });
  const res = await fetch(`${BASE}/reverse?${params}`).catch(() => null);
  if (!res || !res.ok) return null;
  const r = (await res.json()) as { display_name?: string; name?: string };
  if (!r.display_name) return null;
  const s = shorten(r.display_name);
  return { lat, lng, name: r.name || s.name, address: s.address };
}

/** Địa chỉ của một điểm trên bản đồ: hỏi máy trước (nhanh, có số nhà), không ra thì hỏi OpenStreetMap. */
export async function addressAt(lat: number, lng: number): Promise<FoundPlace | null> {
  if (Platform.OS !== "web") {
    const [a] = await Location.reverseGeocodeAsync({ latitude: lat, longitude: lng }).catch(() => []);
    const street = a ? [a.streetNumber, a.street].filter(Boolean).join(" ") : "";
    if (a && street) return { lat, lng, name: street, address: [a.district, a.city ?? a.region].filter((x, i, l) => x && l.indexOf(x) === i).join(", ") };
  }
  return reversePlace(lat, lng);
}
