/**
 * Phiên đăng nhập, lưu trong Keychain/Keystore qua expo-secure-store — KHÔNG lưu token trong
 * AsyncStorage (đọc được khi máy bị root/backup).
 */
import * as SecureStore from "expo-secure-store";
import { create } from "zustand";

const KEY = "goan.session.v1";

export interface SessionState {
  ready: boolean;
  phone: string | null;
  accessToken: string | null;
  refreshToken: string | null;
  hydrate: () => Promise<void>;
  setTokens: (access: string, refresh: string, phone?: string) => Promise<void>;
  clear: () => Promise<void>;
}

export const useSession = create<SessionState>((set, get) => ({
  ready: false,
  phone: null,
  accessToken: null,
  refreshToken: null,
  async hydrate() {
    try {
      const raw = await SecureStore.getItemAsync(KEY);
      if (raw) {
        const s = JSON.parse(raw) as { phone: string; accessToken: string; refreshToken: string };
        set({ ...s, ready: true });
        return;
      }
    } catch {
      /* hỏng dữ liệu cũ thì coi như chưa đăng nhập */
    }
    set({ ready: true });
  },
  async setTokens(accessToken, refreshToken, phone) {
    const next = { phone: phone ?? get().phone, accessToken, refreshToken };
    set(next);
    await SecureStore.setItemAsync(KEY, JSON.stringify(next));
  },
  async clear() {
    set({ phone: null, accessToken: null, refreshToken: null });
    await SecureStore.deleteItemAsync(KEY);
  },
}));
