/**
 * Phiên đăng nhập, lưu trong Keychain/Keystore qua expo-secure-store — KHÔNG lưu token trong
 * AsyncStorage (đọc được khi máy bị root/backup).
 */
import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";
import { create } from "./store";

const KEY = "goan.session.v1";

/** Trên trình duyệt không có Keychain/Keystore: dùng localStorage (chỉ phục vụ chạy thử). */
const store = Platform.OS === "web"
  ? {
      getItemAsync: async (k: string) => globalThis.localStorage?.getItem(k) ?? null,
      setItemAsync: async (k: string, v: string) => globalThis.localStorage?.setItem(k, v),
      deleteItemAsync: async (k: string) => globalThis.localStorage?.removeItem(k),
    }
  : SecureStore;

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
      const raw = await store.getItemAsync(KEY);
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
    await store.setItemAsync(KEY, JSON.stringify(next));
  },
  async clear() {
    set({ phone: null, accessToken: null, refreshToken: null });
    await store.deleteItemAsync(KEY);
  },
}));
