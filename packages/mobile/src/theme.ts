/**
 * Token giao diện dùng chung cho app khách và app tài xế.
 *
 * Hướng thiết kế: tối giản kiểu Uber — đen trắng, chữ to, bản đồ chiếm phần lớn màn hình.
 * Màu chỉ xuất hiện khi mang nghĩa: đỏ là huỷ hoặc nguy hiểm, xanh lá là tiền đã vào ví.
 * Đừng thêm màu thương hiệu thứ hai; nút chính luôn là nền đen chữ trắng.
 */
export const color = {
  ink: "#000000",
  paper: "#FFFFFF",
  field: "#EEEEEE",
  fog: "#F3F3F3",
  line: "#E8E8E8",
  muted: "#545454",
  disabled: "#757575",
  danger: "#E11900",
  positive: "#05944F",
  warning: "#A35A00",
  water: "#C3D7E2",
} as const;

export const radius = { control: 8, card: 12, sheet: 16, pill: 999 } as const;

export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 20, xxl: 28 } as const;

/** Một họ chữ, nhiều cỡ. Inter Tight nạp bằng expo-font trong _layout của mỗi app. */
export const font = {
  regular: "InterTight_400Regular",
  medium: "InterTight_500Medium",
  semibold: "InterTight_600SemiBold",
  bold: "InterTight_700Bold",
} as const;

export const type = {
  display: { fontFamily: font.bold, fontSize: 28, lineHeight: 32, letterSpacing: -0.6 },
  title: { fontFamily: font.semibold, fontSize: 18, lineHeight: 24, letterSpacing: -0.2 },
  body: { fontFamily: font.regular, fontSize: 16, lineHeight: 23 },
  bodyStrong: { fontFamily: font.semibold, fontSize: 17, lineHeight: 23 },
  caption: { fontFamily: font.regular, fontSize: 14.5, lineHeight: 20, color: color.muted },
  money: { fontFamily: font.bold, fontSize: 20, fontVariant: ["tabular-nums" as const] },
} as const;

/** Vùng chạm tối thiểu 44pt theo HIG/Material. */
export const HIT = 44;
