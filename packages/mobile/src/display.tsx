/**
 * Sáng/tối và ngôn ngữ: theo cài đặt điện thoại (mặc định) hoặc người dùng tự chọn trong Tài khoản.
 *
 * Đổi xong thì dựng lại toàn bộ cây màn hình (khoá `key` của Stack gốc) để mọi style và chữ lấy
 * giá trị mới. Khi điện thoại tự đổi sáng/tối (vd. lúc hoàng hôn) mà người dùng đang ở giữa chuyến,
 * app chờ tới lúc họ về màn chính mới đổi, để không bị đá khỏi màn chuyến đi.
 */
import { useEffect, useId, useState, type ReactNode } from "react";
import { AppState, Appearance, Pressable, Text, View } from "react-native";
import Svg, { ClipPath, Defs, G, Path, Rect } from "react-native-svg";
import { Icon } from "./Icon";
import { bumpEpoch, getLang, setLang, systemLang, tr, type Lang } from "./i18n";
import { readLangPref, readThemePref, saveLangPref, saveThemePref, type LangPref, type ThemePref } from "./prefs";
import { create } from "./store";
import { applyScheme, color, font, scheme, type Scheme } from "./theme";
import { tap } from "./ui";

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
/**
 * Sáng/tối và ngôn ngữ của hệ thống, đọc lại mỗi khi app quay lại từ nền (người dùng vừa đổi
 * trong Cài đặt) và khi hệ thống báo đổi. `useColorScheme` có lúc trả `null` lần đầu trong Expo Go.
 */
function useSystem(): { sys: Scheme; sysLang: Lang } {
  const read = () => ({ sys: (Appearance.getColorScheme() === "dark" ? "dark" : "light") as Scheme, sysLang: systemLang() });
  const [v, setV] = useState(read);
  useEffect(() => {
    const update = () => setV((old) => { const n = read(); return n.sys === old.sys && n.sysLang === old.sysLang ? old : n; });
    const a = Appearance.addChangeListener(update);
    const b = AppState.addEventListener("change", (st) => { if (st === "active") update(); });
    return () => { a.remove(); b.remove(); };
  }, []);
  return v;
}

