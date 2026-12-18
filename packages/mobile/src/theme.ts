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
  ink: "#0B3663", // navy GoAn — nút chính, tiêu đề thương hiệu, điểm đón
  green: "#27A243", // xanh lá GoAn — tuyến đường, trạng thái bật, nút nhận chuyến
  greenDeep: "#1B7F38", // xanh lá đậm cho chữ trên nền trắng (đủ tương phản)
  navySoft: "#E9EFF7",
  greenSoft: "#E8F5EB",
  amberSoft: "#FFF2E0",
  roseSoft: "#FDECEF",
  text: "#1C1C1C", // chữ thân bài: gần đen, kiểu app gọi xe phổ biến
  paper: "#FFFFFF", // bề mặt khối/thẻ
  canvas: "#F5F6F8", // nền xám nhạt phía sau các khối trắng
  field: "#F2F4F7",
  fog: "#F7F8FA",
  line: "#ECEEF1",
  border: "#D1D5DB",
  muted: "#6B7280",
  disabled: "#9CA3AF",
  danger: "#D92D20",
  positive: "#1B7F38",
  warning: "#A35A00",
  water: "#C6DDF0",
  map: "#EEF0F2",
  scrim: "rgba(0,0,0,0.45)",
  onColor: "#FFFFFF", // chữ/biểu tượng đặt trên nền màu (thẻ thương hiệu, nút xanh, huy hiệu) — luôn trắng
  onInk: "#FFFFFF", // chữ trên nền `ink` (nút chính)
  brand: "#0B3663", // nền thẻ thương hiệu (thẻ thu nhập, mã giới thiệu, màn quét QR)
};

/** Tối: nền gần đen hơi xanh, bề mặt nâng nhẹ; navy GoAn sáng lên để còn đọc được trên nền tối. */
const DARK: typeof LIGHT = {
  ink: "#6EA8F5", // đủ sáng để làm chữ trên nền tối; nút chính dùng chữ tối (onInk)
  green: "#2FB14D",
  greenDeep: "#5AD27A",
  navySoft: "#16243A",
  greenSoft: "#132B1B",
  amberSoft: "#33250F",
  roseSoft: "#3A1A1F",
  text: "#F1F3F6",
  paper: "#16181D",
  canvas: "#0D0F12",
  field: "#22252C",
  fog: "#1B1E23",
  line: "#2A2E35",
  border: "#3B4049",
  muted: "#9BA3AE",
  disabled: "#5E6570",
  danger: "#FF6B5E",
  positive: "#5AD27A",
  warning: "#F0A443",
  water: "#1E3347",
  map: "#1A1C20",
  scrim: "rgba(0,0,0,0.6)",
  onColor: "#FFFFFF",
  onInk: "#0B1626",
  brand: "#133A66",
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

export const radius = { control: 12, card: 14, sheet: 18, pill: 999 } as const;

export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 20, xxl: 28 } as const;

/** Inter — cùng gốc với font các app gọi xe lớn trong khu vực dùng, đủ dấu tiếng Việt. */
export const font = {
  regular: "Inter_400Regular",
  medium: "Inter_500Medium",
  semibold: "Inter_600SemiBold",
  bold: "Inter_700Bold",
} as const;

const makeType = () => ({
  display: { fontFamily: font.bold, fontSize: 24, lineHeight: 30, letterSpacing: -0.4, color: color.text },
  title: { fontFamily: font.bold, fontSize: 17, lineHeight: 22, color: color.text },
  body: { fontFamily: font.regular, fontSize: 15, lineHeight: 21, color: color.text },
  bodyStrong: { fontFamily: font.semibold, fontSize: 15.5, lineHeight: 21, color: color.text },
  caption: { fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: color.muted },
  money: { fontFamily: font.bold, fontSize: 20, color: color.text, fontVariant: ["tabular-nums"] as "tabular-nums"[] },
  big: { fontFamily: font.bold, fontSize: 30, lineHeight: 36, letterSpacing: -0.6, color: color.text, fontVariant: ["tabular-nums"] as "tabular-nums"[] },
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

/** Vùng chạm tối thiểu 44pt theo HIG/Material. */
export const HIT = 44;
