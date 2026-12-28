import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";
import { accountId } from "@goan/mobile";

export type Gate = "ok" | "onboarding";

const GATE = "goan.driver.gate";
const DRAFT = "goan.driver.draft";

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
  return id && id === accountId() && (v === "ok" || v === "onboarding") ? v : null;
}

export const saveGate = (v: Gate) => { const id = accountId(); if (id) write(GATE, `${id}:${v}`); };

export function readDraft<T>(): T | null {
  try {
    const d = JSON.parse(read(DRAFT) ?? "") as { id: string; v: T };
    return d.id === accountId() ? d.v : null;
  } catch {
    return null;
  }
}

export const saveDraft = (v: unknown) => { const id = accountId(); if (id) write(DRAFT, JSON.stringify({ id, v })); };
export const dropDraft = () => write(DRAFT, "");
