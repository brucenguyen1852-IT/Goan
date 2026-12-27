import { getLocales } from "expo-localization";
import { readLangPref } from "./prefs";
import { EN } from "./i18n.en";

export type Lang = "vi" | "en";

export function systemLang(): Lang {
  try {
    const code = getLocales()[0]?.languageCode?.toLowerCase();
    if (code) return code === "vi" ? "vi" : "en";
  } catch {
  }
  try {
    const loc = Intl.DateTimeFormat().resolvedOptions().locale || "vi";
    return loc.toLowerCase().startsWith("vi") ? "vi" : "en";
  } catch {
    return "vi";
  }
}
export function resolveLang(): Lang {
  const p = readLangPref();
  return p === "system" ? systemLang() : p;
}

let lang: Lang = resolveLang();
let epoch = 0;

export const getLang = (): Lang => lang;
export const locale = (): string => (lang === "en" ? "en-GB" : "vi-VN");

export function setLang(next: Lang): void {
  if (next === lang) return;
  lang = next;
  epoch++;
}
export const bumpEpoch = () => { epoch++; };

export function t(vi: string, ...args: unknown[]): string {
  let out = lang === "en" ? EN[vi] ?? vi : vi;
  if (args.length) out = out.replace(/\{(\d+)\}/g, (m, i) => (Number(i) < args.length ? String(args[Number(i)]) : m));
  return out;
}

export function lz<T extends object>(fn: () => T): T {
  let value = fn();
  let at = epoch;
  const cur = (): Record<PropertyKey, unknown> => {
    if (at !== epoch) { value = fn(); at = epoch; }
    return value as unknown as Record<PropertyKey, unknown>;
  };
  const isArr = Array.isArray(value);
  return new Proxy((isArr ? [] : {}) as object, {
    get(_t, k) {
      const c = cur();
      const v = Reflect.get(c, k);
      return typeof v === "function" ? (v as (...a: unknown[]) => unknown).bind(c) : v;
    },
    has: (_t, k) => Reflect.has(cur(), k),
    ownKeys: () => Reflect.ownKeys(cur()),
    getOwnPropertyDescriptor(_t, k) {
      const d = Reflect.getOwnPropertyDescriptor(cur(), k);
      if (d && !(isArr && k === "length")) d.configurable = true;
      return d;
    },
  }) as T;
}
export const tr = t;
