/**
 * Tiếng Việt / English.
 *
 * Câu gốc tiếng Việt là khoá: `t("Xác nhận")` → "Confirm" khi đang dùng tiếng Anh. Câu chưa có
 * bản dịch giữ nguyên tiếng Việt (không bao giờ hiện khoá rỗng). Biến trong câu: `t("Còn {0} phút", n)`.
 *
 * Hằng số khai báo ở đầu file (danh sách lý do huỷ, nhãn trạng thái…) bọc trong `lz(() => …)`
 * để tự dịch lại khi đổi ngôn ngữ mà không phải khởi động lại app.
 */
import { getLocales } from "expo-localization";
import { readLangPref } from "./prefs";
import { EN } from "./i18n.en";

export type Lang = "vi" | "en";

/**
 * Ngôn ngữ ưu tiên đầu tiên trong cài đặt điện thoại. Không dùng `Intl`: Hermes trên iOS trả về
 * locale vùng (vd. "en-VN") chứ không phải ngôn ngữ máy, nên máy tiếng Việt vẫn ra tiếng Anh.
 * Tiếng Việt và tiếng Anh dùng đúng ngôn ngữ đó; ngôn ngữ khác thì dùng tiếng Anh.
 */
export function systemLang(): Lang {
  try {
    const code = getLocales()[0]?.languageCode?.toLowerCase();
    if (code) return code === "vi" ? "vi" : "en";
  } catch {
    /* web cũ / môi trường test không có module */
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
/** Locale cho định dạng ngày giờ, số. */
export const locale = (): string => (lang === "en" ? "en-GB" : "vi-VN");

export function setLang(next: Lang): void {
  if (next === lang) return;
  lang = next;
  epoch++;
}
/** Gọi khi đổi sáng/tối để các hằng số lz có màu được tính lại. */
export const bumpEpoch = () => { epoch++; };

export function t(vi: string, ...args: unknown[]): string {
  let out = lang === "en" ? EN[vi] ?? vi : vi;
  if (args.length) out = out.replace(/\{(\d+)\}/g, (m, i) => (Number(i) < args.length ? String(args[Number(i)]) : m));
  return out;
}

/**
 * Hằng số tính trễ: trả về Proxy luôn trỏ tới giá trị mới nhất của `fn()` theo ngôn ngữ/giao diện
 * hiện tại. Dùng như object/mảng bình thường (map, length, [i], Object.entries, spread…).
 */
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
/** Tên ngắn dùng trong mã giao diện (tránh trùng biến `t` hay đặt cho bộ đếm giờ). */
export const tr = t;
