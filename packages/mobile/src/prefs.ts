/**
 * Tuỳ chọn hiển thị của người dùng (giao diện sáng/tối, ngôn ngữ), đọc ĐỒNG BỘ lúc app khởi động
 * để màn đầu tiên đã đúng màu, đúng chữ, không nháy.
 */
import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

export type ThemePref = "system" | "light" | "dark";
export type LangPref = "system" | "vi" | "en";

const K = { theme: "goan.pref.theme", lang: "goan.pref.lang" } as const;

function read(key: string): string | null {
  try {
    if (Platform.OS === "web") return globalThis.localStorage?.getItem(key) ?? null;
    return SecureStore.getItem(key);
  } catch {
    return null;
  }
}
function write(key: string, v: string): void {
  try {
    if (Platform.OS === "web") globalThis.localStorage?.setItem(key, v);
    else SecureStore.setItem(key, v);
  } catch {
    /* lưu không được thì lần mở sau dùng mặc định */
  }
}

export const readThemePref = (): ThemePref => {
  const v = read(K.theme);
  return v === "light" || v === "dark" ? v : "system";
};
export const readLangPref = (): LangPref => {
  const v = read(K.lang);
  return v === "vi" || v === "en" ? v : "system";
};
export const saveThemePref = (v: ThemePref) => write(K.theme, v);
export const saveLangPref = (v: LangPref) => write(K.lang, v);
