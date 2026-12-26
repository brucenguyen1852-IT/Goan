/**
 * Token giao diện dùng chung cho app khách và app tài xế.
 *
 * Hướng thiết kế: màu và nét lấy từ chính bộ biểu tượng — viền xanh rêu, xanh lá tươi, vàng nắng, kem,
 * xanh trời. Hình vẽ được phép vui; bề mặt thì yên: thẻ trắng viền mảnh, chữ to, bản đồ chiếm chỗ.
 * Đỏ chỉ dành cho huỷ hoặc nguy hiểm. Logo giữ màu navy gốc, không đổi theo bảng này.
 */
import { Appearance } from "react-native";
import { readThemePref } from "./prefs";

export type Scheme = "light" | "dark";

const LIGHT = {
  ink: "#273F36", // xanh rêu đậm: nét viền của bộ biểu tượng, tiêu đề, mục đang chọn, điểm đón
  green: "#4EC37F", // xanh lá của bộ biểu tượng: nút chính, trạng thái bật, điểm đến. Chữ đặt lên phải là `onGreen`
  greenDeep: "#1C7547", // xanh đậm cho chữ trên nền sáng (đủ tương phản)
  navySoft: "#E4F1F6",
  greenSoft: "#E3F5EA",
  amberSoft: "#FDF1CF",
  roseSoft: "#FDE9E7",
  text: "#1D2F28",
  paper: "#FFFFFF", // bề mặt khối/thẻ
  canvas: "#F0F7F2", // nền sau các khối trắng: xanh bạc hà rất nhạt
  field: "#EEF5F0",
  fog: "#F6FAF7",
  line: "#E0EAE4",
  border: "#C8D6CD",
  muted: "#566A60",
  disabled: "#A0AEA6",
  danger: "#C93B33",
  positive: "#1C7547",
  warning: "#8A5A00",
  water: "#CBE6F0",
  map: "#EEF0EF",
  scrim: "rgba(20,34,28,0.45)",
  onColor: "#FFFFFF", // chữ/biểu tượng trên nền đậm (thẻ thương hiệu, đỏ)
  onGreen: "#1B3128", // chữ/biểu tượng trên nền `green`: trắng trên xanh tươi không đủ tương phản
  onInk: "#FFFFFF", // chữ trên nền `ink`
  brand: "#24664A", // nền thẻ thương hiệu
  sun: "#F7CE65", // vàng nắng của bộ biểu tượng
  outline: "#273F36", // viền nút chính và hình vẽ
  shadow: "rgba(16,24,40,0.10)",
};

/** Tối: nền xanh rêu gần đen, bề mặt nâng nhẹ; xanh lá giữ nguyên vì hình vẽ dùng đúng màu đó. */
const DARK: typeof LIGHT = {
  ink: "#BFDCCB",
  green: "#4EC37F",
  greenDeep: "#88D6A4",
  navySoft: "#1B333C",
  greenSoft: "#1C3A2A",
  amberSoft: "#3A3018",
  roseSoft: "#40211F",
  text: "#EDF4F0",
  paper: "#1A2520",
  canvas: "#101814",
  field: "#24322B",
  fog: "#1E2A24",
  line: "#2B3A32",
  border: "#40534A",
  muted: "#9FB2A8",
  disabled: "#64766C",
  danger: "#FF7D73",
  positive: "#88D6A4",
  warning: "#F7CE65",
  water: "#1E3A44",
  map: "#1A1C20",
  scrim: "rgba(0,0,0,0.6)",
  onColor: "#FFFFFF",
  onGreen: "#12241B",
  onInk: "#14201A",
  brand: "#1F5A41",
  sun: "#F7CE65",
  outline: "#0B120E",
  shadow: "rgba(0,0,0,0.5)",
};

const resolveScheme = (): Scheme => {
  const pref = readThemePref();
  if (pref !== "system") return pref;
  return Appearance.getColorScheme() === "dark" ? "dark" : "light";
};

/**
 * Bảng màu đang dùng. Là object đổi giá trị tại chỗ (applyScheme) — mọi style viết trực tiếp
 * trong lúc render sẽ lấy màu mới sau khi cây giao diện được dựng lại.
 */
export const color: { -readonly [K in keyof typeof LIGHT]: string } = { ...LIGHT };
let current: Scheme = "light";
export const scheme = (): Scheme => current;

export const radius = { control: 16, card: 22, sheet: 26, pill: 999 } as const;

export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 20, xxl: 28 } as const;

/** Nunito: nét đầu tròn như bộ biểu tượng, đủ dấu tiếng Việt. */
export const font = {
  regular: "Nunito_500Medium",
  medium: "Nunito_600SemiBold",
  semibold: "Nunito_700Bold",
  bold: "Nunito_800ExtraBold",
} as const;

const makeType = () => ({
  display: { fontFamily: font.bold, fontSize: 25, lineHeight: 31, letterSpacing: -0.6, color: color.text },
  title: { fontFamily: font.semibold, fontSize: 17, lineHeight: 23, letterSpacing: -0.2, color: color.text },
  body: { fontFamily: font.regular, fontSize: 15, lineHeight: 22, color: color.text },
  bodyStrong: { fontFamily: font.semibold, fontSize: 15, lineHeight: 21, color: color.text },
  caption: { fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: color.muted },
  money: { fontFamily: font.bold, fontSize: 20, letterSpacing: -0.3, color: color.text, fontVariant: ["tabular-nums"] as "tabular-nums"[] },
  big: { fontFamily: font.bold, fontSize: 30, lineHeight: 36, letterSpacing: -0.9, color: color.text, fontVariant: ["tabular-nums"] as "tabular-nums"[] },
});
export const type = makeType();

const listeners: (() => void)[] = [];
/** ui.tsx đăng ký để dựng lại bảng style khi đổi sáng/tối. */
export const onSchemeChange = (fn: () => void) => listeners.push(fn);

export function applyScheme(next: Scheme): void {
  current = next;
  Object.assign(color, next === "dark" ? DARK : LIGHT);
  Object.assign(type, makeType());
  listeners.forEach((fn) => fn());
}
applyScheme(resolveScheme());
export { resolveScheme };

/** Bóng đổ mềm của thẻ nổi trên nền — rộng và nhạt, không viền. */
export const elevation = () => (current === "dark"
  ? { shadowColor: "#000000", shadowOpacity: 0.35, shadowRadius: 14, shadowOffset: { width: 0, height: 6 }, elevation: 3 }
  : { shadowColor: "#16382A", shadowOpacity: 0.06, shadowRadius: 10, shadowOffset: { width: 0, height: 4 }, elevation: 2 });

/** Vùng chạm tối thiểu 44pt theo HIG/Material. */
export const HIT = 44;
