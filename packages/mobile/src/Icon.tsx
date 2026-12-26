/**
 * Bộ biểu tượng GoAn, vẽ riêng theo cấu tạo của chính logo:
 *  - Chữ G là một vòng HỞ, chỗ hở là con đường xanh. Biểu tượng nào cũng vậy: viền navy ngắt một
 *    đoạn, đoạn đó (hoặc chi tiết mang nghĩa: kim, dấu tích, nút bấm) là mảnh xanh lá.
 *  - Nét 2 trên khung 24, đầu nét cắt phẳng như đầu chữ G, góc nối bo nhẹ.
 *  - `solid`: bản đặc cho mục đang chọn và chỗ cần nhìn thấy từ xa.
 *
 * Mảnh xanh chỉ hiện khi biểu tượng mang màu chữ. Truyền `color` khác (trắng trên nút, đỏ cảnh báo,
 * xám mờ) hoặc `mono` thì cả hình một màu: hai màu trên nền màu chỉ làm rối.
 */
import { useId } from "react";
import Svg, { Defs, Mask, Path, Rect } from "react-native-svg";
import { color as palette, scheme } from "./theme";

/** Cung tròn theo chiều kim đồng hồ, góc 0 ở hướng 12 giờ. */
const arc = (cx: number, cy: number, r: number, from: number, to: number) => {
  const at = (a: number) => `${(cx + r * Math.sin((a * Math.PI) / 180)).toFixed(2)} ${(cy - r * Math.cos((a * Math.PI) / 180)).toFixed(2)}`;
  return `M${at(from)}A${r} ${r} 0 ${to - from > 180 ? 1 : 0} 1 ${at(to)}`;
};
const ring = (cx: number, cy: number, r: number) => `M${cx - r} ${cy}a${r} ${r} 0 1 0 ${r * 2} 0a${r} ${r} 0 1 0 ${-r * 2} 0z`;

/** l/f: nét/mảng chính. a/af: nét/mảng xanh. */
type Line = { l?: string; f?: string; a?: string; af?: string };
/** s: mảng đặc. k: nét khoét. g/gs: mảng/nét xanh, tự chừa khe quanh nó. */
type Solid = { s: string; k?: string; g?: string; gs?: string; eo?: boolean };

const CAR: Line = { l: "M4 16.8v-4.3c0-1 .5-1.7 1.4-2L7 6.2C7.4 5.2 8.2 4.6 9.3 4.6h5.4c1.1 0 1.9.6 2.3 1.6l1.6 4.3c.9.3 1.4 1 1.4 2v4.3zM6 10.5h12M6 17v3M18 17v3", a: "M6.6 13.7h2.9M14.5 13.7h2.9" };

