/**
 * Trạng thái cục bộ của app khách: bản nháp đặt xe và thông tin chỉ nằm trên máy.
 *
 * Xe của khách và người liên hệ khẩn cấp lưu ở máy chủ (PUT /users/me) và một bản trên máy để
 * mở app là có ngay. Mỗi chuyến gửi kèm xe để tài xế biết trước xe số tự động hay số sàn.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";
import { create, tr } from "@goan/mobile";
import type { Coordinate, ErrandType } from "@goan/mobile";

export interface Place extends Coordinate { name: string; address: string; id?: string }
export interface ServerPlace { id: string; kind: "home" | "work" | "other"; label: string; address: string; lat: number; lng: number }
export interface Vehicle { model: string; plate: string; gearbox: "auto" | "manual" }
export interface EmergencyContact { name: string; phone: string }

interface LocalProfile { vehicle: Vehicle | null; emergency: EmergencyContact | null; home: Place | null; work: Place | null; recent: Place[]; favorites: Place[] }

interface Draft { pickup: Place | null; dropoff: Place | null; partnerToken: string | null; garageToken: string | null; promoCode: string | null; scheduledAt: string | null; forOther: boolean; errandStop: Place | null; errandType: ErrandType; /** Gọi lại tài xế của chuyến cũ này. */ again: { tripId: string; name: string } | null }

interface State extends LocalProfile, Draft {
  loaded: boolean;
  load: () => Promise<void>;
  save: (patch: Partial<LocalProfile>) => Promise<void>;
  setDraft: (patch: Partial<Draft>) => void;
  rememberDropoff: (p: Place) => Promise<void>;
  /** Lấy địa chỉ quen từ máy chủ (đổi máy vẫn còn); lỗi mạng thì giữ bản trên máy. */
  syncPlaces: () => Promise<void>;
  /** Lấy xe + người liên hệ khẩn cấp từ máy chủ; lưu thì ghi cả máy chủ lẫn máy. */
  syncProfile: () => Promise<void>;
  saveVehicle: (v: Vehicle | null, e?: EmergencyContact | null) => Promise<void>;
  savePlace: (kind: "home" | "work" | "other", p: Place, label?: string) => Promise<void>;
  removeFavorite: (p: Place) => Promise<void>;
  /** Xoá Nhà hoặc Công ty. */
  clearPlace: (kind: "home" | "work") => Promise<void>;
  resetDraft: () => void;
}

const KEY = "goan.rider.local.v1";

export const useRider = create<State>((set, get) => ({
  loaded: false,
  vehicle: null,
  emergency: null,
  home: null,
  work: null,
  recent: [],
  favorites: [],
  pickup: null,
  dropoff: null,
  partnerToken: null,
  garageToken: null,
  promoCode: null,
  scheduledAt: null,
  forOther: false,
  errandStop: null,
  errandType: "inspection",
  again: null,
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
    const { vehicle, emergency, home, work, recent, favorites } = get();
    await AsyncStorage.setItem(KEY, JSON.stringify({ vehicle, emergency, home, work, recent, favorites }));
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
    const toPlace = (r: ServerPlace): Place => ({ id: r.id, name: r.label, address: r.address, lat: r.lat, lng: r.lng });
    const home = rows.find((r) => r.kind === "home");
    const work = rows.find((r) => r.kind === "work");
    await get().save({
      home: home ? toPlace(home) : get().home,
      work: work ? toPlace(work) : get().work,
      favorites: rows.filter((r) => r.kind === "other").map(toPlace),
    });
  },
  async syncProfile() {
    const { api } = await import("@/api");
    const me = await api.get<{ vehicle_model?: string | null; vehicle_plate?: string | null; vehicle_gearbox?: string | null; emergency_name?: string | null; emergency_phone?: string | null }>("/users/me").catch(() => null);
    if (!me) return;
    const vehicle = me.vehicle_model && me.vehicle_plate ? { model: me.vehicle_model, plate: me.vehicle_plate, gearbox: me.vehicle_gearbox === "manual" ? "manual" as const : "auto" as const } : get().vehicle;
    const emergency = me.emergency_phone ? { name: me.emergency_name ?? "", phone: me.emergency_phone } : get().emergency;
    // Máy có xe mà máy chủ chưa có (bản cũ lưu trên máy): đẩy lên.
    if (!me.vehicle_model && get().vehicle) await get().saveVehicle(get().vehicle, get().emergency).catch(() => undefined);
    else await get().save({ vehicle, emergency });
  },
  async saveVehicle(v, e) {
    const { api } = await import("@/api");
    await api.put("/users/me", {
      vehicle_model: v?.model ?? "", vehicle_plate: v?.plate ?? "", vehicle_gearbox: v?.gearbox ?? "auto",
      ...(e !== undefined ? { emergency_name: e?.name ?? "", emergency_phone: e?.phone ?? "" } : {}),
    });
    await get().save(e !== undefined ? { vehicle: v, emergency: e } : { vehicle: v });
  },
  async savePlace(kind, p, label) {
    const { api } = await import("@/api");
    const name = label ?? (kind === "home" ? tr("Nhà") : kind === "work" ? tr("Công ty") : p.name);
    const row = await api.post<ServerPlace>("/places", { kind, label: name.slice(0, 60), address: p.address.slice(0, 255), lat: p.lat, lng: p.lng }).catch(() => null);
    const saved: Place = { ...p, id: row?.id, name };
    if (kind === "home") await get().save({ home: saved });
    else if (kind === "work") await get().save({ work: saved });
    else await get().save({ favorites: [...get().favorites.filter((f) => f.address !== p.address), saved] });
  },
  async removeFavorite(p) {
    const { api } = await import("@/api");
    if (p.id) await api.del(`/places/${p.id}`);
    await get().save({ favorites: get().favorites.filter((f) => f.address !== p.address) });
  },
  async clearPlace(kind) {
    const { api } = await import("@/api");
    const id = get()[kind]?.id;
    if (id) await api.del(`/places/${id}`);
    await get().save(kind === "home" ? { home: null } : { work: null });
  },
  resetDraft() {
    set({ dropoff: null, partnerToken: null, garageToken: null, promoCode: null, scheduledAt: null, forOther: false, errandStop: null, again: null });
  },
}));
