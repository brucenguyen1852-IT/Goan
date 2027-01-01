import AsyncStorage from "@react-native-async-storage/async-storage";
import { create, tr } from "@goan/mobile";
import type { Coordinate, ErrandType, IconName, PayWith } from "@goan/mobile";

export interface Place extends Coordinate { name: string; address: string; id?: string; icon?: PlaceIcon | null }
export type PlaceKind = "home" | "work" | "other";
export interface ServerPlace { id: string; kind: PlaceKind; label: string; address: string; lat: number; lng: number; icon: PlaceIcon | null }
export const PLACE_ICONS = {
  "map-pin": "Địa điểm", heart: "Yêu thích", "star-solid": "Đánh dấu sao", home: "Nhà", apartment: "Chung cư",
  users: "Bạn bè, người thân", briefcase: "Công ty", school: "Trường học", hospital: "Bệnh viện", gym: "Phòng tập",
  food: "Quán ăn", coffee: "Cà phê", cart: "Chợ, siêu thị", car: "Bãi xe, gara", plane: "Sân bay",
} satisfies Partial<Record<IconName, string>>;
export type PlaceIcon = keyof typeof PLACE_ICONS;
export const DEFAULT_ICON: Record<PlaceKind, PlaceIcon> = { home: "home", work: "briefcase", other: "map-pin" };
export const toPlace = (r: ServerPlace): Place => ({ id: r.id, name: r.label, address: r.address, lat: r.lat, lng: r.lng, icon: r.icon });
export const findPlace = (s: { home: Place | null; work: Place | null; favorites: Place[] }, kind: PlaceKind, id?: string): Place | null =>
  kind === "home" ? s.home : kind === "work" ? s.work : (id && s.favorites.find((f) => f.id === id)) || null;
export function askedTime(scheduledAt: string | null | undefined): Date | null {
  const at = new Date((scheduledAt ?? "").replace(/^pick ?/, ""));
  return at.getTime() > Date.now() + 30 * 60000 ? at : null;
}
export const aheadDays = (scheduledAt: string | null | undefined): number | null => Number(/^pick far(\d+)$/.exec(scheduledAt ?? "")?.[1]) || null;
export const dayOffset = (d: Date): number => Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 86400_000);
export interface Vehicle { model: string; plate: string; gearbox: "auto" | "manual" }
export interface EmergencyContact { name: string; phone: string }

interface LocalProfile { vehicle: Vehicle | null; emergency: EmergencyContact | null; inspectionDue: string | null; home: Place | null; work: Place | null; recent: Place[]; favorites: Place[]; payWith: PayWith; partyCode: string | null }

interface Draft { pickup: Place | null; dropoff: Place | null; partnerToken: string | null; garageToken: string | null; promoCode: string | null; scheduledAt: string | null; forOther: boolean; errandStop: Place | null; errandType: ErrandType; errandOvernight: boolean; hireMinutes: number; hireEnd: Place | null; again: { tripId: string; name: string } | null; before: Pick<Draft, "pickup" | "partnerToken"> | null }

interface State extends LocalProfile, Draft {
  loaded: boolean;
  load: () => Promise<void>;
  save: (patch: Partial<LocalProfile>) => Promise<void>;
  setDraft: (patch: Partial<Draft>) => void;
  rememberDropoff: (p: Place) => Promise<void>;
  syncPlaces: () => Promise<void>;
  syncProfile: () => Promise<void>;
  saveVehicle: (v: Vehicle | null, e?: EmergencyContact | null, due?: string | null) => Promise<void>;
  savePlace: (kind: PlaceKind, p: Place, label?: string) => Promise<Place>;
  removePlace: (kind: PlaceKind, p: Place) => Promise<void>;
  newTrip: () => void;
  resetDraft: () => void;
}

const KEY = "goan.rider.local.v1";