const GLYPHS = {
  "home": { l: "M20 12.6V10.5L12 4 4 10.5V18.5A1.5 1.5 0 0 0 5.5 20H9.3", af: "M11.5 12.8h3.1L20.6 21h-9.1z" },
  "search": { l: `${arc(10.5, 10.5, 6.5, 82, 368)}M15.2 15.2 21 21`, a: arc(10.5, 10.5, 6.5, 24, 66) },
  "map-pin": { l: "M12 21.2C9.5 18.8 5 14.6 5 10a7 7 0 0 1 14 0c0 4.6-4.5 8.8-7 11.2z", af: ring(12, 10, 2.5) },
  "navigation": { l: "M11 5.2 4.8 19.4 11 16.6", af: "M13 2.6 20.8 20.6 13 17.1z" },
  "crosshair": { l: `${ring(12, 12, 6.5)}M12 2v3.5M12 18.5V22M2 12h3.5M18.5 12H22`, af: ring(12, 12, 2.4) },
  "arrow-left": { l: "M10.5 5 3.8 12l6.7 7M4.2 12H21" },
  "chevron-right": { l: "M9 5l7 7-7 7" },
  "chevron-up": { l: "M5 15.5l7-7 7 7" },
  "chevron-down": { l: "M5 8.5l7 7 7-7" },
  "x": { l: "M5.5 5.5l13 13M18.5 5.5l-13 13" },
  "check": { l: "M4 12.5l5.5 5.5L20.5 6" },
  "check-circle": { l: arc(12, 12, 9, 72, 372), a: "M7.8 11.6l3.7 3.7L20.6 5.2" },
  "clock": { l: `${arc(12, 12, 9, 78, 372)}M12 6.8V12l3.8 2.5`, a: arc(12, 12, 9, 26, 64) },
  "calendar": { l: "M20 11V7.5A1.5 1.5 0 0 0 18.5 6h-13A1.5 1.5 0 0 0 4 7.5v11A1.5 1.5 0 0 0 5.5 20H11M4 10.5h16M8 3v5M16 3v5", a: "M13.3 17l2.7 2.7 5.2-5.7" },
  "user": { l: `${ring(12, 7.8, 3.9)}M4.4 20.6c.4-3.9 3.3-6.1 6.8-6.2`, a: "M14 14.7c3 .6 5.2 2.7 5.6 5.9" },
  "users": { l: `${ring(9, 8, 3.6)}M2.3 20c.4-3.7 3.1-5.9 6.7-5.9s6.3 2.2 6.7 5.9`, a: "M15.4 4.7a3.6 3.6 0 0 1 0 6.6M17.3 14.5c2.5.8 4.1 2.7 4.4 5.5" },
  "user-plus": { l: `${ring(10, 7.8, 3.8)}M2.8 20.5c.4-3.9 3.3-6.3 7.2-6.3 1 0 1.9.1 2.7.4`, a: "M18 13.5v7.5M14.2 17.3h7.6" },
  "user-check": { l: `${ring(10, 7.8, 3.8)}M2.8 20.5c.4-3.9 3.3-6.3 7.2-6.3 1 0 1.9.1 2.7.4`, a: "M14 17.7l2.8 2.8 5-5.5" },
  "message-circle": { l: "M20.5 9.5V6A1.5 1.5 0 0 0 19 4.5H5A1.5 1.5 0 0 0 3.5 6v9.5A1.5 1.5 0 0 0 5 17h2.5v4l4.7-4H19a1.5 1.5 0 0 0 1.5-1.5v-1.8", a: "M7.5 10.8h3.3M13.2 10.8h3.3" },
  "phone": { l: "M8.3 4H5.4A1.4 1.4 0 0 0 4 5.5C4.5 13.6 10.4 19.5 18.5 20a1.4 1.4 0 0 0 1.5-1.4v-2.9l-4.3-1.6-2 2c-2.6-1.2-4.6-3.2-5.8-5.8l2-2z", a: "M13.5 3.8a6.7 6.7 0 0 1 6.7 6.7M13.5 7.5a3 3 0 0 1 3 3" },
  "phone-down": { f: "M2.8 14.6c5.2-5.1 13.2-5.1 18.4 0l-2.7 3.2-3.8-1.7v-2.8c-1.7-.5-3.7-.5-5.4 0v2.8l-3.8 1.7z" },
  "mic": { l: "M12 3a3 3 0 0 0-3 3v5.5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5.5 11.5a6.5 6.5 0 0 0 13 0", a: "M12 18v3M8.3 21h7.4" },
  "mic-off": { l: "M9 9.5v2a3 3 0 0 0 4.6 2.5M15 10.5V6a3 3 0 0 0-5.7-1.3M5.5 11.5a6.5 6.5 0 0 0 9.8 5.6M18.5 11.5a6.4 6.4 0 0 1-.6 2.7M12 18v3M8.3 21h7.4", a: "M4 3.5l16.5 17" },
  "range": { l: `${arc(12, 12, 9, 78, 372)}${ring(12, 12, 4.8)}`, a: arc(12, 12, 9, 26, 64), af: ring(12, 12, 1.7) },
  "send": { l: "M9.6 13.2 3 10.4 21 3.3 14 21l-2.6-6.1", a: "M10 14.2 16 8.2" },
  "share-2": { l: "M8.5 9.5H5V20.5h14V9.5h-3.5", a: "M12 15.5V4M7.7 7.8 12 3.5l4.3 4.3" },
  "camera": { l: "M8.3 6.5 9.7 4h4.6l1.4 2.5h3.8A1.5 1.5 0 0 1 21 8v10.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5V8a1.5 1.5 0 0 1 1.5-1.5z", a: ring(12, 13, 3.4) },
  "file-text": { l: "M13.5 3H6.5A1.5 1.5 0 0 0 5 4.5v15A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5V8.5zM13.5 3.3v5.4H19", a: "M8.5 13h7M8.5 16.8h4.2" },
  "list": { l: "M9.5 6H21M9.5 12H21M9.5 18H21", af: "M3 4.4h3.2v3.2H3zM3 10.4h3.2v3.2H3zM3 16.4h3.2v3.2H3z" },
  "tag": { l: "M3.5 4.5a1 1 0 0 1 1-1h7.2L20.5 12.3a1.4 1.4 0 0 1 0 2l-6.2 6.2a1.4 1.4 0 0 1-2 0L3.5 11.7z", af: ring(8.3, 8.3, 1.9) },
  "gift": { l: "M3.5 8h17v4h-17zM5 12v8.5h14V12", a: "M12 8v12.5M12 7.7C8 7.7 6.9 6.4 7.2 4.9 7.7 3 11 3 12 7.7M12 7.7c4 0 5.1-1.3 4.8-2.8C16.3 3 13 3 12 7.7" },
  "ticket": { l: "M4.5 5.5h15A1.5 1.5 0 0 1 21 7v2.7a2.3 2.3 0 0 0 0 4.6V17a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17v-2.7a2.3 2.3 0 0 0 0-4.6V7a1.5 1.5 0 0 1 1.5-1.5z", a: "M14 7.3v2.4M14 10.8v2.4M14 14.3v2.4" },
  "star": { l: "M12 3.6l2.6 5.4 5.9.8-4.3 4.1 1.1 5.8L12 16.9l-5.3 2.8 1.1-5.8-4.3-4.1 5.9-.8z" },
  "star-solid": { f: "M12 2.2l3.1 6.2 6.8 1-4.9 4.8 1.2 6.8L12 17.8 5.8 21 7 14.2 2.1 9.4l6.8-1z" },
  "heart": { l: "M20.7 8.2c.8 4.8-4 8.9-8.7 12.3C7 17 3 13.3 3 9a4.7 4.7 0 0 1 9-2", a: "M13.7 5.3a4.7 4.7 0 0 1 5.7.4" },
  "shield": { l: "M19.5 10V6L12 3.2 4.5 6v5.5c0 4.4 3 7.7 7.5 9.5 3.6-1.4 6.2-3.9 7.1-7.2", a: "M8.2 11.4l3 3 6.3-6.3" },
  "flag": { l: "M5 2.8V21.5", a: "M5.5 4.3H19L15.8 9 19 13.7H5.5" },
  "alert-triangle": { l: "M10.9 4.2 2.9 18.3A1.3 1.3 0 0 0 4 20.2h16a1.3 1.3 0 0 0 1.1-1.9l-8-14.1a1.3 1.3 0 0 0-2.2 0zM12 9v5", f: "M10.8 15.7h2.4v2.3h-2.4z" },
  "alert-octagon": { l: "M8.3 3h7.4L21 8.3v7.4L15.7 21H8.3L3 15.7V8.3zM12 7.2v6", f: "M10.8 14.9h2.4v2.3h-2.4z" },
  "sos": { l: "M6.5 17.5V14a5.5 5.5 0 0 1 11 0v3.5M3.5 20h17V17.5h-17zM12 14v3", a: "M12 2.5v3.3M4 6l2.3 2.3M20 6l-2.3 2.3" },
  "credit-card": { l: "M4.5 5h15A1.5 1.5 0 0 1 21 6.5v11a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5v-11A1.5 1.5 0 0 1 4.5 5zM3 9.8h18", a: "M6.5 15h4.5" },
  "wallet": { l: "M18.5 7.5V5.5A1.5 1.5 0 0 0 17 4H5.5a2 2 0 0 0 0 4H19.5A1.5 1.5 0 0 1 21 9.5v1.3M21 17.2v1.3a1.5 1.5 0 0 1-1.5 1.5H5.5A2 2 0 0 1 3.5 18V6", af: "M15.8 11.5H22v5h-6.2a2.5 2.5 0 0 1 0-5z" },
  "briefcase": { l: "M4.5 7.5h15A1.5 1.5 0 0 1 21 9v9.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5V9a1.5 1.5 0 0 1 1.5-1.5zM8.5 7.3V4h7v3.3M3 13h6.5M14.5 13H21", af: "M10.5 11.3h3v3.9h-3z" },
  "car": CAR,
  "truck": CAR,
  "steering": { l: `${arc(12, 12, 9, 22, 338)}M3.3 11.2c5.4-1.7 12-1.7 17.4 0M12 14v6.8`, f: ring(12, 12.2, 2.6), a: arc(12, 12, 9, -11, 11) },
  "power": { l: arc(12, 13, 8, 36, 324), a: "M12 2.5V12" },
  "rotate-ccw": { l: arc(12, 12.5, 8, 60, 285), a: "M4.2 4v5.5H9.7M4.7 9A8 8 0 0 1 16.5 5.9" },
  "image": { l: "M4.5 4h15A1.5 1.5 0 0 1 21 5.5v13a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5v-13A1.5 1.5 0 0 1 4.5 4zM3.5 17.5 9 11.5l7.5 8", af: ring(15.8, 9, 1.9) },
  "bell": { l: "M6 16.5V10a6 6 0 0 1 12 0v6.5l1.5 1.5H4.5zM12 2v2.2", a: "M9.3 20.7h5.4" },
  "headset": { l: "M4 14.5V12a8 8 0 0 1 16 0v2.5M4 13h3.5v6H5.5A1.5 1.5 0 0 1 4 17.5zM20 13h-3.5v6h2a1.5 1.5 0 0 0 1.5-1.5z", a: "M18.3 19v.5a2 2 0 0 1-2 2H12.5" },
  "log-out": { l: "M13.5 4h-7A1.5 1.5 0 0 0 5 5.5v13A1.5 1.5 0 0 0 6.5 20h7", a: "M10 12h11M16.5 7.2 21.3 12l-4.8 4.8" },
  "medal": { l: `${ring(12, 15, 5.8)}M8.5 10 5 3h5l2 4 2-4h5l-3.5 7`, af: "M12 11.7l1 2.2 2.4.3-1.8 1.6.5 2.4-2.1-1.2-2.1 1.2.5-2.4-1.8-1.6 2.4-.3z" },
  "sun": { l: ring(12, 12, 4.2), a: "M12 2v3.2M12 18.8V22M2 12h3.2M18.8 12H22M4.9 4.9l2.3 2.3M16.8 16.8l2.3 2.3M4.9 19.1l2.3-2.3M16.8 7.2l2.3-2.3" },
  "moon": { l: "M20 14.6A8.5 8.5 0 1 1 9.4 4a7 7 0 0 0 10.6 10.6z", af: "M17 2.6l.9 2.5 2.5.9-2.5.9-.9 2.5-.9-2.5-2.5-.9 2.5-.9z" },
  "device": { l: "M8 2.8h8A1.5 1.5 0 0 1 17.5 4.3v15.4a1.5 1.5 0 0 1-1.5 1.5H8a1.5 1.5 0 0 1-1.5-1.5V4.3A1.5 1.5 0 0 1 8 2.8z", a: "M10 17.8h4" },
  "globe": { l: `${arc(12, 12, 9, 78, 372)}M3.3 12h17.4M12 3c-5 5-5 13 0 18 3.3-3.3 4.4-7.9 3.3-12.2`, a: arc(12, 12, 9, 26, 64) },
  "demand": { l: "M5 20.5V14M12 20.5V9", a: "M19 20.5V3.5" },
} satisfies Record<string, Line>;

