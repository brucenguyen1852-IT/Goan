/**
 * Trạng thái cục bộ của app khách: bản nháp đặt xe và thông tin chỉ nằm trên máy.
 *
 * Xe của khách (dòng xe, biển số, hộp số) hiện CHƯA có trường trong API (TripCreate không nhận
 * vehicle). App lưu trên máy để hiển thị và để khách đọc cho tài xế; khi backend bổ sung trường
 * `vehicle` thì gửi kèm trong `createTrip` — xem ghi chú ở README.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";
import { create, tr } from "@goan/mobile";
import type { Coordinate } from "@goan/mobile";

export interface Place extends Coordinate { name: string; address: string; id?: string }
export interface ServerPlace { id: string; kind: "home" | "work" | "other"; label: string; address: string; lat: number; lng: number }
export interface Vehicle { model: string; plate: string; gearbox: "auto" | "manual" }
export interface EmergencyContact { name: string; phone: string }

interface LocalProfile { vehicle: Vehicle | null; emergency: EmergencyContact | null; home: Place | null; work: Place | null; recent: Place[]; favorites: Place[] }

interface Draft { pickup: Place | null; dropoff: Place | null; partnerToken: string | null; promoCode: string | null; scheduledAt: string | null; forOther: boolean }

interface State extends LocalProfile, Draft {
  loaded: boolean;
  load: () => Promise<void>;
  save: (patch: Partial<LocalProfile>) => Promise<void>;
  setDraft: (patch: Partial<Draft>) => void;
  rememberDropoff: (p: Place) => Promise<void>;
  /** Lấy địa chỉ quen từ máy chủ (đổi máy vẫn còn); lỗi mạng thì giữ bản trên máy. */
  syncPlaces: () => Promise<void>;
  savePlace: (kind: "home" | "work" | "other", p: Place, label?: string) => Promise<void>;
  removeFavorite: (p: Place) => Promise<void>;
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
  promoCode: null,
  scheduledAt: null,
  forOther: false,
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
    if (p.id) await api.del(`/places/${p.id}`).catch(() => undefined);
    await get().save({ favorites: get().favorites.filter((f) => f.address !== p.address) });
  },
  resetDraft() {
    set({ dropoff: null, partnerToken: null, promoCode: null, scheduledAt: null, forOther: false });
  },
}));