export const useRider = create<State>((set, get) => ({
  loaded: false,
  vehicle: null,
  emergency: null,
  inspectionDue: null,
  home: null,
  work: null,
  recent: [],
  favorites: [],
  payWith: "cash",
  partyCode: null,
  pickup: null,
  dropoff: null,
  partnerToken: null,
  garageToken: null,
  promoCode: null,
  scheduledAt: null,
  forOther: false,
  errandStop: null,
  errandType: "inspection",
  errandOvernight: false,
  hireMinutes: 240,
  hireEnd: null,
  again: null,
  before: null,
  async load() {
    try {
      const raw = await AsyncStorage.getItem(KEY);
      if (raw) set({ ...(JSON.parse(raw) as LocalProfile) });
    } finally {
      set({ loaded: true });
    }
  },
  async save(patch) {
    set(patch);
    const { vehicle, emergency, inspectionDue, home, work, recent, favorites, payWith, partyCode } = get();
    await AsyncStorage.setItem(KEY, JSON.stringify({ vehicle, emergency, inspectionDue, home, work, recent, favorites, payWith, partyCode }));
  },
  setDraft(patch) {
    set(patch);
  },
  async rememberDropoff(p) {
    const recent = [p, ...get().recent.filter((r) => r.address !== p.address)].slice(0, 5);
    await get().save({ recent });
  },
  async syncPlaces() {
    const { api } = await import("@/api");
    const rows = await api.get<ServerPlace[]>("/places").catch(() => null);
    if (!rows) return;
    const home = rows.find((r) => r.kind === "home");
    const work = rows.find((r) => r.kind === "work");
    await get().save({
      home: home ? toPlace(home) : get().home?.id ? null : get().home,
      work: work ? toPlace(work) : get().work?.id ? null : get().work,
      favorites: rows.filter((r) => r.kind === "other").map(toPlace),
    });
  },
  async syncProfile() {
    const { api } = await import("@/api");
    const me = await api.get<{ vehicle_model?: string | null; vehicle_plate?: string | null; vehicle_gearbox?: string | null; emergency_name?: string | null; emergency_phone?: string | null; inspection_due?: string | null }>("/users/me").catch(() => null);
    if (!me) return;
    const vehicle = me.vehicle_model && me.vehicle_plate ? { model: me.vehicle_model, plate: me.vehicle_plate, gearbox: me.vehicle_gearbox === "manual" ? "manual" as const : "auto" as const } : get().vehicle;
    const emergency = me.emergency_phone ? { name: me.emergency_name ?? "", phone: me.emergency_phone } : get().emergency;
    if (!me.vehicle_model && get().vehicle) await get().saveVehicle(get().vehicle, get().emergency).catch(() => undefined);
    else await get().save({ vehicle, emergency });
    await get().save({ inspectionDue: me.inspection_due ?? null });
  },
  async saveVehicle(v, e, due) {
    const { api } = await import("@/api");
    await api.put("/users/me", {
      vehicle_model: v?.model ?? "", vehicle_plate: v?.plate ?? "", vehicle_gearbox: v?.gearbox ?? "auto",
      ...(e !== undefined ? { emergency_name: e?.name ?? "", emergency_phone: e?.phone ?? "" } : {}),
      ...(due !== undefined ? { inspection_due: due } : {}),
    });
    await get().save({ vehicle: v, ...(e !== undefined ? { emergency: e } : {}), ...(due !== undefined ? { inspectionDue: due } : {}) });
  },
  async savePlace(kind, p, label) {
    const { api } = await import("@/api");
    const old = findPlace(get(), kind, p.id);
    const name = label ?? old?.name ?? (kind === "home" ? tr("Nhà") : kind === "work" ? tr("Công ty") : p.name);
    const icon = p.icon ?? old?.icon;
    const body = { label: name.slice(0, 60), address: p.address.slice(0, 255), lat: p.lat, lng: p.lng, ...(icon ? { icon } : {}) };
    const saved = toPlace(await (old?.id ? api.put<ServerPlace>(`/places/${old.id}`, body) : api.post<ServerPlace>("/places", { kind, ...body })));
    const { favorites } = get();
    if (kind === "other") await get().save({ favorites: favorites.some((f) => f.id === saved.id) ? favorites.map((f) => (f.id === saved.id ? saved : f)) : [...favorites, saved] });
    else await get().save(kind === "home" ? { home: saved } : { work: saved });
    return saved;
  },
  async removePlace(kind, p) {
    const { api } = await import("@/api");
    if (p.id) await api.del(`/places/${p.id}`);
    await get().save(kind === "home" ? { home: null } : kind === "work" ? { work: null } : { favorites: get().favorites.filter((f) => f !== p && f.id !== p.id) });
  },
  newTrip() {
    set({ scheduledAt: null, forOther: false, again: null, ...get().before, before: null });
  },
  resetDraft() {
    get().newTrip();
    set({ dropoff: null, partnerToken: null, garageToken: null, promoCode: null, errandStop: null, errandOvernight: false, hireEnd: null });
  },
}));
