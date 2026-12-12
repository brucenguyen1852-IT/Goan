/**
 * Trạng thái cục bộ của app khách: bản nháp đặt xe và thông tin chỉ nằm trên máy.
 *
 * Xe của khách (dòng xe, biển số, hộp số) hiện CHƯA có trường trong API (TripCreate không nhận
 * vehicle). App lưu trên máy để hiển thị và để khách đọc cho tài xế; khi backend bổ sung trường
 * `vehicle` thì gửi kèm trong `createTrip` — xem ghi chú ở README.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";
import { create } from "zustand";
import type { Coordinate } from "@goan/mobile";

export interface Place extends Coordinate { name: string; address: string }
export interface Vehicle { model: string; plate: string; gearbox: "auto" | "manual" }
export interface EmergencyContact { name: string; phone: string }

interface LocalProfile { vehicle: Vehicle | null; emergency: EmergencyContact | null; home: Place | null; recent: Place[] }

interface Draft { pickup: Place | null; dropoff: Place | null; partnerToken: string | null }

interface State extends LocalProfile, Draft {
  loaded: boolean;
  load: () => Promise<void>;
  save: (patch: Partial<LocalProfile>) => Promise<void>;
  setDraft: (patch: Partial<Draft>) => void;
  rememberDropoff: (p: Place) => Promise<void>;
  resetDraft: () => void;
}

const KEY = "goan.rider.local.v1";

export const useRider = create<State>((set, get) => ({
  loaded: false,
  vehicle: null,
  emergency: null,
  home: null,
  recent: [],
  pickup: null,
  dropoff: null,
  partnerToken: null,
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
    const { vehicle, emergency, home, recent } = get();
    await AsyncStorage.setItem(KEY, JSON.stringify({ vehicle, emergency, home, recent }));
  },
  setDraft(patch) {
    set(patch);
  },
  async rememberDropoff(p) {
    const recent = [p, ...get().recent.filter((r) => r.address !== p.address)].slice(0, 5);
    await get().save({ recent });
  },
  resetDraft() {
    set({ dropoff: null, partnerToken: null });
  },
}));
