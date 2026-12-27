/**
 * Hình vẽ lớn của GoAn: mảng màu phẳng, không viền đen, không mặt cười. Viền đậm và nét hoạt hình chỉ
 * hợp với biểu tượng nhỏ; phóng to thành cảnh thì trông như truyện tranh thiếu nhi, trong khi khách giao
 * cả chiếc xe cho mình. Các mảnh ở đây ghép thành cảnh trang chủ (`RoadScene`) và nền thẻ, banner (`Hills`).
 */
import { type ReactNode } from "react";
import Svg, { G, Circle, Path, Rect } from "react-native-svg";

export const ART = {
  line: "#111827", main: "#F59E0B", deep: "#D97706", sun: "#FCD34D", glow: "#FEF3C7", road: "#F97316", teal: "#0D4F4F", tealLight: "#2A8C88",
  /** Xe của khách: không dùng vàng cam, nhìn thành taxi. */ body: "#3FA7A0", bodyDeep: "#22706D", roof: "#A9DDD6",
  /** Tường, mái, kính của cảnh lớn. */ wall: "#F6F1E7", wallShade: "#E4DCCB", window: "#D5E8EA", tyre: "#20303A", glow2: "#FFD58A",
  tree: "#4FA08B", hill: "#9ACDB9", hillFar: "#6FB3A2", cream: "#FFFBEB", sand: "#FEF3C7", glass: "#E0F2FE", steel: "#CBD5E1", slate: "#475569", coral: "#F26D5B", skin: "#F7CFA9", hair: "#4B3B32", blush: "#FB928E",
} as const;
interface At { x: number; y: number; s?: number }
const at = ({ x, y, s = 1 }: At) => `translate(${x} ${y}) scale(${s})`;

/** Ngôi nhà một tầng lầu, mái dốc; đêm thì cửa sổ lên đèn. Gốc toạ độ ở giữa chân nhà. */
export function House({ lit, ...p }: At & { lit?: boolean }) {
  const win = lit ? ART.glow2 : ART.window;
  return (
    <G transform={at(p)}><G transform="translate(-32 -57)">
      <Path d="M13 27H37V57H13Z" fill={ART.wall} />
      <Path d="M37 36H54V57H37Z" fill={ART.wallShade} />
      <Path d="M9 28L25 13L41 28Z" fill={ART.teal} /><Path d="M36 32H57V36.500H36Z" fill={ART.teal} />
      <Rect x={17} y={32} width={7} height={8} rx={0.8} fill={win} /><Rect x={27} y={32} width={7} height={8} rx={0.8} fill={win} />
      <Rect x={41} y={41} width={10} height={16} rx={0.8} fill={ART.bodyDeep} /><Path d="M41 45.500H51M41 50H51" stroke={ART.wallShade} strokeOpacity={0.35} strokeWidth={0.9} />
      <Rect x={17} y={45} width={7} height={12} rx={0.8} fill={ART.road} /><Rect x={27} y={45} width={7} height={7} rx={0.8} fill={win} />
    </G></G>
  );
}

export function Tree({ fill = ART.tree, ...p }: At & { fill?: string }) {
  return (
    <G transform={at(p)}>
      <Path d="M0 0V-14" stroke="#5B4A40" strokeWidth={2.2} strokeLinecap="round" />
      <Path d="M0 -36C6 -36 10 -29 10 -21.500C10 -14 6 -8 0 -8S-10 -14 -10 -21.500C-10 -29 -6 -36 0 -36Z" fill={fill} />
      <Path d="M0 -36C6 -36 10 -29 10 -21.500C10 -14 6 -8 0 -8C4 -14 5 -26 0 -36Z" fill="#0D4F4F" opacity={0.16} />
    </G>
  );
}

/** Mặt trời: một đĩa sáng, tâm ở gốc, bán kính 16. Quầng nắng do cảnh vẽ thêm. */
export function SunDisc(p: At) {
  return <G transform={at(p)}><Circle r={16} fill="#FFC54D" /></G>;
}

export function MoonArt(p: At) {
  return (
    <G transform={at(p)}><G transform="translate(-32 -33)">
      <Path d="M38 11C24 10 12 21 12 35C12 48 23 56 36 55C45 54.3 51.5 49 54 42C45 45 35 40.5 32.5 31.5C30.2 23.2 33 15.5 38 11Z" fill="#FBE7B2" />
    </G></G>
  );
}

export function Star(p: At) {
  return <Circle transform={at(p)} r={2.6} fill="#FBE7B2" />;
}

export function Cloud({ fill, ...p }: At & { fill: string }) {
  return (
    <G transform={at(p)}>
      <Path d="M10 30a10 10 0 0 1 1-20A15 15 0 0 1 39 5a12.5 12.5 0 0 1 17 10 7.6 7.6 0 0 1 1 15z" fill={fill} opacity={0.94} />
    </G>
  );
}

/** Bóng người trong xe: chỉ đầu và vai, không vẽ mặt. */
function Rider({ x, shirt }: { x: number; shirt: string }) {
  return <G><Path d={`M${x - 6.500} 25.500C${x - 6.200} 21.500 ${x - 3.500} 20 ${x} 20S${x + 6.200} 21.500 ${x + 6.500} 25.500Z`} fill={shirt} /><Circle cx={x + 0.4} cy={16.3} r={3.5} fill={ART.tyre} /></G>;
}

