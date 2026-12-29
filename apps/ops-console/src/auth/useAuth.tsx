import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { ApiError, api } from "@/api/client";
import {
  clearSession,
  getDeviceToken,
  getSession,
  setDeviceToken,
  setTokens,
  subscribe,
} from "@/auth/session";

export interface Me {
  id: string;
  email: string;
  full_name: string;
  roles: string[];
  permissions: string[];
}

interface AuthState {
  me: Me | null;
  loading: boolean;
  login: (
    email: string,
    password: string,
    totpCode: string,
    rememberDevice?: boolean,
  ) => Promise<void>;
  logout: () => Promise<void>;
  can: (permission: string) => boolean;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  const turn = useRef(0);
  const loadMe = useCallback(async (): Promise<void> => {
    const mine = ++turn.current;
    if (!getSession()) {
      setMe(null);
      setLoading(false);
      return;
    }
    try {
      const next = await api.get<Me>("/ops/auth/me");
      if (mine !== turn.current) return;
      setMe(next);
    } catch (err) {
      if (mine !== turn.current) return;
      if (!(err instanceof ApiError) || err.status === 429 || err.status >= 500) {
        await new Promise((r) => setTimeout(r, 3000));
        return mine === turn.current ? loadMe() : undefined;
      }
      clearSession();
      setMe(null);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    void loadMe();
    return subscribe(() => void loadMe());
  }, [loadMe]);

  const login = useCallback(
    async (email: string, password: string, totpCode: string, rememberDevice = false) => {
      const tokens = await api.post<{
        access_token: string;
        refresh_token: string;
        device_token: string | null;
      }>("/ops/auth/login", {
        email,
        password,
        totp_code: totpCode,
        device_token: getDeviceToken() ?? "",
        remember_device: rememberDevice,
        device_label: navigator.userAgent.slice(0, 120),
      });
      setTokens(tokens.access_token, tokens.refresh_token);
      if (tokens.device_token) setDeviceToken(tokens.device_token);
      await loadMe();
    },
    [loadMe],
  );

  const logout = useCallback(async () => {
    const session = getSession();
    if (session) {
      try {
        await api.post("/ops/auth/logout", { refresh_token: session.refreshToken });
      } catch {
      }
    }
    clearSession();
    setMe(null);
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      me,
      loading,
      login,
      logout,
      can: (permission) =>
        !!me && (me.permissions.includes("*") || me.permissions.includes(permission)),
    }),
    [me, loading, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth phải nằm trong AuthProvider");
  return context;
}
