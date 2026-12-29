import * as Location from "expo-location";
import { Platform } from "react-native";
import { tr } from "./i18n";
import { uuid, type Api } from "./api";
import { CITY_CENTER } from "./demo";
import { haversineKm } from "./format";

type LatLng = { lat: number; lng: number };
export interface FoundPlace extends LatLng { name: string; address: string; level?: "exact" | "near" | "street" }

export interface PlaceHint { name: string; address: string; level?: FoundPlace["level"]; lat: number | null; lng: number | null; place_id?: string | null; distance_m?: number | null; session?: string }

const SESSION_MS = 150_000;
let asking = { id: "", at: 0 };
function session(): string {
  if (!asking.id || Date.now() - asking.at > SESSION_MS) asking = { id: uuid(), at: Date.now() };
  return asking.id;
}

const BASE = "https://nominatim.openstreetmap.org";

function shorten(display: string): { name: string; address: string } {
  const parts = display.split(",").map((s) => s.trim()).filter((s) => s && !/^\d{5,6}$/.test(s) && s !== "Việt Nam");
  return { name: parts[0] ?? display, address: parts.slice(1, 4).join(", ") };
}

interface PhotonFeature {
  geometry: { coordinates: [number, number] };
  properties: { name?: string; housenumber?: string; street?: string; district?: string; locality?: string; city?: string; state?: string; countrycode?: string };
}

async function searchPhoton(query: string, near: LatLng): Promise<FoundPlace[]> {
  const params = new URLSearchParams({ q: query, limit: "10" });
  params.set("lat", String(near.lat));
  params.set("lon", String(near.lng));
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
      return { lat: f.geometry.coordinates[1], lng: f.geometry.coordinates[0], name, address, level: "near" as const };
    });
}

export async function searchPlaces(api: Api, query: string, near: LatLng = CITY_CENTER): Promise<PlaceHint[]> {
  const id = session();
  const params = new URLSearchParams({ session: id, q: query.slice(0, 160), lat: near.lat.toFixed(5), lng: near.lng.toFixed(5) });
  const own = await api.get<PlaceHint[]>(`/geo/suggest?${params}`).catch(() => null);
  if (own?.some((h) => h.place_id)) return own.map((h) => ({ ...h, session: id }));
  if (own && own.length >= 3) return own;
  const wide = await searchPhoton(query, near).catch(() => null);
  if (!own && !wide) throw new Error(tr("Không tìm được địa chỉ lúc này. Thử lại sau ít giây."));
  const hits = (own ?? []).filter((h): h is PlaceHint & FoundPlace => h.lat !== null && h.lng !== null);
  return [...hits, ...(wide ?? []).filter((p) => !hits.some((h) => haversineKm(h, p) < 0.15))].slice(0, 8);
}

const within = <T,>(work: Promise<T>, ms: number, other: T): Promise<T> => Promise.race([work.catch(() => other), new Promise<T>((r) => setTimeout(() => r(other), ms))]);

export async function sharpen(api: Api, h: PlaceHint): Promise<FoundPlace> {
  if (h.place_id && h.session) {
    asking = { id: "", at: 0 };
    const params = new URLSearchParams({ place_id: h.place_id, session: h.session, name: h.name.slice(0, 200) });
    const spot = await api.get<Omit<FoundPlace, "address">>(`/geo/place?${params}`);
    return { ...spot, address: h.address };
  }
  if (h.lat === null || h.lng === null) throw new Error(tr("Chưa lấy được vị trí này. Thử lại hoặc chọn trên bản đồ"));
  const p: FoundPlace = { lat: h.lat, lng: h.lng, name: h.name, address: h.address, level: h.level };
  const house = /^(\d+\w?) \D/.exec(p.name)?.[1];
  if (p.level !== "street" || !house || Platform.OS === "web") return p;
  const look = async () => {
    const [hit] = await Location.geocodeAsync(`${p.name}, ${p.address}, Đà Nẵng, Việt Nam`);
    if (!hit || haversineKm(p, { lat: hit.latitude, lng: hit.longitude }) > 2.5) return p;
    const [back] = await Location.reverseGeocodeAsync(hit);
    return back?.streetNumber?.toLowerCase() === house.toLowerCase() ? { ...p, lat: hit.latitude, lng: hit.longitude, level: "near" as const } : p;
  };
  return within(look(), 2500, p);
}

async function reversePlace(lat: number, lng: number): Promise<FoundPlace | null> {
  const params = new URLSearchParams({ lat: String(lat), lon: String(lng), format: "jsonv2", "accept-language": "vi", zoom: "18" });
  const res = await fetch(`${BASE}/reverse?${params}`).catch(() => null);
  if (!res || !res.ok) return null;
  const r = (await res.json()) as { display_name?: string; name?: string };
  if (!r.display_name) return null;
  const s = shorten(r.display_name);
  return { lat, lng, name: r.name || s.name, address: s.address };
}

export async function addressAt(api: Api, lat: number, lng: number): Promise<FoundPlace | null> {
  const ask = api.get<FoundPlace | null>(`/geo/reverse?lat=${lat.toFixed(6)}&lng=${lng.toFixed(6)}`).catch(() => null);
  const device = Platform.OS === "web" ? Promise.resolve([]) : within(Location.reverseGeocodeAsync({ latitude: lat, longitude: lng }), 3000, []);
  const own = await ask;
  if (own?.level === "exact") return { ...own, lat, lng };
  const [a] = await device;
  const street = a ? [a.streetNumber, a.street].filter(Boolean).join(" ") : "";
  if (a?.streetNumber && street) return { lat, lng, name: street, address: [a.district, a.city ?? a.region].filter((x, i, l) => x && l.indexOf(x) === i).join(", ") };
  if (own) return { ...own, lat, lng, name: tr("Gần {0}", own.name) };
  if (a && street) return { lat, lng, name: street, address: [a.district, a.city ?? a.region].filter((x, i, l) => x && l.indexOf(x) === i).join(", ") };
  return reversePlace(lat, lng);
}
