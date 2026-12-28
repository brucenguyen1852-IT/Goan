import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";
import { useSession } from "@goan/mobile";

export type Gate = "ok" | "onboarding";

const GATE = "goan.driver.gate";
const DRAFT = "goan.driver.draft";

function me(): string | null {
  try {
    const part = useSession.getState().accessToken!.split(".")[1]!.replace(/-/g, "+").replace(/_/g, "/");
    return (JSON.parse(atob(part)) as { sub?: string }).sub ?? null;
  } catch {
    return null;
  }
}

function read(key: string): string | null {
  try {
    return Platform.OS === "web" ? globalThis.localStorage?.getItem(key) ?? null : SecureStore.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, v: string): void {
  try {
    if (Platform.OS === "web") globalThis.localStorage?.setItem(key, v);
    else SecureStore.setItem(key, v);
  } catch {
  }
}

export function lastGate(): Gate | null {
  const [id, v] = (read(GATE) ?? "").split(":");
  return id && id === me() && (v === "ok" || v === "onboarding") ? v : null;
}

export const saveGate = (v: Gate) => { const id = me(); if (id) write(GATE, `${id}:${v}`); };

export function readDraft<T>(): T | null {
  try {
    const d = JSON.parse(read(DRAFT) ?? "") as { id: string; v: T };
    return d.id === me() ? d.v : null;
  } catch {
    return null;
  }
}

export const saveDraft = (v: unknown) => { const id = me(); if (id) write(DRAFT, JSON.stringify({ id, v })); };
export const dropDraft = () => write(DRAFT, "");
