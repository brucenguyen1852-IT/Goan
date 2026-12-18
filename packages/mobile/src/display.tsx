/**
 * Sáng/tối và ngôn ngữ: theo cài đặt điện thoại (mặc định) hoặc người dùng tự chọn trong Tài khoản.
 *
 * Đổi xong thì dựng lại toàn bộ cây màn hình (khoá `key` của Stack gốc) để mọi style và chữ lấy
 * giá trị mới. Khi điện thoại tự đổi sáng/tối (vd. lúc hoàng hôn) mà người dùng đang ở giữa chuyến,
 * app chờ tới lúc họ về màn chính mới đổi, để không bị đá khỏi màn chuyến đi.
 */
import { useEffect } from "react";
import { Pressable, Text, View, useColorScheme } from "react-native";
import { bumpEpoch, getLang, resolveLang, setLang, tr, type Lang } from "./i18n";
import { readLangPref, readThemePref, saveLangPref, saveThemePref, type LangPref, type ThemePref } from "./prefs";
import { create } from "./store";
import { applyScheme, color, font, scheme, type Scheme } from "./theme";

interface DisplayState {
  theme: ThemePref;
  lang: LangPref;
  explicit: boolean; // người dùng vừa tự đổi: áp dụng ngay, không chờ
  setTheme: (v: ThemePref) => void;
  setLangPref: (v: LangPref) => void;
}

export const useDisplay = create<DisplayState>((set) => ({
  theme: readThemePref(),
  lang: readLangPref(),
  explicit: false,
  setTheme: (v) => { saveThemePref(v); set({ theme: v, explicit: true }); },
  setLangPref: (v) => { saveLangPref(v); set({ lang: v, explicit: true }); },
}));

/**
 * Dùng ở layout gốc: trả về khoá cho Stack gốc. `safe` = đang ở màn chính/đăng nhập, dựng lại
 * cây lúc này không làm mất việc đang dở.
 */
export function useDisplayKey(safe: boolean): string {
  const sys = useColorScheme();
  const { theme, lang, explicit } = useDisplay();
  const wantScheme: Scheme = theme === "system" ? (sys === "dark" ? "dark" : "light") : theme;
  const wantLang: Lang = lang === "system" ? resolveLangSystem() : lang;
  if ((wantScheme !== scheme() || wantLang !== getLang()) && (safe || explicit)) {
    applyScheme(wantScheme);
    setLang(wantLang);
    bumpEpoch();
  }
  useEffect(() => {
    if (explicit) useDisplay.setState({ explicit: false });
  }, [explicit]);
  return `${scheme()}-${getLang()}`;
}

function resolveLangSystem(): Lang {
  // resolveLang đọc tuỳ chọn đã lưu; ở đây cần riêng ngôn ngữ hệ thống.
  try {
    const loc = Intl.DateTimeFormat().resolvedOptions().locale || "vi";
    return loc.toLowerCase().startsWith("vi") ? "vi" : "en";
  } catch {
    return resolveLang();
  }
}

/** Kiểu thanh trạng thái hợp với nền hiện tại. */
export const statusBarStyle = (): "light" | "dark" => (scheme() === "dark" ? "light" : "dark");

function Choice<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: { v: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <View style={{ gap: 8, paddingVertical: 12 }}>
      <Text style={{ fontFamily: font.semibold, fontSize: 15, color: color.text }}>{label}</Text>
      <View accessibilityRole="radiogroup" style={{ flexDirection: "row", backgroundColor: color.field, borderRadius: 12, padding: 4, gap: 4 }}>
        {options.map((o) => {
          const on = o.v === value;
          return (
            <Pressable key={o.v} accessibilityRole="radio" accessibilityState={{ selected: on }} onPress={() => onChange(o.v)}
              style={{ flex: 1, minHeight: 40, borderRadius: 9, alignItems: "center", justifyContent: "center", paddingHorizontal: 6, backgroundColor: on ? color.paper : "transparent" }}>
              <Text numberOfLines={1} style={{ fontFamily: on ? font.semibold : font.medium, fontSize: 14, color: on ? color.text : color.muted }}>{o.label}</Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

/** Khối "Giao diện" + "Ngôn ngữ" trong màn Tài khoản của cả hai app. */
export function DisplaySettings() {
  const { theme, lang, setTheme, setLangPref } = useDisplay();
  return (
    <View>
      <Choice label={tr("Giao diện")} value={theme} onChange={setTheme}
        options={[{ v: "system", label: tr("Theo máy") }, { v: "light", label: tr("Sáng") }, { v: "dark", label: tr("Tối") }]} />
      <Choice label={tr("Ngôn ngữ")} value={lang} onChange={setLangPref}
        options={[{ v: "system", label: tr("Theo máy") }, { v: "vi", label: "Tiếng Việt" }, { v: "en", label: "English" }]} />
    </View>
  );
}
