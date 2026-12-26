/**
 * Token giao diện dùng chung cho app khách và app tài xế.
 *
 * Màu lấy từ logo: tím chàm là màu hành động và nền thẻ thương hiệu, xanh bạc hà là con đường trong logo và
 * bộ hình vẽ. Tím chàm được chọn vì chưa hãng gọi xe, giao hàng lớn nào ở Việt Nam dùng. Xanh lá chỉ còn nghĩa
 * "tốt, xong, đang bật" (`positive`), không làm nút. Bề mặt thì yên: thẻ trắng viền mảnh, chữ to, bản đồ chiếm chỗ.
 * Đỏ chỉ dành cho huỷ hoặc nguy hiểm.
 */
import { Appearance } from "react-native";
import { readThemePref } from "./prefs";

export type Scheme = "light" | "dark";

const LIGHT = {
  ink: "#2A2760", // chàm đậm: tiêu đề, mục đang chọn, điểm đón
  primary: "#4B47D6", // tím chàm của logo: nút chính, trạng thái chọn. Chữ đặt lên phải là `onPrimary`
  primaryDeep: "#3D39B8", // cho chữ và đường dẫn trên nền sáng
  primarySoft: "#ECEBFC",
  navySoft: "#E6EFF9",
  amberSoft: "#FDF1CF",
  roseSoft: "#FDE9E7",
  text: "#1F1D3D",
  paper: "#FFFFFF", // bề mặt khối/thẻ
  canvas: "#F4F4FB", // nền sau các khối trắng: tím rất nhạt
  field: "#EFEEF9",
  fog: "#F8F8FD",
  line: "#E3E2F1",
  border: "#CBC9E4",
  muted: "#5E5C7C",
  disabled: "#A4A2BE",
  danger: "#C93B33",
  positive: "#1C7547", // tốt, xong, tiền vào
  positiveSoft: "#E3F5EA",
  warning: "#8A5A00",
  water: "#CBE6F0",
  map: "#EFEFF3",
  scrim: "rgba(24,22,56,0.45)",
  onColor: "#FFFFFF", // chữ/biểu tượng trên nền đậm (thẻ thương hiệu, đỏ)
  onPrimary: "#FFFFFF", // chữ/biểu tượng trên `primary`; chế độ tối là chữ đậm
  onInk: "#FFFFFF", // chữ trên nền `ink`
  brand: "#2F2B94", // nền thẻ thương hiệu
  sun: "#F7CE65", // vàng nắng của bộ biểu tượng
  outline: "#25226B", // viền nút chính
  shadow: "rgba(16,24,40,0.10)",
};

/** Tối: đêm tím chàm theo logo. Không dùng nền đen với nút xanh lá: đó là mặt của Grab. */
const DARK: typeof LIGHT = {
  ink: "#CFCDFF",
  primary: "#8C88FF",
  primaryDeep: "#B9B6FF",
  primarySoft: "#2E2B5E",
  navySoft: "#23305A",
  amberSoft: "#3D3528",
  roseSoft: "#47263C",
  text: "#F0EFFC",
  paper: "#1C1A38",
  canvas: "#100F22",
  field: "#282650",
  fog: "#211F42",
  line: "#2F2C57",
  border: "#4A4685",
  muted: "#AEABD0",
  disabled: "#74719B",
  danger: "#FF8A84",
  positive: "#7FE0AB",
  positiveSoft: "#1D3D45",
  warning: "#F7CE65",
  water: "#1F3560",
  map: "#171531",
  scrim: "rgba(6,5,18,0.64)",
  onColor: "#FFFFFF",
  onPrimary: "#14122E",
  onInk: "#14122E",
  brand: "#3B37A6",
  sun: "#F7CE65",
  outline: "#0A0918",
  shadow: "rgba(4,3,14,0.5)",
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
  : { shadowColor: "#25226B", shadowOpacity: 0.06, shadowRadius: 10, shadowOffset: { width: 0, height: 4 }, elevation: 2 });

/** Vùng chạm tối thiểu 44pt theo HIG/Material. */
export const HIT = 44;
