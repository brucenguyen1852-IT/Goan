/**
 * Hình vẽ lớn của GoAn, cùng tay với bộ biểu tượng: viền xanh đen bo tròn, màu phẳng, một vệt sáng.
 * Các mảnh ở đây ghép thành cảnh trang chủ (`RoadScene`), nền thẻ và banner (`Hills`).
 * Nét viền tính theo cỡ thật nên mảnh nào phóng to cũng không bị dày viền hơn mảnh khác.
 */
import { type ReactNode } from "react";
import Svg, { G, Circle, Ellipse, Path, Rect } from "react-native-svg";

export const ART = {
  line: "#111827", main: "#F59E0B", deep: "#D97706", sun: "#FCD34D", glow: "#FEF3C7", road: "#F97316", teal: "#0D4F4F", tealLight: "#2A8C88",
  tree: "#4FA08B", hill: "#9ACDB9", hillFar: "#6FB3A2", cream: "#FFFBEB", sand: "#FEF3C7", glass: "#E0F2FE", steel: "#CBD5E1", slate: "#475569", coral: "#F26D5B", skin: "#F7CFA9", hair: "#4B3B32", blush: "#FB928E",
} as const;
const LINE = 2.4;
interface At { x: number; y: number; s?: number }
const at = ({ x, y, s = 1 }: At) => `translate(${x} ${y}) scale(${s})`;
const pen = (s = 1, w = LINE) => ({ stroke: ART.line, strokeWidth: w / s, strokeLinecap: "round" as const, strokeLinejoin: "round" as const });

/** Ngôi nhà của biểu tượng `home`, gốc toạ độ ở giữa chân nhà. */
export function House({ lit, ...p }: At & { lit?: boolean }) {
  const o = pen(p.s);
  return (
    <G transform={at(p)}><G transform="translate(-32 -57)">
      <Rect x={42} y={12} width={7} height={14} rx={2} fill={ART.slate} {...o} />
      <Path d="M14 29H50V57H14Z" fill={ART.cream} {...o} />
      <Path d="M15.300 50H48.700V55.700H15.300Z" fill={ART.sand} />
      <Path d="M9 32C7.5 30.5 8 28 10 26.5L29.5 11C31 9.8 33 9.8 34.5 11L54 26.5C56 28 56.5 30.5 55 32C53.5 33.5 51.2 33.5 49.5 32L32 18L14.5 32C12.8 33.5 10.5 33.5 9 32Z" fill={ART.main} {...o} />
      <Path d="M19 57V42C19 38.5 21.8 36 25 36C28.2 36 31 38.5 31 42V57Z" fill={ART.slate} {...o} />
      <Circle cx={28} cy={47.5} r={1.4} fill={ART.sun} />
      <Rect x={36} y={37} width={9} height={9} rx={2} fill={lit ? ART.sun : ART.glass} {...o} />
      <Path d="M40.5 37V46M36 41.5H45" {...pen(p.s, 1.5)} />
    </G></G>
  );
}

export function Tree({ fill = ART.tree, ...p }: At & { fill?: string }) {
  const o = pen(p.s);
  return (
    <G transform={at(p)}>
      <Path d="M0 0V-12" {...pen(p.s, 5.5)} /><Path d="M0 -1V-12" stroke={ART.hair} strokeWidth={2.4 / (p.s ?? 1)} />
      <Path d="M0 -9C-9 -9 -12 -15 -9.500 -21C-9.500 -29 -4 -34 0 -34C4 -34 9.500 -29 9.500 -21C12 -15 9 -9 0 -9Z" fill={fill} {...o} />
      <Path d="M-5 -22C-4.500 -26 -3 -28.500 -1 -29.500" fill="none" stroke="#FFFFFF" strokeOpacity={0.45} strokeWidth={2.2} strokeLinecap="round" />
    </G>
  );
}

/** Mặt trời cười của biểu tượng `sun`, tâm ở gốc. */
export function SunFace(p: At) {
  const o = pen(p.s), thin = pen(p.s, 1.7);
  return (
    <G transform={at(p)}><G transform="translate(-32 -32)">
      <Path d="M32 6L36.5 13L44.5 10.5L45.5 18.5L53.5 19.5L51 27.5L58 32L51 36.5L53.5 44.5L45.5 45.5L44.5 53.5L36.5 51L32 58L27.5 51L19.5 53.5L18.5 45.5L10.5 44.5L13 36.5L6 32L13 27.5L10.5 19.5L18.5 18.5L19.5 10.5L27.5 13Z" fill={ART.main} {...o} />
      <Circle cx={32} cy={32} r={15.5} fill={ART.sun} {...pen(p.s, 2)} />
      <Path d="M24.6 31.6Q26.5 29 28.5 31.6M35.5 31.6Q37.5 29 39.4 31.6M29.8 34.3Q32 36.9 34.2 34.3" fill="none" {...thin} />
      <Ellipse cx={24.8} cy={34.8} rx={2.1} ry={1.2} fill={ART.blush} /><Ellipse cx={39.2} cy={34.8} rx={2.1} ry={1.2} fill={ART.blush} />
    </G></G>
  );
}