const SOLIDS: Partial<Record<keyof typeof GLYPHS, Solid>> = {
  "home": { s: "M12 2.7 2.8 10.1V19A2 2 0 0 0 4.8 21h14.4a2 2 0 0 0 2-2v-8.9z", g: "M10.7 12.6h3.3L20 21.4h-9.3z" },
  "clock": { s: ring(12, 12, 9.6), k: "M12 6.5V12.2l3.7 2.4", gs: arc(12, 12, 8.4, 24, 66) },
  "message-circle": { s: "M4.8 3.5h14.4a2 2 0 0 1 2 2V16a2 2 0 0 1-2 2h-6.9l-5.3 4.3V18H4.8a2 2 0 0 1-2-2V5.5a2 2 0 0 1 2-2z", k: "M6.8 10.8h2.8M10.7 10.8h2.8M14.6 10.8h2.8" },
  "user": { s: `${ring(12, 7.4, 4.7)}M3 21.5c.3-5 4-8 9-8s8.7 3 9 8z`, g: "M13.7 13.2c4.3.4 7.1 3.3 7.4 8.3h-4z" },
  "steering": { s: `${ring(12, 12, 9.8)}M12 5.3c-3 0-5.5 1.9-6.4 4.6 4.2-1.1 8.6-1.1 12.8 0C17.5 7.2 15 5.3 12 5.3zM5.4 13.4c.5 2.5 2.4 4.5 4.9 5.1v-2.3c0-1.5-1-2.7-2.4-2.8zM18.6 13.4c-.5 2.5-2.4 4.5-4.9 5.1v-2.3c0-1.5 1-2.7 2.4-2.8z`, eo: true, gs: arc(12, 12, 8.3, -16, 16) },
  "wallet": { s: "M5.5 3.5h11.7a1.8 1.8 0 0 1 1.8 1.8v2h.4A1.8 1.8 0 0 1 21.2 9v10a1.8 1.8 0 0 1-1.8 1.8H5.5A2.7 2.7 0 0 1 2.8 18V6.2a2.7 2.7 0 0 1 2.7-2.7z", k: "M5.8 7.1h10.7", g: "M15.3 11.5H22.5v5.2h-7.2a2.6 2.6 0 0 1 0-5.2z" },
};

