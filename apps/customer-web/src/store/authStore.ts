import { create } from "zustand";
import { persist } from "zustand/middleware";

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  phone: string | null;
  isAuthenticated: boolean;
  setTokens: (accessToken: string, refreshToken: string, phone: string) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      phone: null,
      isAuthenticated: false,
      setTokens: (accessToken, refreshToken, phone) =>
        set({ accessToken, refreshToken, phone, isAuthenticated: true }),
      logout: () => set({ accessToken: null, refreshToken: null, phone: null, isAuthenticated: false }),
    }),
    { name: "goan-auth" }
  )
);