export function MoonArt(p: At) {
  return (
    <G transform={at(p)}><G transform="translate(-32 -33)">
      <Path d="M38 11C24 10 12 21 12 35C12 48 23 56 36 55C45 54.3 51.5 49 54 42C45 45 35 40.5 32.5 31.5C30.2 23.2 33 15.5 38 11Z" fill={ART.sun} {...pen(p.s)} />
      <Path d="M18 33C18.5 26 22 20 27 17" fill="none" stroke="#FFFFFF" strokeOpacity={0.65} strokeWidth={2.6} strokeLinecap="round" />
    </G></G>
  );
}

export function Star(p: At) {
  return <Path transform={at(p)} d="M0 -6L1.500 -1.500L6 0L1.500 1.500L0 6L-1.500 1.500L-6 0L-1.500 -1.500Z" fill={ART.sun} />;
}

export function Cloud({ fill, ...p }: At & { fill: string }) {
  return (
    <G transform={at(p)}>
      <Path d="M10 30a10 10 0 0 1 1-20A15 15 0 0 1 39 5a12.5 12.5 0 0 1 17 10 7.6 7.6 0 0 1 1 15z" fill={fill} {...pen(p.s)} />
      <Path d="M17 10C19 6 22 3.500 26 3" fill="none" stroke="#FFFFFF" strokeOpacity={0.6} strokeWidth={2.2} strokeLinecap="round" />
    </G>
  );
}

function Head({ x, y, cap }: { x: number; y: number; cap?: boolean }) {
  return (
    <G>
      <Circle cx={x} cy={y} r={5.4} fill={ART.skin} {...pen(1, 1.7)} />
      {cap
        ? <Path d={`M${x - 5.4} ${y - 1.200}a5.4 5.4 0 0 1 10.8 0h3.200`} fill={ART.teal} {...pen(1, 1.7)} />
        : <Path d={`M${x - 5.4} ${y - 0.500}c0.500-7 10-7.500 10.8-1.500c-4 0.500-7-0.500-8-2c-0.300 2-1.300 3-2.800 3.500z`} fill={ART.hair} {...pen(1, 1.7)} />}
      <Circle cx={x + 1} cy={y + 1} r={0.75} fill={ART.line} /><Circle cx={x + 3.6} cy={y + 1} r={0.75} fill={ART.line} />
    </G>
  );
}

/** Xe nhìn ngang, đầu quay phải: tài xế GoAn đội mũ cầm lái, chủ xe ngồi sau. Gốc ở mặt đường, giữa xe. */
export function CarSide({ lights, ...p }: At & { lights?: boolean }) {
  const o = pen(p.s);
  return (
    <G transform={at(p)}><G transform="translate(-68 -52)">
      {lights ? <Path d="M130 28L186 17Q200 33 188 49H130Z" fill={ART.sun} opacity={0.38} /> : null}
      <Path d="M26 26L38 8.500C40.500 5 43.500 3.500 48 3.500H78C82.500 3.500 86 5 89 8.500L104 26Z" fill={ART.sun} {...o} />
      <Path d="M34.500 25L43.500 12C45 10 46.500 9 49 9H61V25ZM67 25V9H77.500C80 9 82 10 84 12L95 25Z" fill={ART.glass} {...pen(p.s, 2)} />
      <Path d="M44.500 25C45 21 47 19.500 50.500 19.500S56 21 56.500 25Z" fill={ART.coral} {...pen(p.s, 1.7)} /><Head x={50.5} y={16} />
      <Path d="M72 25C72.500 21 74.500 19.500 78 19.500S83.500 21 84 25Z" fill={ART.teal} {...pen(p.s, 1.7)} /><Head x={78} y={16} cap />
      <Path d="M12 25H104C122 26 130 29.500 130 38V43C130 45 129 46 127 46H9C7 46 6 45 6 43V32C6 27.500 8 25 12 25Z" fill={ART.main} {...o} />
      <Path d="M7.300 39H128.700V43C128.700 44.200 128 44.700 127 44.700H9C8 44.700 7.300 44.200 7.300 43Z" fill={ART.deep} />
      <Path d="M64 26V44.500M70 32H76" fill="none" {...pen(p.s, 2)} />
      <Path d="M14 29.500H38" stroke="#FFFFFF" strokeOpacity={0.5} strokeWidth={2.2} strokeLinecap="round" />
      <Rect x={121} y={30} width={9} height={7} rx={3} fill={ART.cream} {...pen(p.s, 2)} /><Rect x={6} y={30} width={6} height={7} rx={2.5} fill={ART.coral} {...pen(p.s, 2)} />
      {[34, 104].map((x) => <G key={x}><Circle cx={x} cy={45} r={10.5} fill={ART.slate} {...o} /><Circle cx={x} cy={45} r={4.6} fill={ART.cream} {...pen(p.s, 2)} /></G>)}
    </G></G>
  );
}

