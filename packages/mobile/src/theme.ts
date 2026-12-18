/**
 * Token giao diện dùng chung cho app khách và app tài xế.
 *
 * Hướng thiết kế: tối giản, chữ to, bản đồ chiếm phần lớn màn hình — tông theo logo GoAn.
 * Navy (chữ "Go", vòng chữ G) là màu chính: nút chính, tiêu đề, điểm đón.
 * Xanh lá (chữ "An", con đường, ghim vị trí) là màu đường đi và trạng thái tốt: tuyến đường,
 * điểm đến, đang nhận chuyến, tiền đã vào ví. Đỏ chỉ dành cho huỷ hoặc nguy hiểm.
 */
import { Appearance } from "react-native";
import { readThemePref } from "./prefs";

export type Scheme = "light" | "dark";

const LIGHT = {
  ink: "#13386B", // navy GoAn — tiêu đề thương hiệu, điểm đón, thẻ thương hiệu
  green: "#1C8A44", // xanh lá GoAn (đậm, đúng màu con đường trong logo — không dùng xanh chói) — nút hành động chính, tuyến đường, trạng thái bật
  greenDeep: "#16733A", // xanh lá đậm cho chữ trên nền trắng (đủ tương phản)
  navySoft: "#EBF0F7",
  greenSoft: "#EAF5ED",
  amberSoft: "#FBF2E2",
  roseSoft: "#FBECEC",
  text: "#111418",
  paper: "#FFFFFF", // bề mặt khối/thẻ
  canvas: "#F1F4F2", // nền sau các khối trắng (xám ngả xanh rất nhẹ, theo màu đường của logo)
  wash: "#D7EBDF", // vệt màu đầu màn hình, nhạt dần xuống nền — xanh lá logo pha rất loãng
  wash2: "#E3EAF3", // vệt navy rất nhạt ở góc phải đầu màn hình
  glass: "rgba(255,255,255,0.78)", // thanh menu nổi
  glassLine: "rgba(255,255,255,0.9)",
  activeSoft: "#E2F0E7", // nền tròn sau mục đang chọn
  field: "#F1F3F2",
  fog: "#F7F8F7",
  line: "#E6E9E8",
  border: "#D4D9D7",
  muted: "#5E6875",
  disabled: "#A3ABB4",
  danger: "#D0342C",
  positive: "#17803A",
  warning: "#9A5B00",
  water: "#C6DDF0",
  map: "#EEF0EF",
  scrim: "rgba(10,16,24,0.45)",
  onColor: "#FFFFFF", // chữ/biểu tượng đặt trên nền màu (nút xanh, thẻ thương hiệu, huy hiệu)
  onInk: "#FFFFFF", // chữ trên nền `ink`
  brand: "#13386B", // nền thẻ thương hiệu
  shadow: "rgba(16,24,40,0.10)",
};

/** Tối: nền gần đen hơi xanh, bề mặt nâng nhẹ; navy GoAn sáng lên để còn đọc được trên nền tối. */
const DARK: typeof LIGHT = {
  ink: "#9DB6D8",
  green: "#25864A",
  greenDeep: "#7FB894",
  navySoft: "#172437",
  greenSoft: "#132A1C",
  amberSoft: "#30240F",
  roseSoft: "#351A1C",
  text: "#EEF1F4",
  paper: "#15181C",
  canvas: "#0C0E11",
  wash: "#12261A",
  wash2: "#141D2B",
  glass: "rgba(28,32,37,0.82)",
  glassLine: "rgba(255,255,255,0.08)",
  activeSoft: "#1B3324",
  field: "#1F2328",
  fog: "#191C20",
  line: "#272B31",
  border: "#373C44",
  muted: "#99A2AD",
  disabled: "#5D646E",
  danger: "#FF6B60",
  positive: "#7FB894",
  warning: "#EBA445",
  water: "#1E3347",
  map: "#1A1C20",
  scrim: "rgba(0,0,0,0.6)",
  onColor: "#FFFFFF",
  onInk: "#0B1626",
  brand: "#14335A",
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

/** Inter — cùng gốc với font các app gọi xe lớn trong khu vực dùng, đủ dấu tiếng Việt. */
export const font = {
  regular: "Inter_400Regular",
  medium: "Inter_500Medium",
  semibold: "Inter_600SemiBold",
  bold: "Inter_700Bold",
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
  : { shadowColor: "#16382A", shadowOpacity: 0.07, shadowRadius: 18, shadowOffset: { width: 0, height: 8 }, elevation: 2 });

/** Vùng chạm tối thiểu 44pt theo HIG/Material. */
export const HIT = 44;
