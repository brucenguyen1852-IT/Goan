/**
 * Minh hoạ có khối (kiểu "đất nặn") cho thẻ lối tắt và màn Tài khoản.
 *
 * Chỉ dùng hai màu của logo GoAn — xanh lá con đường và navy chữ G — đổ chuyển sáng ở góc trên
 * trái, tối dần xuống dưới phải, thêm một vệt sáng và bóng đổ mềm dưới chân để có khối. Không
 * dùng màu chói, không viền đen. Khung vẽ 64×64, phóng to/thu nhỏ theo `size`.
 */
import { useId } from "react";
import Svg, { Circle, Defs, Ellipse, G, LinearGradient, Path, Rect, Stop } from "react-native-svg";

export type IlloName =
  | "steering" | "car" | "calendar" | "people" | "ticket" | "wallet" | "headset" | "home" | "briefcase"
  | "shield" | "gift" | "medal" | "pin" | "chat" | "card" | "clock" | "doc" | "coins" | "gear" | "moon";

type P = { g: string; gl: string; n: string; w: string; hi: string };

const SHADOW = <Ellipse cx={32} cy={58.5} rx={19} ry={3.2} fill="#0F2A1E" opacity={0.13} />;

/** Mỗi hình nhận bộ fill đã đặt id riêng (nhiều hình trên cùng màn không đè gradient của nhau). */
const ART: Record<IlloName, (p: P) => JSX.Element> = {
  steering: (p) => (
    <G>
      {SHADOW}
      <Circle cx={32} cy={31} r={23} fill={p.n} />
      <Circle cx={32} cy={31} r={15.5} fill={p.w} />
      <Path d="M16.6 30.2c5-3.4 10-4.8 15.4-4.8s10.4 1.4 15.4 4.8v3.6c-3.8-1.2-7.2-1.4-9.4 0-2.4 1.6-3.6 5.4-3.8 11.6h-4.4c-.2-6.2-1.4-10-3.8-11.6-2.2-1.4-5.6-1.2-9.4 0z" fill={p.n} />
      <Circle cx={32} cy={33.6} r={4.2} fill={p.g} />
      <Path d="M18 18.5c3.6-4 8.4-6.2 13.8-6.6" stroke="#FFFFFF" strokeOpacity={0.45} strokeWidth={3} strokeLinecap="round" fill="none" />
    </G>
  ),
  car: (p) => (
    <G>
      {SHADOW}
      <Path d="M10 40.5c0-4.2 2-7 5.6-8.2l4-9.6c1-2.4 3.2-3.9 5.8-3.9h13.2c2.6 0 4.8 1.5 5.8 3.9l4 9.6c3.6 1.2 5.6 4 5.6 8.2v5.5c0 1.7-1.3 3-3 3H13c-1.7 0-3-1.3-3-3z" fill={p.g} />
      <Path d="M21.4 31.6l3.2-7.4c.5-1.1 1.6-1.8 2.8-1.8h9.2c1.2 0 2.3.7 2.8 1.8l3.2 7.4z" fill={p.w} />
      <Rect x={14} y={36.5} width={7} height={4} rx={2} fill="#FFFFFF" opacity={0.9} />
      <Rect x={43} y={36.5} width={7} height={4} rx={2} fill="#FFFFFF" opacity={0.9} />
      <Rect x={26} y={41} width={12} height={3} rx={1.5} fill={p.n} opacity={0.55} />
      <Rect x={13} y={46} width={9} height={8} rx={3} fill={p.n} />
      <Rect x={42} y={46} width={9} height={8} rx={3} fill={p.n} />
      <Path d="M16 33.5c2-1.4 4.4-2 6.6-2" stroke="#FFFFFF" strokeOpacity={0.5} strokeWidth={2.4} strokeLinecap="round" />
    </G>
  ),
  calendar: (p) => (
    <G>
      {SHADOW}
      <Rect x={11} y={14} width={42} height={40} rx={9} fill={p.w} />
      <Path d="M11 23c0-5 4-9 9-9h24c5 0 9 4 9 9v4H11z" fill={p.g} />
      <Rect x={20} y={9} width={5} height={11} rx={2.5} fill={p.n} />
      <Rect x={39} y={9} width={5} height={11} rx={2.5} fill={p.n} />
      {[0, 1, 2].map((r) => [0, 1, 2, 3].map((c) => <Rect key={`${r}${c}`} x={17 + c * 8} y={32 + r * 6.5} width={5} height={4} rx={1.4} fill={p.n} opacity={r === 1 && c === 2 ? 0 : 0.22} />))}
      <Circle cx={46} cy={46} r={9} fill={p.n} />
      <Path d="M42.2 46.2l2.6 2.6 5-5.2" stroke="#FFFFFF" strokeWidth={2.6} strokeLinecap="round" strokeLinejoin="round" fill="none" />
      <Path d="M15 19.5c1.4-1.6 3.2-2.4 5-2.4" stroke="#FFFFFF" strokeOpacity={0.55} strokeWidth={2.2} strokeLinecap="round" />
    </G>
  ),
  people: (p) => (
    <G>
      {SHADOW}
      <Circle cx={41} cy={20} r={7.5} fill={p.g} />
      <Path d="M28 50c0-9 5.8-15 13-15s13 6 13 15c0 2-1.4 3-3.2 3H31.2C29.4 53 28 52 28 50z" fill={p.g} />
      <Circle cx={25} cy={22} r={8.5} fill={p.n} />
      <Path d="M10 52c0-10 6.6-16.5 15-16.5S40 42 40 52c0 2.2-1.6 3.4-3.6 3.4H13.6C11.6 55.4 10 54.2 10 52z" fill={p.n} />
      <Circle cx={22.4} cy={19} r={2.4} fill="#FFFFFF" opacity={0.4} />
      <Circle cx={47} cy={44} r={8} fill={p.w} />
      <Path d="M47 40.2v7.6M43.2 44h7.6" stroke={p.n} strokeWidth={2.6} strokeLinecap="round" />
    </G>
  ),
  ticket: (p) => (
    <G>
      {SHADOW}
      <G transform="rotate(-10 32 32)">
        <Path d="M10 20c0-2.2 1.8-4 4-4h36c2.2 0 4 1.8 4 4v6.4a5.6 5.6 0 0 0 0 11.2V44c0 2.2-1.8 4-4 4H14c-2.2 0-4-1.8-4-4v-6.4a5.6 5.6 0 0 0 0-11.2z" fill={p.g} />
        <Path d="M38 19v26" stroke="#FFFFFF" strokeOpacity={0.75} strokeWidth={2} strokeDasharray="3 3" />
        <Path d="M23.5 25.5l2 4.1 4.5.7-3.3 3.2.8 4.5-4-2.1-4 2.1.8-4.5-3.3-3.2 4.5-.7z" fill="#FFFFFF" />
        <Rect x={42} y={25} width={6} height={3} rx={1.5} fill={p.n} opacity={0.5} />
        <Rect x={42} y={31} width={6} height={3} rx={1.5} fill={p.n} opacity={0.5} />
        <Rect x={42} y={37} width={6} height={3} rx={1.5} fill={p.n} opacity={0.5} />
      </G>
    </G>
  ),
  wallet: (p) => (
    <G>
      {SHADOW}
      <Rect x={16} y={12} width={30} height={20} rx={4} fill={p.g} transform="rotate(-12 31 22)" />
      <Rect x={9} y={20} width={46} height={34} rx={9} fill={p.n} />
      <Path d="M40 31h15v14H40a7 7 0 0 1 0-14z" fill={p.w} />
      <Circle cx={41.5} cy={38} r={2.8} fill={p.g} />
      <Path d="M14 26c2-1.6 4.6-2.4 7.4-2.4" stroke="#FFFFFF" strokeOpacity={0.4} strokeWidth={2.4} strokeLinecap="round" />
    </G>
  ),
  headset: (p) => (
    <G>
      {SHADOW}
      <Path d="M13 36v-5c0-10.5 8.5-19 19-19s19 8.5 19 19v5" stroke={p.n} strokeWidth={5} strokeLinecap="round" fill="none" />
      <Rect x={8} y={31} width={12} height={19} rx={6} fill={p.g} />
      <Rect x={44} y={31} width={12} height={19} rx={6} fill={p.g} />
      <Path d="M50 49c0 4-3.4 6-8 6h-4" stroke={p.n} strokeWidth={3} strokeLinecap="round" fill="none" />
      <Rect x={30} y={51.5} width={10} height={6} rx={3} fill={p.n} />
      <Path d="M11 35v6" stroke="#FFFFFF" strokeOpacity={0.5} strokeWidth={2.4} strokeLinecap="round" />
      <Path d="M23 30l4 4 4-4 4 4 4-4 4 4" stroke={p.g} strokeOpacity={0.5} strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" fill="none" />
    </G>
  ),
  home: (p) => (
    <G>
      {SHADOW}
      <Path d="M14 30.5L32 15l18 15.5V51c0 2.2-1.8 4-4 4H18c-2.2 0-4-1.8-4-4z" fill={p.w} />
      <Path d="M9.5 31.2L29.4 13.6a4 4 0 0 1 5.2 0l19.9 17.6c1.2 1 .4 3-1.2 3h-2.4L32 18.2 13.1 34.2h-2.4c-1.6 0-2.4-2-1.2-3z" fill={p.g} />
      <Rect x={27} y={38} width={10} height={17} rx={3} fill={p.n} />
      <Circle cx={34.4} cy={47} r={1.2} fill="#FFFFFF" />
      <Rect x={41} y={22} width={5} height={8} rx={1.5} fill={p.n} />
      <Path d="M18 36.5v8" stroke={p.n} strokeOpacity={0.15} strokeWidth={6} strokeLinecap="round" />
    </G>
  ),
  briefcase: (p) => (
    <G>
      {SHADOW}
      <Path d="M24 19v-3c0-2.2 1.8-4 4-4h8c2.2 0 4 1.8 4 4v3" stroke={p.n} strokeWidth={4} fill="none" />
      <Rect x={8} y={19} width={48} height={35} rx={9} fill={p.n} />
      <Path d="M8 30h48v4c0 2-1.6 3.6-3.6 3.6H11.6C9.6 37.6 8 36 8 34z" fill="#000000" opacity={0.12} />
      <Rect x={27} y={30} width={10} height={9} rx={3} fill={p.g} />
      <Path d="M13 24.5c2-1.4 4.4-2 7-2" stroke="#FFFFFF" strokeOpacity={0.4} strokeWidth={2.4} strokeLinecap="round" />
    </G>
  ),
  shield: (p) => (
    <G>
      {SHADOW}
      <Path d="M32 8l19 7v13c0 13-8.2 22.6-19 27-10.8-4.4-19-14-19-27V15z" fill={p.g} />
      <Path d="M32 8l19 7v13c0 13-8.2 22.6-19 27z" fill="#000000" opacity={0.1} />
      <Path d="M23.5 31.5l6 6 11-12" stroke="#FFFFFF" strokeWidth={4.4} strokeLinecap="round" strokeLinejoin="round" fill="none" />
      <Path d="M18 18.5l8-3" stroke="#FFFFFF" strokeOpacity={0.45} strokeWidth={2.4} strokeLinecap="round" />
    </G>
  ),
  gift: (p) => (
    <G>
      {SHADOW}
      <Rect x={13} y={30} width={38} height={25} rx={6} fill={p.g} />
      <Rect x={10} y={22} width={44} height={11} rx={5} fill={p.g} />
      <Rect x={10} y={22} width={44} height={11} rx={5} fill="#FFFFFF" opacity={0.18} />
      <Rect x={28} y={22} width={8} height={33} fill={p.n} />
      <Path d="M32 22c-3-7-12-9-12-3 0 3 4 3.6 12 3zM32 22c3-7 12-9 12-3 0 3-4 3.6-12 3z" fill={p.n} />
      <Path d="M16 37v8" stroke="#FFFFFF" strokeOpacity={0.45} strokeWidth={2.4} strokeLinecap="round" />
    </G>
  ),
  medal: (p) => (
    <G>
      {SHADOW}
      <Path d="M22 8h8l4 14h-8zM42 8h-8l-4 14h8z" fill={p.n} />
      <Circle cx={32} cy={37} r={17} fill={p.g} />
      <Circle cx={32} cy={37} r={12} fill="#FFFFFF" opacity={0.2} />
      <Path d="M32 28.5l2.6 5.4 5.9.9-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9-4.3-4.1 5.9-.9z" fill="#FFFFFF" />
    </G>
  ),
  pin: (p) => (
    <G>
      {SHADOW}
      <Path d="M32 56s-17-14.4-17-29a17 17 0 0 1 34 0c0 14.6-17 29-17 29z" fill={p.g} />
      <Circle cx={32} cy={27} r={7} fill="#FFFFFF" />
      <Path d="M21 20c1.4-3 4-5.4 7-6.4" stroke="#FFFFFF" strokeOpacity={0.45} strokeWidth={2.6} strokeLinecap="round" />
    </G>
  ),
  chat: (p) => (
    <G>
      {SHADOW}
      <Path d="M24 14h22c5 0 9 4 9 9v9c0 5-4 9-9 9h-2l-6 6v-6H24c-5 0-9-4-9-9v-9c0-5 4-9 9-9z" fill={p.g} />
      <Path d="M9 30c0-4 3.2-7 7-7h14c4 0 7 3 7 7v8c0 4-3 7-7 7H19l-6 5v-5.4C10.6 43.6 9 41 9 38z" fill={p.w} />
      <Circle cx={17} cy={34} r={2} fill={p.n} />
      <Circle cx={23} cy={34} r={2} fill={p.n} />
      <Circle cx={29} cy={34} r={2} fill={p.n} />
    </G>
  ),
  card: (p) => (
    <G>
      {SHADOW}
      <Rect x={8} y={16} width={48} height={33} rx={7} fill={p.n} />
      <Rect x={8} y={23} width={48} height={6} fill="#000000" opacity={0.22} />
      <Rect x={14} y={36} width={14} height={4} rx={2} fill="#FFFFFF" opacity={0.6} />
      <Circle cx={44} cy={46} r={9} fill={p.g} />
      <Path d="M40 46.2l2.8 2.8 5.2-5.4" stroke="#FFFFFF" strokeWidth={2.6} strokeLinecap="round" strokeLinejoin="round" fill="none" />
    </G>
  ),
  clock: (p) => (
    <G>
      {SHADOW}
      <Circle cx={32} cy={32} r={22} fill={p.g} />
      <Circle cx={32} cy={32} r={16} fill={p.w} />
      <Path d="M32 22v10l7 4" stroke={p.n} strokeWidth={3.4} strokeLinecap="round" strokeLinejoin="round" fill="none" />
      <Path d="M16 22c2-3.6 5.4-6.2 9.4-7.2" stroke="#FFFFFF" strokeOpacity={0.45} strokeWidth={2.6} strokeLinecap="round" />
    </G>
  ),
  doc: (p) => (
    <G>
      {SHADOW}
      <Path d="M15 13c0-2.2 1.8-4 4-4h18l12 12v31c0 2.2-1.8 4-4 4H19c-2.2 0-4-1.8-4-4z" fill={p.w} />
      <Path d="M37 9l12 12h-8c-2.2 0-4-1.8-4-4z" fill={p.g} />
      <Rect x={21} y={27} width={20} height={3} rx={1.5} fill={p.n} opacity={0.3} />
      <Rect x={21} y={34} width={16} height={3} rx={1.5} fill={p.n} opacity={0.3} />
      <Path d="M21 46c3-3 5-3 6 0s3 3 6-1" stroke={p.n} strokeWidth={2.4} strokeLinecap="round" fill="none" />
    </G>
  ),
  coins: (p) => (
    <G>
      {SHADOW}
      <Ellipse cx={26} cy={46} rx={15} ry={6} fill={p.n} />
      <Rect x={11} y={38} width={30} height={8} fill={p.n} />
      <Ellipse cx={26} cy={38} rx={15} ry={6} fill={p.w} />
      <Circle cx={42} cy={28} r={14} fill={p.g} />
      <Circle cx={42} cy={28} r={9.5} fill="#FFFFFF" opacity={0.2} />
      <Path d="M42 21.5v13M38.6 24.6c0-1.6 1.4-2.6 3.4-2.6s3.4 1 3.4 2.4c0 3.4-6.8 2-6.8 5.4 0 1.4 1.4 2.6 3.4 2.6s3.4-1 3.4-2.6" stroke="#FFFFFF" strokeWidth={2} strokeLinecap="round" fill="none" />
    </G>
  ),
  gear: (p) => (
    <G>
      {SHADOW}
      <Path d="M28.6 8h6.8l1.2 6a18 18 0 0 1 4.6 2.6l5.8-2 3.4 5.9-4.6 4a18 18 0 0 1 0 5.2l4.6 4-3.4 5.9-5.8-2a18 18 0 0 1-4.6 2.6l-1.2 6h-6.8l-1.2-6a18 18 0 0 1-4.6-2.6l-5.8 2-3.4-5.9 4.6-4a18 18 0 0 1 0-5.2l-4.6-4 3.4-5.9 5.8 2a18 18 0 0 1 4.6-2.6z" fill={p.n} transform="translate(0 6)" />
      <Circle cx={32} cy={33} r={7} fill={p.g} />
    </G>
  ),
  moon: (p) => (
    <G>
      {SHADOW}
      <Path d="M40 10a22 22 0 1 0 14 34A20 20 0 0 1 40 10z" fill={p.n} />
      <Circle cx={45} cy={17} r={2.4} fill={p.g} />
      <Circle cx={51} cy={26} r={1.6} fill={p.g} />
    </G>
  ),
};

