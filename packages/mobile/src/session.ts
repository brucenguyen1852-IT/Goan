import * as SecureStore from "expo-secure-store";
import { AppState, Platform } from "react-native";
import { create } from "./store";

const KEY = "goan.session.v1";

export const secureStore = Platform.OS === "web"
  ? {
      getItemAsync: async (k: string) => globalThis.localStorage?.getItem(k) ?? null,
      setItemAsync: async (k: string, v: string, _?: object) => globalThis.localStorage?.setItem(k, v),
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

export function accountId(): string | null {
  try {
    const part = useSession.getState().accessToken!.split(".")[1]!.replace(/-/g, "+").replace(/_/g, "/");
    return (JSON.parse(atob(part)) as { sub?: string }).sub ?? null;
  } catch {
    return null;
  }
}

const GMAIL_KEY = "goan.gmail.v1";

export const lastGmail = {
  get: () => secureStore.getItemAsync(GMAIL_KEY).catch(() => null),
  set: (email: string) => Promise.resolve(secureStore.setItemAsync(GMAIL_KEY, email)).catch(() => undefined),
};

export const useSession = create<SessionState>((set, get) => ({
  ready: false,
  phone: null,
  accessToken: null,
  refreshToken: null,
  async hydrate() {
    try {
      const raw = await secureStore.getItemAsync(KEY);
      if (raw) {
        const s = JSON.parse(raw) as { phone: string; accessToken: string; refreshToken: string };
        set({ ...s, ready: true });
        return;
      }
    } catch {
      if (AppState.currentState !== "active") {
        const sub = AppState.addEventListener("change", (s) => { if (s === "active") { sub.remove(); void get().hydrate(); } });
        return;
      }
    }
    set({ ready: true });
  },
  async setTokens(accessToken, refreshToken, phone) {
    const next = { phone: phone ?? get().phone, accessToken, refreshToken };
    set(next);
    await secureStore.setItemAsync(KEY, JSON.stringify(next), { keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK });
  },
  async clear() {
    set({ phone: null, accessToken: null, refreshToken: null });
    await secureStore.deleteItemAsync(KEY);
  },
}));