/** Xe nhìn ngang, đầu quay phải: tài xế cầm lái, chủ xe ngồi sau. Gốc ở mặt đường, giữa xe. */
export function CarSide({ lights, ...p }: At & { lights?: boolean }) {
  return (
    <G transform={at(p)}><G transform="translate(-68 -52)">
      {lights ? <Path d="M128 34L188 22Q200 36 188 50H128Z" fill={ART.sun} opacity={0.3} /> : null}
      <Path d="M10 51.500H126" stroke="#000000" strokeOpacity={0.22} strokeWidth={4} strokeLinecap="round" />
      <Path d="M26 27L40 12C43.500 8.800 47 7.500 52 7.500H74C80 7.500 84.500 9 89 12.500L107 27Z" fill={ART.bodyDeep} />
      <Path d="M35 26L44.500 14.800C46.500 12.600 49 11.500 52.500 11.500H63V26ZM66.500 26V11.500H74C78.500 11.500 82 12.600 85.500 15.300L98.500 26Z" fill={ART.window} />
      <Rider x={51} shirt={ART.coral} /><Rider x={77} shirt={ART.teal} />
      <Path d="M6 40C5.500 32 8.500 28.500 18 27L30 25.500H98C116 27 127 29.500 130 34.500C131.800 37.500 131.500 41 130.500 44C130 45.500 128.500 46.500 126.500 46.500H11C7.500 46.500 6.200 44 6 40Z" fill={ART.body} />
      <Path d="M6 40.500H131.300C131.200 42 130.900 43 130.500 44C130 45.500 128.500 46.500 126.500 46.500H11C7.500 46.500 6.200 44 6 40.500Z" fill={ART.bodyDeep} />
      <Path d="M64.700 27V40.500M69 31.500H74.500M37 31.500H42.500" stroke={ART.bodyDeep} strokeWidth={1.3} strokeLinecap="round" />
      <Path d="M121 31.300C125.500 31.800 128.500 33 130 35.300L122.500 35.800C121 35.800 120 33.500 121 31.300Z" fill="#FFF3CF" /><Path d="M6.800 32.500H11.500C12.500 34 12.300 35.500 11.500 36.800H6.100C6 35 6.200 33.700 6.800 32.500Z" fill={ART.coral} />
      {[33, 105].map((x) => <G key={x}><Circle cx={x} cy={44} r={9.6} fill={ART.tyre} /><Circle cx={x} cy={44} r={5.4} fill={ART.steel} /><Circle cx={x} cy={44} r={1.8} fill={ART.tyre} /></G>)}
    </G></G>
  );
}

/** Xe nhìn từ phía sau trên đường về, gốc ở giữa bánh. */
export function CarFront(p: At) {
  return (
    <G transform={at(p)}><G transform="translate(-32 -54)">
      <Path d="M14 44H20.500V53H14ZM43.500 44H50V53H43.500Z" fill={ART.tyre} />
      <Path d="M14 31L19.500 17.500C20.500 15.200 22.500 14 25 14H39C41.500 14 43.500 15.200 44.500 17.500L50 31Z" fill={ART.bodyDeep} />
      <Path d="M19 30L23 19.500C23.600 18 24.500 17.500 26 17.500H38C39.500 17.500 40.400 18 41 19.500L45 30Z" fill={ART.window} />
      <Rect x={9} y={29} width={46} height={19} rx={6} fill={ART.body} />
      <Rect x={11.5} y={34} width={9} height={4.5} rx={1.6} fill={ART.coral} /><Rect x={43.5} y={34} width={9} height={4.5} rx={1.6} fill={ART.coral} />
      <Rect x={25.5} y={36} width={13} height={5} rx={1} fill="#FFFFFF" />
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
      <Path d="M34 142C54 98 88 74 122 74C146 75 162 82 182 92V146H34Z" fill={ART.hillFar} />
      <Tree x={92} y={84} s={0.62} fill={ART.hill} />
      <House x={132} y={80} s={0.68} lit />
      <Path d="M4 141C36 113 76 101 110 104C140 107 160 114 182 122V150H4Z" fill={ART.hill} />
      <Path d="M126 79C128 90 96 92 100 103C104 114 140 112 134 146H72C82 124 84 116 82 108C79 95 112 92 118 79Z" fill={ART.road} />
      <Path d="M121 84C120 92 92 95 92 105C93 116 112 116 104 144" fill="none" stroke="#FFFFFF" strokeWidth={2.4} strokeDasharray="6 6" strokeLinecap="round" />
      <CarFront x={104} y={134} s={0.56} />
      <Tree x={156} y={130} s={0.8} />
    </Svg>
  );
}

/** Bóng người (đầu và vai) trong ghim điểm đón, tâm ở gốc, bán kính chừng 10. */
export function Person(p: At) {
  return <G transform={at(p)}><Circle cy={-4.2} r={5} fill={ART.teal} /><Path d="M-9 9C-9 3.500 -5 2.300 0 2.300S9 3.500 9 9Z" fill={ART.teal} /></G>;
}

/** Ghim của biểu tượng `map-pin`, mũi ở gốc toạ độ; quầng trắng bên ngoài để nổi trên mọi nền bản đồ. */
export function PinBody({ fill, children, ...p }: At & { fill: string; children?: ReactNode }) {
  const d = "M32 7C19.8 7 10 16.8 10 28.5C10 42.5 27.5 55.5 30.8 57.8C31.5 58.3 32.5 58.3 33.2 57.8C36.5 55.5 54 42.5 54 28.5C54 16.8 44.2 7 32 7Z";
  return (
    <G transform={at(p)}><G transform="translate(-32 -58)">
      <Path d={d} fill="#FFFFFF" stroke="#FFFFFF" strokeWidth={7.5} strokeLinejoin="round" />
      <Path d={d} fill={fill} />
      <Circle cx={32} cy={28} r={15} fill="#FFFFFF" />
      {children}
    </G></G>
  );
}
