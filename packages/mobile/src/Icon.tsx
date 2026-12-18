/**
 * Bộ biểu tượng GoAn — vẽ riêng, lấy chất liệu từ chính logo:
 * - Màu chuyển chéo từ xanh navy (chữ G) sang xanh lá (con đường), cùng hướng như logo.
 * - Vạch kẻ đường nét đứt màu trắng khoét trên hình (con đường, voucher, tin nhắn).
 * - Ghim định vị khoét tròn như ghim trên chữ G.
 * Hình đặc, góc bo mềm; mũi tên và dấu tích giữ nét cho gọn.
 *
 * `brand`: tô màu chuyển của logo (ô lối tắt, tab đang chọn, chỗ nhận diện thương hiệu).
 * Không `brand`: một màu `color` (mặc định màu chữ) — dùng trong danh sách, nút, nền tối.
 */
import { useId } from "react";
import Svg, { Defs, LinearGradient, Mask, Path, Rect, Stop } from "react-native-svg";
import { color as palette, scheme } from "./theme";

type Glyph = { s?: string; c?: string; k?: string; dash?: string; t?: string; t2?: string; eo?: boolean };

const GLYPHS = {
  "home": { s: "M3.4 10.4 12 3.5l8.6 6.9V19a2.4 2.4 0 0 1-2.4 2.4H5.8A2.4 2.4 0 0 1 3.4 19z", c: "M9.8 21.4v-4.2a2.2 2.2 0 0 1 4.4 0v4.2z" },
  "search": { s: "M10.5 3a7.5 7.5 0 0 1 6.2 11.7l3.9 3.9a1.6 1.6 0 0 1-2.3 2.3l-3.9-3.9A7.5 7.5 0 1 1 10.5 3z", c: "M10.5 6.6a3.9 3.9 0 1 0 0 7.8 3.9 3.9 0 0 0 0-7.8z" },
  "map-pin": { s: "M12 22s-7.3-6.1-7.3-12a7.3 7.3 0 0 1 14.6 0c0 5.9-7.3 12-7.3 12z", c: "M12 7a3 3 0 1 0 0 6 3 3 0 0 0 0-6z" },
  "navigation": { s: "M9.2 2.5h5.6l6.2 19H3z", dash: "M12 4.5v15.5" },
  "crosshair": { s: "M12 4.5a7.5 7.5 0 1 1 0 15 7.5 7.5 0 0 1 0-15zM12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM12 9.6a2.4 2.4 0 1 1 0 4.8 2.4 2.4 0 0 1 0-4.8z", eo: true, t: "M12 1.8v2.4M12 19.8v2.4M1.8 12h2.4M19.8 12h2.4" },
  "arrow-left": { t: "M10 5.5 3.5 12l6.5 6.5M4 12h16.5" },
  "chevron-right": { t: "M9.5 5.5 16 12l-6.5 6.5" },
  "chevron-up": { t: "M5.5 15 12 8.5l6.5 6.5" },
  "chevron-down": { t: "M5.5 9 12 15.5 18.5 9" },
  "x": { t: "M6 6l12 12M18 6 6 18" },
  "check": { t: "M4.5 12.5l5 5 10-11" },
  "check-circle": { s: "M12 2.5a9.5 9.5 0 1 1 0 19 9.5 9.5 0 0 1 0-19z", k: "M7.8 12.3l2.9 2.9 5.5-5.9" },
  "clock": { s: "M12 2.5a9.5 9.5 0 1 1 0 19 9.5 9.5 0 0 1 0-19z", k: "M12 7v5.2l3.3 2.1" },
  "calendar": { s: "M7 2.5a1.2 1.2 0 0 1 1.2 1.2v.8h7.6v-.8a1.2 1.2 0 0 1 2.4 0v.8h.3A3.5 3.5 0 0 1 22 8v10a3.5 3.5 0 0 1-3.5 3.5h-13A3.5 3.5 0 0 1 2 18V8a3.5 3.5 0 0 1 3.5-3.5h.3v-.8A1.2 1.2 0 0 1 7 2.5z", c: "M5 10h14v7.5a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1z", t2: "M13.6 13.1h2.8v2.8h-2.8z" },
  "user": { s: "M12 3a4.2 4.2 0 1 1 0 8.4A4.2 4.2 0 0 1 12 3zM4 21c0-4.4 3.6-7.6 8-7.6s8 3.2 8 7.6z" },
  "users": { s: "M9 3.5a3.8 3.8 0 1 1 0 7.6 3.8 3.8 0 0 1 0-7.6zM1.8 20.5c0-3.9 3.2-6.8 7.2-6.8s7.2 2.9 7.2 6.8zM16.5 4.2a3.4 3.4 0 1 1 0 6.8 3.4 3.4 0 0 1 0-6.8zM17.8 13.9c2.6.5 4.4 2.9 4.4 6.6h-4.4c0-2.6-.9-4.9-2.6-6.4.8-.2 1.7-.3 2.6-.2z" },
  "user-plus": { s: "M9 3a4 4 0 1 1 0 8 4 4 0 0 1 0-8zM2 21c0-4.1 3.1-7 7-7 1.9 0 3.6.7 4.9 1.8A5.5 5.5 0 0 0 13 21zM18.5 13a4.5 4.5 0 1 1 0 9 4.5 4.5 0 0 1 0-9z", k: "M18.5 15.3v4.4M16.3 17.5h4.4" },
  "user-check": { s: "M9 3a4 4 0 1 1 0 8 4 4 0 0 1 0-8zM2 21c0-4.1 3.1-7 7-7 1.9 0 3.6.7 4.9 1.8A5.5 5.5 0 0 0 13 21zM18.5 13a4.5 4.5 0 1 1 0 9 4.5 4.5 0 0 1 0-9z", k: "M16.6 17.6l1.4 1.4 2.6-2.8" },
  "message-circle": { s: "M5.5 3.5h13a3.5 3.5 0 0 1 3.5 3.5v7.5a3.5 3.5 0 0 1-3.5 3.5h-6.7L6.5 22v-4h-1A3.5 3.5 0 0 1 2 14.5V7a3.5 3.5 0 0 1 3.5-3.5z", dash: "M7.5 10.8h9" },
  "phone": { s: "M6.6 3.2h2.6c.5 0 .9.3 1 .8l1.1 3.6c.1.4 0 .9-.4 1.2L9 10a11.5 11.5 0 0 0 5 5l1.2-1.9c.3-.4.8-.5 1.2-.4l3.6 1.1c.5.1.8.5.8 1v2.6a2.4 2.4 0 0 1-2.6 2.4C10.3 19.2 4.8 13.7 4.2 5.8a2.4 2.4 0 0 1 2.4-2.6z" },
  "send": { s: "M21.3 2.7 2.9 10.2a.8.8 0 0 0 0 1.5l7 2.6 2.6 7a.8.8 0 0 0 1.5 0z", k: "M10.3 13.7 15.8 8.2" },
  "share-2": { s: "M5 9.5h3v2H6v8h12v-8h-2v-2h3A1.5 1.5 0 0 1 20.5 11v9.5A1.5 1.5 0 0 1 19 22H5a1.5 1.5 0 0 1-1.5-1.5V11A1.5 1.5 0 0 1 5 9.5zM12 2.2l4.2 4.2-1.4 1.4L13 6v9h-2V6L9.2 7.8 7.8 6.4z" },
  "camera": { s: "M9 3.8h6l1.6 2.5H19a3 3 0 0 1 3 3V18a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3V9.3a3 3 0 0 1 3-3h2.4z", c: "M12 9.3a4.2 4.2 0 1 0 0 8.4 4.2 4.2 0 0 0 0-8.4z", t2: "M12 11.3a2.2 2.2 0 1 1 0 4.4 2.2 2.2 0 0 1 0-4.4z" },
  "file-text": { s: "M7 2h7.2L20 7.8v11.7a2.5 2.5 0 0 1-2.5 2.5h-10.5a2.5 2.5 0 0 1-2.5-2.5v-15A2.5 2.5 0 0 1 7 2z", k: "M14 2.5v3.8a1.5 1.5 0 0 0 1.5 1.5h4M8.3 13h7.4M8.3 16.5h4.5" },
  "list": { t: "M9 6.5h11M9 12h11M9 17.5h11", s: "M4.5 5a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3zM4.5 10.5a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3zM4.5 16a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3z" },
  "tag": { s: "M3 4.5A1.5 1.5 0 0 1 4.5 3h6.4c.6 0 1.2.2 1.6.7l8.6 8.6a1.8 1.8 0 0 1 0 2.5l-6 6a1.8 1.8 0 0 1-2.5 0l-8.9-8.6A2.2 2.2 0 0 1 3 10.6z", c: "M8.2 6.4a1.8 1.8 0 1 0 0 3.6 1.8 1.8 0 0 0 0-3.6z" },
  "gift": { s: "M3 8.5A1.5 1.5 0 0 1 4.5 7h15A1.5 1.5 0 0 1 21 8.5V11H3zM4.5 12.5h15v7A2.5 2.5 0 0 1 17 22H7a2.5 2.5 0 0 1-2.5-2.5zM12 7C10.6 3.5 6.6 3.2 6.9 5.6 7.1 7 9.5 7 12 7zM12 7c1.4-3.5 5.4-3.8 5.1-1.4-.2 1.4-2.6 1.4-5.1 1.4z", k: "M12 7v15" },
  "ticket": { s: "M4.5 5h15A2.5 2.5 0 0 1 22 7.5v2.1a2.4 2.4 0 0 0 0 4.8v2.1a2.5 2.5 0 0 1-2.5 2.5h-15A2.5 2.5 0 0 1 2 16.5v-2.1a2.4 2.4 0 0 0 0-4.8V7.5A2.5 2.5 0 0 1 4.5 5z", dash: "M15 7v10" },
  "star": { s: "M12 2.8l2.8 5.7 6.3.9-4.6 4.4 1.1 6.3L12 17.1l-5.6 3 1.1-6.3-4.6-4.4 6.3-.9z" },
  "star-solid": { s: "M12 2.8l2.8 5.7 6.3.9-4.6 4.4 1.1 6.3L12 17.1l-5.6 3 1.1-6.3-4.6-4.4 6.3-.9z" },
  "heart": { s: "M12 21S2.8 15.5 2.8 8.9A4.9 4.9 0 0 1 12 6.4a4.9 4.9 0 0 1 9.2 2.5C21.2 15.5 12 21 12 21z" },
  "shield": { s: "M12 2.3 20.5 5.3v6.2c0 5-3.6 8.9-8.5 10.5-4.9-1.6-8.5-5.5-8.5-10.5V5.3z", k: "M8.4 12.1l2.5 2.5 4.8-5" },
  "flag": { s: "M5 2.5a1.2 1.2 0 0 1 1.2 1.2v.8h11.3c.9 0 1.4 1 .9 1.7l-2.2 3.3 2.2 3.3c.5.7 0 1.7-.9 1.7H6.2v6.8a1.2 1.2 0 0 1-2.4 0V3.7A1.2 1.2 0 0 1 5 2.5z" },
  "alert-triangle": { s: "M10.3 3.6a2 2 0 0 1 3.4 0l8.3 14.4a2 2 0 0 1-1.7 3H3.7A2 2 0 0 1 2 18z", k: "M12 9v4.3", c: "M12 15.8a1.3 1.3 0 1 0 0 2.6 1.3 1.3 0 0 0 0-2.6z" },
  "alert-octagon": { s: "M8.1 2.5h7.8l5.6 5.6v7.8l-5.6 5.6H8.1l-5.6-5.6V8.1z", k: "M12 7.3v5.2", c: "M12 15a1.3 1.3 0 1 0 0 2.6 1.3 1.3 0 0 0 0-2.6z" },
  "sos": { s: "M12 1.8 22.2 12 12 22.2 1.8 12z", k: "M12 7.6v5", c: "M12 15a1.3 1.3 0 1 0 0 2.6 1.3 1.3 0 0 0 0-2.6z" },
  "credit-card": { s: "M5 4.5h14A3 3 0 0 1 22 7.5v9a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3v-9a3 3 0 0 1 3-3z", c: "M2 8.5h20v2.5H2zM5.5 14.5h5v2h-5z" },
  "briefcase": { s: "M9.5 3h5A2 2 0 0 1 16.5 5v1.5H19a3 3 0 0 1 3 3V18a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3V9.5a3 3 0 0 1 3-3h2.5V5a2 2 0 0 1 2-2z", c: "M9.5 5h5v1.5h-5z", k: "M2.5 12.5h19" },
  "car": { s: "M8.9 4.5h6.2a2.6 2.6 0 0 1 2.4 1.6l1.6 4h.4A2.5 2.5 0 0 1 22 12.6V17a1.5 1.5 0 0 1-1.5 1.5H20V20a1.5 1.5 0 0 1-3 0v-1.5H7V20a1.5 1.5 0 0 1-3 0v-1.5h-.5A1.5 1.5 0 0 1 2 17v-4.4a2.5 2.5 0 0 1 2.5-2.5h.4l1.6-4a2.6 2.6 0 0 1 2.4-1.6z", c: "M7.7 10.1 8.9 7h6.2l1.2 3.1zM5.5 13.2h2.6v2H5.5zM15.9 13.2h2.6v2h-2.6z" },
  "steering": { s: "M12 2.5a9.5 9.5 0 1 1 0 19 9.5 9.5 0 0 1 0-19z", c: "M12 6.2a5.8 5.8 0 0 0-5.7 4.7c1.8-.4 3.7-.6 5.7-.6s3.9.2 5.7.6A5.8 5.8 0 0 0 12 6.2zM6.5 13.4a5.8 5.8 0 0 0 4 4.2v-2.4a2.2 2.2 0 0 1-1.2-1.4zM17.5 13.4a5.8 5.8 0 0 1-4 4.2v-2.4a2.2 2.2 0 0 0 1.2-1.4z" },
  "power": { t: "M7 6.3a7.5 7.5 0 1 0 10 0M12 2.8v8.4" },
  "rotate-ccw": { t: "M4.5 12a7.5 7.5 0 1 0 2.2-5.3L4.5 9M4.5 4.5V9H9" },
  "image": { s: "M5 3.5h14A2.5 2.5 0 0 1 21.5 6v12a2.5 2.5 0 0 1-2.5 2.5H5A2.5 2.5 0 0 1 2.5 18V6A2.5 2.5 0 0 1 5 3.5z", c: "M4.5 18.5l5-5.5 3.5 3.8 2.5-2.6 4 4.3zM16.5 6.7a1.8 1.8 0 1 0 0 3.6 1.8 1.8 0 0 0 0-3.6z" },
  "bell": { s: "M12 2.5a6.3 6.3 0 0 1 6.3 6.3v4.4l1.6 2.6c.4.7-.1 1.6-.9 1.6H5c-.8 0-1.3-.9-.9-1.6l1.6-2.6V8.8A6.3 6.3 0 0 1 12 2.5zM9.5 19h5a2.5 2.5 0 0 1-5 0z" },
  "truck": { s: "M8.9 4.5h6.2a2.6 2.6 0 0 1 2.4 1.6l1.6 4h.4A2.5 2.5 0 0 1 22 12.6V17a1.5 1.5 0 0 1-1.5 1.5H20V20a1.5 1.5 0 0 1-3 0v-1.5H7V20a1.5 1.5 0 0 1-3 0v-1.5h-.5A1.5 1.5 0 0 1 2 17v-4.4a2.5 2.5 0 0 1 2.5-2.5h.4l1.6-4a2.6 2.6 0 0 1 2.4-1.6z", c: "M7.7 10.1 8.9 7h6.2l1.2 3.1zM5.5 13.2h2.6v2H5.5zM15.9 13.2h2.6v2h-2.6z" },
} satisfies Record<string, Glyph>;

