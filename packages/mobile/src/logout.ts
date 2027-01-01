import { API_BASE } from "./api";
import { closeRealtime } from "./realtime";
import { secureStore, useSession } from "./session";

const KEY = "goan.logout.v1";
const WAIT_MS = 10_000;

const waiting = async (): Promise<string[]> => {
  try {
    return JSON.parse((await secureStore.getItemAsync(KEY)) ?? "[]") as string[];
  } catch {
    return [];
  }
};

let sending: Promise<void> = Promise.resolve();

export function retryLogouts(added?: string): Promise<void> {
  sending = sending.then(async () => {
    const all = [...(await waiting()), ...(added ? [added] : [])];
    if (!all.length) return;
    await secureStore.setItemAsync(KEY, JSON.stringify(all.slice(-3)));
    const left: string[] = [];
    for (const token of all.slice(-3)) {
      const stop = new AbortController();
      const timer = setTimeout(() => stop.abort(), WAIT_MS);
      const done = await fetch(`${API_BASE}/api/v1/public/auth/logout`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: token }),
        signal: stop.signal,
      }).then((r) => r.status < 500 && r.status !== 429, () => false);
      clearTimeout(timer);
      if (!done) left.push(token);
    }
    if (left.length) await secureStore.setItemAsync(KEY, JSON.stringify(left));
    else await secureStore.deleteItemAsync(KEY);
  }).catch(() => undefined);
  return sending;
}

export async function logout(): Promise<void> {
  const { refreshToken, clear } = useSession.getState();
  if (refreshToken) retryLogouts(refreshToken);
  closeRealtime();
  await clear();
}