export type IconName = keyof typeof GLYPHS;
export const ICON_NAMES = Object.keys(GLYPHS) as IconName[];

export function Icon({ name, size = 22, color, solid, mono, style }: {
  name: IconName; size?: number; color?: string;
  /** Bản đặc (mục đang chọn). Hình chưa có bản đặc thì vẫn vẽ nét. */ solid?: boolean;
  /** Bỏ mảnh xanh, cả hình một màu. */ mono?: boolean;
  style?: object;
}) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const main = color ?? palette.text;
  const twoTone = !mono && (main === palette.text || main === palette.ink);
  // Nền tối: xanh lá đậm của logo chìm, dùng bản sáng cùng sắc.
  const green = !twoTone ? main : scheme() === "dark" ? palette.greenDeep : palette.green;
  const g: Line = GLYPHS[name] ?? GLYPHS.x;
  const b = solid ? SOLIDS[name] : undefined;
  const pen = { strokeWidth: 2, strokeLinejoin: "round" as const, fill: "none" };
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" style={style as never} accessibilityElementsHidden importantForAccessibility="no">
      {b ? (
        <>
          <Defs>
            <Mask id={`m${uid}`} maskUnits="userSpaceOnUse" x="0" y="0" width="24" height="24">
              <Rect width="24" height="24" fill="#fff" />
              {b.k ? <Path d={b.k} {...pen} stroke="#000" /> : null}
              {b.g ? <Path d={b.g} fill="#000" stroke="#000" strokeWidth={2.6} /> : null}
              {b.gs ? <Path d={b.gs} fill="none" stroke="#000" strokeWidth={twoTone ? 4.8 : 2} /> : null}
            </Mask>
          </Defs>
          <Path d={b.s} fill={main} fillRule={b.eo ? "evenodd" : "nonzero"} mask={`url(#m${uid})`} />
          {b.g ? <Path d={b.g} fill={green} /> : null}
          {b.gs && twoTone ? <Path d={b.gs} fill="none" stroke={green} strokeWidth={2.4} /> : null}
        </>
      ) : (
        <>
          {g.l ? <Path d={g.l} {...pen} stroke={main} /> : null}
          {g.f ? <Path d={g.f} fill={main} /> : null}
          {g.a ? <Path d={g.a} {...pen} stroke={green} /> : null}
          {g.af ? <Path d={g.af} fill={green} /> : null}
        </>
      )}
    </Svg>
  );
}
