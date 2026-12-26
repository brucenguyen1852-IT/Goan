/**
 * Token giao diện dùng chung cho app khách và app tài xế.
 *
 * Màu lấy từ logo: xanh cổ vịt sâu (#0D4F4F) là màu hành động và nền thẻ thương hiệu, cam tươi (#F97316) là con
 * đường trong logo: tuyến đường, điểm đến, tiến độ (`accent`). Cam không làm nền cho chữ trắng (chỉ 2,8:1, đọc
 * ngoài nắng không nổi), nên nút chính ban ngày màu cổ vịt, ban đêm màu cam với chữ đậm. Xanh lá chỉ còn nghĩa
 * "tốt, xong, đang bật" (`positive`), không làm nút. Bề mặt thì yên: thẻ trắng viền mảnh, chữ to, bản đồ chiếm chỗ.
 * Đỏ chỉ dành cho huỷ hoặc nguy hiểm.
 */
import { Appearance } from "react-native";
import { readThemePref } from "./prefs";

export type Scheme = "light" | "dark";

const LIGHT = {
  ink: "#0B3B3C", // cổ vịt đậm: tiêu đề, mục đang chọn, điểm đón
  primary: "#0D4F4F", // xanh cổ vịt của logo: nút chính, trạng thái chọn. Chữ đặt lên phải là `onPrimary`
  primaryDeep: "#0B5E5E", // cho chữ và đường dẫn trên nền sáng
  primarySoft: "#DDEFED",
  navySoft: "#E6EFF9",
  amberSoft: "#FDF1CF",
  roseSoft: "#FDE9E7",
  text: "#12282B",
  paper: "#FFFFFF", // bề mặt khối/thẻ
  canvas: "#F2F6F5", // nền sau các khối trắng
  field: "#E9F0EF",
  fog: "#F6FAF9",
  line: "#DCE6E4",
  border: "#BFD0CD",
  muted: "#4F6668",
  disabled: "#97A9AA",
  danger: "#C93B33",
  positive: "#1C7547", // tốt, xong, tiền vào
  positiveSoft: "#E3F5EA",
  warning: "#8A5A00",
  water: "#CFE6EA",
  map: "#EEF1F0",
  scrim: "rgba(24,22,56,0.45)",
  onColor: "#FFFFFF", // chữ/biểu tượng trên nền đậm (thẻ thương hiệu, đỏ)
  accent: "#F97316", // cam của logo: tuyến đường, điểm đến, tiến độ. Không đặt chữ trắng lên
  onPrimary: "#FFFFFF", // chữ/biểu tượng trên `primary`; chế độ tối là chữ nâu đậm trên cam
  onInk: "#FFFFFF", // chữ trên nền `ink`
  brand: "#0D4F4F", // nền thẻ thương hiệu
  sun: "#FCD34D", // vàng nắng của bộ biểu tượng
  outline: "#083536", // viền nút chính
  shadow: "rgba(16,24,40,0.10)",
};

/** Tối: đêm cổ vịt, nút cam. Không dùng nền đen với nút xanh lá: đó là mặt của Grab. */
const DARK: typeof LIGHT = {
  ink: "#CDE9E5",
  primary: "#FB8A3C",
  primaryDeep: "#FFB47F",
  primarySoft: "#43301F",
  navySoft: "#173F4A",
  amberSoft: "#40351F",
  roseSoft: "#4A2A2A",
  text: "#EAF5F3",
  paper: "#123032",
  canvas: "#0A1F21",
  field: "#1C4144",
  fog: "#173A3D",
  line: "#234A4C",
  border: "#3B686A",
  muted: "#A3BFBF",
  disabled: "#66888A",
  danger: "#FF8A84",
  positive: "#7FE0AB",
  positiveSoft: "#1D4A3C",
  warning: "#FCD34D",
  water: "#17404F",
  map: "#102A2D",
  scrim: "rgba(3,14,15,0.64)",
  onColor: "#FFFFFF",
  accent: "#FB8A3C",
  onPrimary: "#2A1303",
  onInk: "#0A2A2B",
  brand: "#0F5A5A",
  sun: "#FCD34D",
  outline: "#06171A",
  shadow: "rgba(2,10,11,0.5)",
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
  : { shadowColor: "#083536", shadowOpacity: 0.06, shadowRadius: 10, shadowOffset: { width: 0, height: 4 }, elevation: 2 });

/** Vùng chạm tối thiểu 44pt theo HIG/Material. */
export const HIT = 44;