/** Xe nhìn thẳng của biểu tượng `car`, gốc ở giữa bánh. */
export function CarFront(p: At) {
  const o = pen(p.s), t = pen(p.s, 1.9);
  return (
    <G transform={at(p)}><G transform="translate(-32 -54)">
      <Path d="M14 45H20V52H14ZM44 45H50V52H44Z" fill={ART.line} {...o} />
      <Path d="M15 31L19 18C20 15.5 22.5 14 25.2 14H38.8C41.5 14 44 15.5 45 18L49 31Z" fill={ART.sun} {...o} />
      <Path d="M19.5 29L22.2 20C22.8 18.5 24 18 25.5 18H38.5C40 18 41.2 18.5 41.8 20L44.5 29Z" fill={ART.glass} {...t} />
      <Rect x={9} y={29} width={46} height={19} rx={7} fill={ART.main} {...o} />
      <Circle cx={17.5} cy={38} r={3.6} fill={ART.cream} {...t} /><Circle cx={46.5} cy={38} r={3.6} fill={ART.cream} {...t} />
      <Rect x={25} y={38.5} width={14} height={4.5} rx={2.2} fill={ART.slate} {...pen(p.s, 1.5)} />
    </G></G>
  );
}

/**
 * Góc phải của thẻ thương hiệu: con đường uốn qua đồi về tới nhà, xe đang trên đường. Khung 170x140,
 * bám mép phải dưới của thẻ, luôn hiện trọn chân đồi nên không có mép bị cắt đứng.
 */
export function Hills({ width, height }: { width: number; height: number | "100%" }) {
  return (
    <Svg width={width} height={height} viewBox="0 0 170 140" preserveAspectRatio="xMaxYMax meet">
      <MoonArt x={140} y={22} s={0.62} /><Star x={112} y={18} s={0.7} /><Star x={98} y={40} s={0.5} />
      <Path d="M34 142C54 98 88 74 122 74C146 75 162 82 182 92V146H34Z" fill={ART.hillFar} {...pen()} />
      <Tree x={92} y={84} s={0.62} fill={ART.hill} />
      <House x={132} y={80} s={0.68} lit />
      <Path d="M4 141C36 113 76 101 110 104C140 107 160 114 182 122V150H4Z" fill={ART.hill} {...pen()} />
      <Path d="M126 79C128 90 96 92 100 103C104 114 140 112 134 146H72C82 124 84 116 82 108C79 95 112 92 118 79Z" fill={ART.road} {...pen()} />
      <Path d="M121 84C120 92 92 95 92 105C93 116 112 116 104 144" fill="none" stroke="#FFFFFF" strokeWidth={2.4} strokeDasharray="6 6" strokeLinecap="round" />
      <CarFront x={104} y={134} s={0.56} />
      <Tree x={156} y={130} s={0.8} />
    </Svg>
  );
}

/** Mặt người của biểu tượng `user`, tâm ở gốc, bán kính chừng 12. */
export function Face(p: At) {
  const o = pen(p.s, 2), t = pen(p.s, 1.3);
  return (
    <G transform={at(p)}><G transform="translate(-32 -23)">
      <Path d="M18 24C17 13 24 8 32 8C40 8 47 13 46 24C46 28 44 30 42 30H22C20 30 18 28 18 24Z" fill={ART.hair} {...o} />
      <Ellipse cx={32} cy={25.5} rx={12} ry={11.5} fill={ART.skin} {...o} />
      <Path d="M20 22C22 14 28 12 34 12C40 12 44 16 44.5 22C41 18 36 17 31 18.5C26 20 22.5 20.5 20 22Z" fill={ART.hair} {...o} />
      <Circle cx={27.7} cy={26.5} r={1.5} fill={ART.line} /><Circle cx={36.3} cy={26.5} r={1.5} fill={ART.line} />
      <Path d="M29.5 30Q32 32.800 34.5 30" fill="none" {...t} />
    </G></G>
  );
}

/** Ghim của biểu tượng `map-pin`, mũi ở gốc toạ độ; quầng trắng bên ngoài để nổi trên mọi nền bản đồ. */
export function PinBody({ fill, children, ...p }: At & { fill: string; children?: ReactNode }) {
  const d = "M32 7C19.8 7 10 16.8 10 28.5C10 42.5 27.5 55.5 30.8 57.8C31.5 58.3 32.5 58.3 33.2 57.8C36.5 55.5 54 42.5 54 28.5C54 16.8 44.2 7 32 7Z";
  return (
    <G transform={at(p)}><G transform="translate(-32 -58)">
      <Path d={d} fill="#FFFFFF" stroke="#FFFFFF" strokeWidth={7.5} strokeLinejoin="round" />
      <Path d={d} fill={fill} {...pen(p.s)} />
      <Circle cx={32} cy={28} r={15} fill={ART.cream} {...pen(p.s, 1.8)} />
      {children}
    </G></G>
  );
}
