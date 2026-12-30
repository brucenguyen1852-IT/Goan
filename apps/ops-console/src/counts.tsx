import { createContext, useContext, useEffect, useRef, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";

export type Counts = Record<string, number>;

const CountsContext = createContext<Counts>({});
export const CountsProvider = CountsContext.Provider;
export const useCounts = () => useContext(CountsContext);

function useCount(path: string | null, read: (r: never) => number, every: number, onRise?: () => void, first = 0) {
  const [n, setN] = useState(first);
  const cb = useRef({ read, onRise });
  cb.current = { read, onRise };
  useEffect(() => {
    if (!path) return;
    let alive = true;
    let last = 0;
    const load = () =>
      api.get<never>(path).then((r) => {
        if (!alive) return;
        const next = cb.current.read(r);
        if (next > last) cb.current.onRise?.();
        last = next;
        setN(next);
      }).catch(() => undefined);
    void load();
    const t = setInterval(load, every);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [path, every]);
  return n;
}

let speaker: AudioContext | null = null;
const wake = () => {
  speaker ??= new AudioContext();
  void speaker.resume();
};
window.addEventListener("pointerdown", wake);
window.addEventListener("keydown", wake);

function beep() {
  try {
    speaker ??= new AudioContext();
    const ctx = speaker;
    void ctx.resume();
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.frequency.value = 880;
    g.gain.setValueAtTime(0.15, ctx.currentTime);
    g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.6);
    o.connect(g).connect(ctx.destination);
    o.start();
    o.stop(ctx.currentTime + 0.6);
  } catch {
  }
}

export function useLiveCounts() {
  const { me, can } = useAuth();
  const on = (permission: string, path: string) => (me && can(permission) ? path : null);
  const counts: Counts = {
    "/safety": useCount(on("safety:alert:handle", "/ops/safety/summary"), (r: { open: number }) => r.open, 10_000, beep),
    "/support": useCount(on("support:ticket:write", `/ops/support/queue?limit=1${can("*") || !can("support:conversation:read_all") ? "" : "&team=cs"}`), (r: { counts: { todo: number } }) => r.counts.todo, 20_000),
    "/registrations": useCount(on("driver:profile:approve", "/ops/driver-applications?status=submitted"), (r: { counts: Record<string, number> }) => (r.counts.submitted ?? 0) + (r.counts.video_verified ?? 0), 60_000),
    "/risk": useCount(on("risk:queue:read", "/ops/risk/queue?limit=300"), (r: unknown[]) => r.length, 60_000),
  };
  const manualOtp = useCount(on("auth:otp:read", "/ops/pilot/otps"), (r: { enabled: boolean }) => (r.enabled ? 1 : 0), 600_000, undefined, location.pathname === "/pilot-otp" ? 1 : 0) > 0;
  return { counts, manualOtp };
}