export function Illo({ name, size = 48 }: { name: IlloName; size?: number }) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, "");
  const f = (k: string) => `url(#${id}${k})`;
  return (
    <Svg width={size} height={size} viewBox="0 0 64 64" accessible={false}>
      <Defs>
        <LinearGradient id={`${id}g`} x1="0.15" y1="0" x2="0.85" y2="1">
          <Stop offset="0" stopColor="#52AE72" />
          <Stop offset="1" stopColor="#187A3B" />
        </LinearGradient>
        <LinearGradient id={`${id}gl`} x1="0" y1="0" x2="1" y2="1">
          <Stop offset="0" stopColor="#8CCBA2" />
          <Stop offset="1" stopColor="#3F9C60" />
        </LinearGradient>
        <LinearGradient id={`${id}n`} x1="0.15" y1="0" x2="0.85" y2="1">
          <Stop offset="0" stopColor="#3E679E" />
          <Stop offset="1" stopColor="#112F5A" />
        </LinearGradient>
        <LinearGradient id={`${id}w`} x1="0.2" y1="0" x2="0.8" y2="1">
          <Stop offset="0" stopColor="#FFFFFF" />
          <Stop offset="1" stopColor="#D9E4DE" />
        </LinearGradient>
      </Defs>
      {ART[name]({ g: f("g"), gl: f("gl"), n: f("n"), w: f("w"), hi: "#FFFFFF" })}
    </Svg>
  );
}
