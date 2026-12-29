export interface Session {
  accessToken: string;
  refreshToken: string;
}

const KEY = "goan.ops.session";

type Listener = () => void;
const listeners = new Set<Listener>();
let cached: Session | null | undefined;

function readStored(): Session | null {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

export function getSession(): Session | null {
  if (cached === undefined) cached = readStored();
  return cached;
}

function emit(next: Session | null): void {
  cached = next;
  listeners.forEach((l) => l());
}

window.addEventListener("storage", (e) => {
  if (e.key !== KEY && e.key !== null) return;
  emit(readStored());
});

export function syncSession(): Session | null {
  cached = readStored();
  return cached;
}

export function setTokens(accessToken: string, refreshToken: string): void {
  const session = { accessToken, refreshToken };
  localStorage.setItem(KEY, JSON.stringify(session));
  emit(session);
}

export function clearSession(): void {
  localStorage.removeItem(KEY);
  emit(null);
}

export function subscribe(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

const DEVICE_KEY = "goan.ops.device";

export function getDeviceToken(): string | null {
  try {
    return localStorage.getItem(DEVICE_KEY);
  } catch {
    return null;
  }
}

export function setDeviceToken(token: string): void {
  try {
    localStorage.setItem(DEVICE_KEY, token);
  } catch {
  }
}