export function useDisplayKey(safe: boolean): string {
  const { sys, sysLang } = useSystem();
  const { theme, lang, explicit } = useDisplay();
  const wantScheme: Scheme = theme === "system" ? sys : theme;
  const wantLang: Lang = lang === "system" ? sysLang : lang;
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


/** Kiểu thanh trạng thái hợp với nền hiện tại. */
export const statusBarStyle = (): "light" | "dark" => (scheme() === "dark" ? "light" : "dark");

/** Cờ vẽ sẵn thay emoji: emoji cờ mỗi máy một kiểu, có máy Android chỉ hiện chữ "VN". */
export function Flag({ lang, size = 28 }: { lang: Lang; size?: number }) {
  const id = "f" + useId().replace(/[^a-zA-Z0-9]/g, "");
  return (
    <Svg width={size} height={(size * 20) / 28} viewBox="0 0 28 20" accessibilityElementsHidden importantForAccessibility="no">
      <Defs><ClipPath id={id}><Rect width={28} height={20} rx={4} /></ClipPath></Defs>
      <G clipPath={`url(#${id})`}>
        {lang === "vi" ? (
          <><Rect width={28} height={20} fill="#DA251D" /><Path d="M14 4l1.5 4.3h4.5l-3.6 2.700 1.300 4.400L14 12.800l-3.700 2.600 1.300-4.400L8 8.3h4.5z" fill="#FFDD00" /></>
        ) : (
          <><Rect width={28} height={20} fill="#1F3A7A" /><Path d="M0 0l28 20M28 0 0 20" stroke="#FFFFFF" strokeWidth={4} /><Path d="M0 0l28 20M28 0 0 20" stroke="#C8202F" strokeWidth={1.5} /><Path d="M14 0v20M0 10h28" stroke="#FFFFFF" strokeWidth={6.5} /><Path d="M14 0v20M0 10h28" stroke="#C8202F" strokeWidth={3.6} /></>
        )}
      </G>
    </Svg>
  );
}

/** Hàng nút lớn: mỗi lựa chọn một nút có hình và tên, nút đang dùng viền xanh có dấu tích. */
function ButtonRow<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: { v: T; label: string; art: ReactNode }[]; onChange: (v: T) => void }) {
  return (
    <View style={{ gap: 10, paddingVertical: 12 }}>
      <Text style={{ fontFamily: font.semibold, fontSize: 15, color: color.text }}>{label}</Text>
      <View accessibilityRole="radiogroup" accessibilityLabel={label} style={{ flexDirection: "row", gap: 8 }}>
        {options.map((o) => {
          const on = o.v === value;
          return (
            <Pressable key={o.v} accessibilityRole="radio" accessibilityState={{ checked: on }} aria-checked={on} accessibilityLabel={o.label} onPress={() => { tap(); onChange(o.v); }}
              style={({ pressed }) => ({ flex: 1, minHeight: 82, borderRadius: 16, borderWidth: 2, borderColor: on ? color.primary : color.border, backgroundColor: on ? color.primarySoft : color.paper, alignItems: "center", justifyContent: "center", gap: 8, paddingHorizontal: 4, opacity: pressed ? 0.7 : 1 })}>
              <View style={{ height: 26, justifyContent: "center" }}>{o.art}</View>
              <Text numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 13.5, color: on ? color.primaryDeep : color.text }}>{o.label}</Text>
              {on ? <View style={{ position: "absolute", top: 6, right: 6, width: 18, height: 18, borderRadius: 9, backgroundColor: color.primary, alignItems: "center", justifyContent: "center" }}><Icon name="check" size={11} mono color={color.onPrimary} /></View> : null}
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

/** Khối "Giao diện" + "Ngôn ngữ" trong màn Tài khoản của cả hai app. */
export function DisplaySettings() {
  return <View><ThemePicker /><LangPicker /></View>;
}

/** Tên lựa chọn đang dùng, để hiện ở cuối dòng trong danh sách cài đặt. */
export const themeName = (v: ThemePref) => (v === "light" ? tr("Sáng") : v === "dark" ? tr("Tối") : tr("Theo máy"));
export const langName = (v: LangPref) => (v === "vi" ? "Tiếng Việt" : v === "en" ? "English" : tr("Theo máy"));

export function ThemePicker() {
  const { theme, setTheme } = useDisplay();
  return (
      <ButtonRow label={tr("Giao diện")} value={theme} onChange={setTheme} options={[
        { v: "light", label: tr("Sáng"), art: <Icon name="sun" size={26} /> },
        { v: "dark", label: tr("Tối"), art: <Icon name="moon" size={26} /> },
        { v: "system", label: tr("Theo máy"), art: <Icon name="device" size={26} /> },
      ]} />
  );
}

export function LangPicker() {
  const { lang, setLangPref } = useDisplay();
  return (
      <ButtonRow label={tr("Ngôn ngữ")} value={lang} onChange={setLangPref} options={[
        { v: "vi", label: "Tiếng Việt", art: <Flag lang="vi" size={32} /> },
        { v: "en", label: "English", art: <Flag lang="en" size={32} /> },
        { v: "system", label: tr("Theo máy"), art: <Icon name="globe" size={26} /> },
      ]} />
  );
}

/** Nút đổi Việt/Anh ở màn chào: khách nước ngoài cần nó trước khi đăng nhập được để vào Tài khoản. */
export function LangButton() {
  const { setLangPref } = useDisplay();
  const next: Lang = getLang() === "vi" ? "en" : "vi";
  const name = next === "vi" ? "Tiếng Việt" : "English";
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={name} onPress={() => { tap(); setLangPref(next); }}
      style={({ pressed }) => ({ alignSelf: "flex-end", height: 44, borderRadius: 22, borderWidth: 1.5, borderColor: color.border, paddingHorizontal: 14, flexDirection: "row", alignItems: "center", gap: 8, opacity: pressed ? 0.7 : 1 })}>
      <Flag lang={next} size={24} />
      <Text style={{ fontFamily: font.semibold, fontSize: 14, color: color.text }}>{name}</Text>
    </Pressable>
  );
}
