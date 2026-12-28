import { type ReactNode } from "react";
import { G, Circle, Path, Rect } from "react-native-svg";

export const ART = {
  line: "#0B2947", main: "#F87121", deep: "#D9560C", sun: "#FCD34D", glow: "#FEF3C7", road: "#F87121", blue: "#1770B6", blueLight: "#2F8AD2",
  body: "#2F8AD2", bodyDeep: "#14568C", roof: "#A9D3F2",
  wall: "#F6F1E7", wallShade: "#E4DCCB", window: "#DCEBF7", tyre: "#1C2C3E", glow2: "#FFD58A",
  tree: "#4B9C86", hill: "#A3CDEC", hillFar: "#6BAADC", cream: "#FFFBEB", sand: "#FEF3C7", glass: "#E0F2FE", steel: "#CBD5E1", slate: "#475569", coral: "#F26D5B", skin: "#F7CFA9", hair: "#4B3B32", blush: "#FB928E",
} as const;
interface At { x: number; y: number; s?: number }
const at = ({ x, y, s = 1 }: At) => `translate(${x} ${y}) scale(${s})`;

export function House({ lit, ...p }: At & { lit?: boolean }) {
  const win = lit ? ART.glow2 : ART.window;
  return (
    <G transform={at(p)}><G transform="translate(-32 -57)">
      <Path d="M13 27H37V57H13Z" fill={ART.wall} />
      <Path d="M37 36H54V57H37Z" fill={ART.wallShade} />
      <Path d="M9 28L25 13L41 28Z" fill={ART.blue} /><Path d="M36 32H57V36.500H36Z" fill={ART.blue} />
      <Rect x={17} y={32} width={7} height={8} rx={0.8} fill={win} /><Rect x={27} y={32} width={7} height={8} rx={0.8} fill={win} />
      <Rect x={41} y={41} width={10} height={16} rx={0.8} fill={ART.bodyDeep} /><Path d="M41 45.500H51M41 50H51" stroke={ART.wallShade} strokeOpacity={0.35} strokeWidth={0.9} />
      <Rect x={17} y={45} width={7} height={12} rx={0.8} fill={ART.road} /><Rect x={27} y={45} width={7} height={7} rx={0.8} fill={win} />
    </G></G>
  );
}

export function Person(p: At) {
  return <G transform={at(p)}><Circle cy={-4.2} r={5} fill={ART.blue} /><Path d="M-9 9C-9 3.500 -5 2.300 0 2.300S9 3.500 9 9Z" fill={ART.blue} /></G>;
}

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
