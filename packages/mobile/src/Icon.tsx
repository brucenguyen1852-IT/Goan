/**
 * Bộ biểu tượng GoAn — vẽ riêng cho app, không dùng bộ có sẵn.
 *
 * Lưới 24, nét 1.8 bo tròn. Dấu hiệu nhận diện: mỗi biểu tượng có MỘT chi tiết "điểm nhấn" màu
 * xanh lá GoAn (cửa nhà, kim đồng hồ, đầu ghim, đèn xe…) — như vạch kẻ đường trên nền đen.
 * Biểu tượng cảnh báo dùng chung một màu (điểm nhấn theo màu nét) để không lẫn với trạng thái tốt.
 * Trên nền màu (nút, thẻ thương hiệu) truyền `mono` để cả biểu tượng một màu.
 */
import Svg, { Path } from "react-native-svg";
import type { StyleProp, ViewStyle } from "react-native";
import { color as palette } from "./theme";

type Glyph = { d: string; a?: string; af?: boolean; ai?: boolean; aw?: number };

const GLYPHS = {
  "home": { d: "M4 10.5 12 4l8 6.5V19a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 19z", a: "M10 20.5v-5h4v5" },
  "search": { d: "M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0z", a: "M15.5 15.5 20 20" },
  "map-pin": { d: "M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11z", a: "M14.3 10a2.3 2.3 0 1 1-4.6 0 2.3 2.3 0 0 1 4.6 0z", af: true },
  "navigation": { d: "M12 3.5 19.5 20 12 16.5 4.5 20z", a: "M12 3.5v13" },
  "crosshair": { d: "M18.5 12a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0zM12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3", a: "M14 12a2 2 0 1 1-4 0 2 2 0 0 1 4 0z", af: true },
  "arrow-left": { d: "M10 5.5 3.5 12l6.5 6.5M4 12h16.5" },
  "chevron-right": { d: "M9.5 5.5 16 12l-6.5 6.5" },
  "chevron-up": { d: "M5.5 15 12 8.5l6.5 6.5" },
  "chevron-down": { d: "M5.5 9 12 15.5 18.5 9" },
  "x": { d: "M6 6l12 12M18 6 6 18" },
  "check": { d: "M4.5 12.5l5 5 10-11" },
  "check-circle": { d: "M20.5 12a8.5 8.5 0 1 1-17 0 8.5 8.5 0 0 1 17 0z", a: "M8.2 12.3l2.6 2.6 5-5.4" },
  "clock": { d: "M20.5 12a8.5 8.5 0 1 1-17 0 8.5 8.5 0 0 1 17 0z", a: "M12 7.5V12l3 2" },
  "calendar": { d: "M6.5 5h11a3 3 0 0 1 3 3v9.5a3 3 0 0 1-3 3h-11a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3zM8 3v4M16 3v4M3.5 10h17", a: "M14.5 13.5H17V16h-2.5z", af: true },
  "user": { d: "M15.5 7.5a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0zM4.5 20.5c.6-3.8 3.7-6 7.5-6s6.9 2.2 7.5 6" },
  "users": { d: "M13 7.5a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0zM2.5 20c.5-3.5 3.3-5.5 7-5.5s6.5 2 7 5.5", a: "M15.5 4.3a3.5 3.5 0 0 1 0 6.4M18 14.8c2 .7 3.2 2.5 3.5 5.2" },
  "user-plus": { d: "M12.5 7.5a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0zM2.5 20c.5-3.5 3.3-5.5 6.5-5.5s6 2 6.5 5.5", a: "M19 8v6M16 11h6" },
  "user-check": { d: "M12.5 7.5a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0zM2.5 20c.5-3.5 3.3-5.5 6.5-5.5s6 2 6.5 5.5", a: "M16 11.5l2 2 3.5-4" },
  "message-circle": { d: "M5.5 4.5h13A2.5 2.5 0 0 1 21 7v8a2.5 2.5 0 0 1-2.5 2.5H11l-4.5 3.5v-3.5h-1A2.5 2.5 0 0 1 3 15V7a2.5 2.5 0 0 1 2.5-2.5z", a: "M8 11h.01M12 11h.01M16 11h.01", aw: 2.6 },
  "phone": { d: "M6.6 3.5h2.6l1.4 4-2 1.4a11 11 0 0 0 6.5 6.5l1.4-2 4 1.4v2.6a2.1 2.1 0 0 1-2.3 2.1C10.4 19 5 13.6 4.5 5.8a2.1 2.1 0 0 1 2.1-2.3z", a: "M14.5 4a6 6 0 0 1 5.5 5.5" },
  "send": { d: "M20.5 3.5 3.5 10.5l7 3 3 7z", a: "M10.5 13.5l10-10" },
  "share-2": { d: "M8 9.5H6.5a2 2 0 0 0-2 2V18a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-6.5a2 2 0 0 0-2-2H16", a: "M12 14.5V3.5M8.5 7 12 3.5 15.5 7" },
  "camera": { d: "M4.5 7.5h3l1.6-2.5h5.8l1.6 2.5h3a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2h-15a2 2 0 0 1-2-2V9.5a2 2 0 0 1 2-2z", a: "M15.3 13.5a3.3 3.3 0 1 1-6.6 0 3.3 3.3 0 0 1 6.6 0z" },
  "file-text": { d: "M14 3.5H7a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-10zM14 3.5v5h5", a: "M8.5 13h7M8.5 16.5H13" },
  "list": { d: "M9 6.5h11M9 12h11M9 17.5h11", a: "M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01", aw: 2.8 },
  "tag": { d: "M3.5 5.5v5.3a2 2 0 0 0 .6 1.4l8.2 8.2a2 2 0 0 0 2.8 0l5.1-5.1a2 2 0 0 0 0-2.8L12 4.1a2 2 0 0 0-1.4-.6H5.5a2 2 0 0 0-2 2z", a: "M9.5 8.5a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0z", af: true },
  "gift": { d: "M4.5 11h15v8a1.5 1.5 0 0 1-1.5 1.5H6A1.5 1.5 0 0 1 4.5 19zM3.5 7.5h17V11h-17zM12 7.5v13", a: "M12 7.5C10.5 4 7 4 7.2 6s3 1.5 4.8 1.5zM12 7.5c1.5-3.5 5-3.5 4.8-1.5S13.8 7.5 12 7.5z" },
  "ticket": { d: "M4.5 6h15A1.5 1.5 0 0 1 21 7.5V10a2 2 0 0 0 0 4v2.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 16.5V14a2 2 0 0 0 0-4V7.5A1.5 1.5 0 0 1 4.5 6z", a: "M15 7.8v1.4M15 11.3v1.4M15 14.8v1.4" },
  "star": { d: "M12 3.8l2.5 5.1 5.6.8-4 4 1 5.6-5.1-2.7-5 2.7 1-5.6-4.1-4 5.6-.8z" },
  "star-solid": { d: "M12 3.8l2.5 5.1 5.6.8-4 4 1 5.6-5.1-2.7-5 2.7 1-5.6-4.1-4 5.6-.8z", a: "M12 3.8l2.5 5.1 5.6.8-4 4 1 5.6-5.1-2.7-5 2.7 1-5.6-4.1-4 5.6-.8z", af: true },
  "heart": { d: "M12 19.8S3.8 15 3.8 9.2A4.3 4.3 0 0 1 12 7a4.3 4.3 0 0 1 8.2 2.2c0 5.8-8.2 10.6-8.2 10.6z" },
  "shield": { d: "M12 3.5 19.5 6v5.6c0 4.5-3.2 7.9-7.5 9.4-4.3-1.5-7.5-4.9-7.5-9.4V6z", a: "M9 12.2l2.2 2.2 4-4.4" },
  "flag": { d: "M5 21V4", a: "M5 4.5h11l-2.2 4 2.2 4H5" },
  "alert-triangle": { d: "M10.3 4.3 2.9 17.2a2 2 0 0 0 1.7 3h14.8a2 2 0 0 0 1.7-3L13.7 4.3a2 2 0 0 0-3.4 0z", a: "M12 9.5v4M12 17h.01", ai: true },
  "alert-octagon": { d: "M8.3 3.5h7.4l4.8 4.8v7.4l-4.8 4.8H8.3l-4.8-4.8V8.3z", a: "M12 8v4.5M12 16h.01", ai: true },
  "credit-card": { d: "M5 5.5h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2zM3 10h18", a: "M6.5 15h3" },
  "briefcase": { d: "M5 7.5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2zM9 7.5v-2A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5v2", a: "M3 13h18" },
  "car": { d: "M4.5 11.5 6.6 6.4A2 2 0 0 1 8.5 5h7a2 2 0 0 1 1.9 1.4l2.1 5.1M3.5 11.5h17v5a1.5 1.5 0 0 1-1.5 1.5H5a1.5 1.5 0 0 1-1.5-1.5zM5.5 18v1.5M18.5 18v1.5", a: "M6.5 14.8h2M15.5 14.8h2" },
  "steering": { d: "M20.5 12a8.5 8.5 0 1 1-17 0 8.5 8.5 0 0 1 17 0zM3.8 10.8c2.7-.7 5.4-1 8.2-1s5.5.3 8.2 1M12 14.5v6", a: "M14 12.5a2 2 0 1 1-4 0 2 2 0 0 1 4 0z", af: true },
  "power": { d: "M7.2 6.5a7.5 7.5 0 1 0 9.6 0", a: "M12 3v8" },
  "rotate-ccw": { d: "M4.5 12a7.5 7.5 0 1 0 2.2-5.3L4.5 9", a: "M4.5 4.5V9H9" },
  "image": { d: "M5.5 4h13A2.5 2.5 0 0 1 21 6.5v11a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5v-11A2.5 2.5 0 0 1 5.5 4zM3.5 17l5-5 4 4 3-3 5 5", a: "M17 8.5a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0z", af: true },
  "bell": { d: "M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15z", a: "M10 21h4" },
  "sos": { d: "M12 3.5 20.5 12 12 20.5 3.5 12z", a: "M12 8.5v4M12 15.5h.01", ai: true },
  "truck": { d: "M4.5 11.5 6.6 6.4A2 2 0 0 1 8.5 5h7a2 2 0 0 1 1.9 1.4l2.1 5.1M3.5 11.5h17v5a1.5 1.5 0 0 1-1.5 1.5H5a1.5 1.5 0 0 1-1.5-1.5zM5.5 18v1.5M18.5 18v1.5", a: "M6.5 14.8h2M15.5 14.8h2" },
} satisfies Record<string, Glyph>;

export type IconName = keyof typeof GLYPHS;
export const ICON_NAMES = Object.keys(GLYPHS) as IconName[];

export function Icon({ name, size = 22, color, accent, mono, strokeWidth = 1.8, style }: {
  name: IconName; size?: number; color?: string; accent?: string; mono?: boolean; strokeWidth?: number; style?: StyleProp<ViewStyle>;
}) {
  const g: Glyph = GLYPHS[name] ?? GLYPHS.x;
  const main = color ?? palette.text;
  const acc = mono || g.ai ? main : accent ?? palette.green;
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" style={style as never} accessibilityElementsHidden importantForAccessibility="no">
      <Path d={g.d} stroke={main} strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" />
      {g.a ? (g.af ? <Path d={g.a} fill={acc} /> : <Path d={g.a} stroke={acc} strokeWidth={g.aw ?? strokeWidth} strokeLinecap="round" strokeLinejoin="round" />) : null}
    </Svg>
  );
}