export type IconName = keyof typeof GLYPHS;
export const ICON_NAMES = Object.keys(GLYPHS) as IconName[];
// Trên nền tối, navy của logo chìm mất: dùng cặp màu sáng hơn cùng sắc độ.
const STOPS = { light: ["#14386A", "#2DA845"], dark: ["#8DB8F2", "#5BD07E"] } as const;

export function Icon({ name, size = 22, color, brand, style }: {
  name: IconName; size?: number; color?: string; brand?: boolean; style?: object;
  /** @deprecated giữ để tương thích, không còn dùng */ accent?: string;
  /** @deprecated */ mono?: boolean;
  /** @deprecated */ strokeWidth?: number;
}) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const g: Glyph = GLYPHS[name] ?? GLYPHS.x;
  const fill = brand ? `url(#g${uid})` : color ?? palette.text;
  const masked = !!(g.c || g.k || g.dash);
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" style={style as never} accessibilityElementsHidden importantForAccessibility="no">
      <Defs>
        {brand ? (
          <LinearGradient id={`g${uid}`} x1="3" y1="3" x2="21" y2="21" gradientUnits="userSpaceOnUse">
            <Stop offset="0.35" stopColor={STOPS[scheme()][0]} />
            <Stop offset="1" stopColor={STOPS[scheme()][1]} />
          </LinearGradient>
        ) : null}
        {masked ? (
          <Mask id={`m${uid}`} maskUnits="userSpaceOnUse" x="0" y="0" width="24" height="24">
            <Rect width="24" height="24" fill="#fff" />
            {g.c ? <Path d={g.c} fill="#000" /> : null}
            {g.k ? <Path d={g.k} stroke="#000" strokeWidth={2.1} strokeLinecap="round" strokeLinejoin="round" fill="none" /> : null}
            {g.dash ? <Path d={g.dash} stroke="#000" strokeWidth={1.9} strokeLinecap="round" strokeDasharray="2.4 2.8" fill="none" /> : null}
          </Mask>
        ) : null}
      </Defs>
      {g.s ? <Path d={g.s} fill={fill} fillRule={g.eo ? "evenodd" : "nonzero"} mask={masked ? `url(#m${uid})` : undefined} /> : null}
      {g.t2 ? <Path d={g.t2} fill={fill} /> : null}
      {g.t ? <Path d={g.t} stroke={fill} strokeWidth={2.1} strokeLinecap="round" strokeLinejoin="round" fill="none" /> : null}
    </Svg>
  );
}
