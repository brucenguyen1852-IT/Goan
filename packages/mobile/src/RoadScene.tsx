/**
 * Cảnh đầu trang chủ app khách và màn hình gọi: cả dịch vụ trong một hình. Phố bên trái, tài xế GoAn
 * cầm lái, chủ xe ngồi sau, bên phải là nhà. Trời là trời thật ở khu vực của người dùng (sky.ts):
 * buổi, nắng, mây, mưa, dông, sương mù. Các mảnh vẽ ở `Scenery.tsx`.
 *
 * Khung vẽ cao hơn phần đường và nhà (`SKY` đơn vị phía trên) để mặt trời, mây, mưa phủ lên cả vùng
 * chữ chào. Đặt trong khối cùng màu `sky.bg` nên không thấy mép.
 */
import { type ReactNode, useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Easing, Platform, View } from "react-native";
import Svg, { Circle, Path, Rect } from "react-native-svg";
import { ART, CarSide, Cloud, House, MoonArt, Star, SunFace, Tree } from "./Scenery";
import { type Sky, useSky } from "./sky";
import { color } from "./theme";

const LAMP = ART.sun;
const GROUND = 132, SKY = 160;

/** Chỗ mặt trời theo buổi: mọc sau phố, trưa lên cao, chiều ngả về phía nhà. */
const SUN: Partial<Record<Sky["part"], [x: number, y: number, r: number]>> = {
  dawn: [196, 40, 22],
  morning: [246, 30, 17],
  noon: [262, 27, 18],
  afternoon: [286, 29, 18],
  dusk: [288, 44, 25],
};
const STARS = [[178, -84], [232, -60], [262, -96], [150, 4], [246, 12], [372, -20], [206, -22], [338, -34]] as const;

export function RoadScene({ width, sky: given }: { width: number; sky?: Sky }) {
  const own = useSky();
  const sky = given ?? own;
  const { part, condition: c, lights, deep } = sky;
  const k = width / 390;
  const night = part === "night";
  const covered = c !== "clear" && c !== "partly";
  const wet = c === "rain" || c === "drizzle" || c === "storm";
  const sun = covered ? undefined : SUN[part];
  const cloud = night ? (c === "storm" ? "#3A5460" : "#6E8E9C") : c === "storm" ? "#7F96A0" : covered ? "#EDF1F4" : "#FFFFFF";
  // [x, y, cỡ]. Mây nằm dưới lời nhắc ở đầu trang chủ để không chen vào chữ.
  const clouds: [number, number, number][] = c === "partly" ? [[sun ? sun[0] - 40 : 250, 30, 0.68], [138, 8, 0.62]]
    : covered && c !== "fog" ? [[232, 6, 0.95], [312, 14, 0.8], [140, 8, 0.68]] : [];
  return (
    <View style={{ width, height: GROUND * k }} pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <View style={{ position: "absolute", left: 0, bottom: 0 }}>
        {night && !covered ? (
          <>
            <Piece k={k} x={290} y={27} r={26}><MoonArt x={0} y={0} s={0.72} /></Piece>
            <Stars k={k} odd /><Stars k={k} />
          </>
        ) : null}
        {sun ? <Sun k={k} at={sun} /> : null}
        {clouds.map(([x, y, s], i) => <Drift key={`${c}${i}`} k={k} x={x} y={y} s={s} fill={cloud} fast={sky.windy || c === "storm"} back={i % 2 === 1} />)}
        {c === "storm" ? <Bolt k={k} /> : null}
        <Svg width={width} height={(GROUND + SKY) * k} viewBox={`0 ${-SKY} 390 ${GROUND + SKY}`}>
          <Path d="M-4 100V54H26V36H60V62H80V46H110V100ZM226 100V68H248V52H276V100Z" fill={sky.far} stroke={ART.line} strokeWidth={2.4} strokeLinejoin="round" />
          <Path d="M8 64h7v7H8zM36 46h7v7h-7zM36 60h7v7h-7zM47 60h7v7h-7zM88 56h6v7h-6zM98 70h6v7h-6zM256 62h6v7h-6z" fill={lights ? LAMP : "#FFFFFF"} opacity={lights ? 1 : 0.7} />
          <Path d="M-6 140V94C40 82 90 92 140 90S250 82 300 88S370 86 398 90V140Z" fill={ART.hill} stroke={ART.line} strokeWidth={2.4} />
          <Tree x={284} y={97} s={0.95} /><Tree x={16} y={97} s={0.8} />
          <House x={332} y={98} s={1.25} lit={lights} />
          <Tree x={378} y={99} s={0.85} />
          <Rect x={-4} y={99} width={398} height={40} fill={deep ? "#4B6068" : ART.slate} stroke={ART.line} strokeWidth={2.4} />
          <Path d="M-6 112H396" stroke={ART.cream} strokeWidth={3} strokeDasharray="18 14" strokeLinecap="round" />
          {wet ? <Path d="M20 107h46M300 106h40M96 109h22" stroke="#FFFFFF" strokeWidth={2.5} strokeLinecap="round" opacity={0.35} /> : null}
          <CarSide x={176} y={107} lights={lights} />
        </Svg>
        {c === "fog" ? <Fog k={k} width={width} night={night} /> : null}
        {sky.windy && c !== "fog" ? <Wind k={k} width={width} color={deep ? "#BFD8DC" : c === "clear" || c === "partly" ? sky.far : "#FFFFFF"} /> : null}
        {wet ? <Rain width={width} height={(97 + SKY) * k} heavy={c !== "drizzle"} color={deep ? "#A9C3E2" : "#FFFFFF"} /> : null}
      </View>
    </View>
  );
}

/**
 * Animated.loop bọc một timing đơn thì trên web chỉ chạy đúng một vòng rồi đứng (web không có native
 * driver); bọc qua sequence là lặp thật. Máy thật giữ timing đơn để vòng lặp chạy hẳn trên luồng native.
 */
export const spin = (a: Animated.CompositeAnimation) => (Platform.OS === "web" ? Animated.sequence([a]) : a);

/** Nhịp lặp 0 → 1 (hoặc đi rồi về). Bật Giảm chuyển động thì đứng yên ở `rest`. */
function useLoop(duration: number, { swing, rest = 0 }: { swing?: boolean; rest?: number } = {}) {
  // Tạo ở 0: Animated.loop quay về giá trị lúc tạo sau mỗi vòng, tạo ở `rest` là vòng sau bị cụt.
  const v = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    let loop: Animated.CompositeAnimation | null = null;
    let gone = false;
    AccessibilityInfo.isReduceMotionEnabled().then((still) => {
      if (gone) return;
      if (still) return v.setValue(rest);
      const to = (toValue: number, easing: (n: number) => number) => Animated.timing(v, { toValue, duration, easing, useNativeDriver: true });
      loop = Animated.loop(swing ? Animated.sequence([to(1, Easing.inOut(Easing.sin)), to(0, Easing.inOut(Easing.sin))]) : spin(to(1, Easing.linear)));
      loop.start();
    }).catch(() => undefined);
    return () => { gone = true; loop?.stop(); };
  }, [v, duration, swing, rest]);
  return v;
}

/** Một mảnh trời đứng riêng để tự chuyển động, tâm ở (x, y) theo toạ độ của cảnh, nửa cạnh `r`. */
function Piece({ k, x, y, r, style, children }: { k: number; x: number; y: number; r: number; style?: object; children: ReactNode }) {
  return (
    <Animated.View style={[{ position: "absolute", left: (x - r) * k, top: (y - r + SKY) * k, width: 2 * r * k, height: 2 * r * k }, style]}>
      <Svg width={2 * r * k} height={2 * r * k} viewBox={`${-r} ${-r} ${2 * r} ${2 * r}`}>{children}</Svg>
    </Animated.View>
  );
}

/** Mặt trời lắc lư và phồng nhẹ như đang thở, quầng nắng loang ra. */
function Sun({ k, at: [x, y, r] }: { k: number; at: [number, number, number] }) {
  const v = useLoop(3200, { swing: true, rest: 0.5 });
  const box = r * 2;
  return (
    <>
      <Piece k={k} x={x} y={y} r={box} style={{ opacity: v.interpolate({ inputRange: [0, 1], outputRange: [0.25, 0.6] }), transform: [{ scale: v.interpolate({ inputRange: [0, 1], outputRange: [0.85, 1.08] }) }] }}>
        <Circle r={r * 1.75} fill={ART.glow} opacity={0.5} /><Circle r={r * 1.4} fill={ART.glow} opacity={0.7} />
      </Piece>
      <Piece k={k} x={x} y={y} r={box} style={{ transform: [{ rotate: v.interpolate({ inputRange: [0, 1], outputRange: ["-9deg", "9deg"] }) }, { scale: v.interpolate({ inputRange: [0, 1], outputRange: [0.97, 1.04] }) }] }}>
        <SunFace x={0} y={0} s={r / 24} />
      </Piece>
    </>
  );
}

/** Sao nhấp nháy, hai nhóm lệch nhịp. */
function Stars({ k, odd }: { k: number; odd?: boolean }) {
  const v = useLoop(odd ? 1700 : 2300, { swing: true, rest: 1 });
  return (
    <Animated.View style={{ position: "absolute", left: 0, top: 0, opacity: v.interpolate({ inputRange: [0, 1], outputRange: [0.3, 1] }) }}>
      <Svg width={390 * k} height={(SKY + 40) * k} viewBox={`0 ${-SKY} 390 ${SKY + 40}`}>
        {STARS.map(([x, y], i) => (i % 2 === 1) === !!odd ? <Star key={i} x={x} y={y} s={i % 3 ? 0.4 : 0.65} /> : null)}
      </Svg>
    </Animated.View>
  );
}

/** Mây trôi qua lại, gió mạnh thì trôi xa và nhanh hơn. */
function Drift({ k, x, y, s, fill, fast, back }: { k: number; x: number; y: number; s: number; fill: string; fast: boolean; back: boolean }) {
  const v = useLoop((fast ? 2600 : 7000) + s * 1500, { swing: true, rest: 0.5 });
  const far = (fast ? 24 : 13) * k * (back ? -1 : 1);
  return (
    <Piece k={k} x={x + 33 * s} y={y + 14 * s} r={38 * s} style={{ transform: [{ translateX: v.interpolate({ inputRange: [0, 1], outputRange: [-far, far] }) }] }}>
      <Cloud x={-33 * s} y={-14 * s} s={s} fill={fill} />
    </Piece>
  );
}

/** Tia sét: loé hai nhịp rồi tắt, vài giây một lần. Chỉ tia sét sáng lên, không chớp cả màn hình. */
function Bolt({ k }: { k: number }) {
  const v = useLoop(4800, { rest: 0.74 });
  return (
    <Piece k={k} x={262} y={52} r={34} style={{ opacity: v.interpolate({ inputRange: [0, 0.68, 0.7, 0.76, 0.78, 0.82, 0.95, 1], outputRange: [0, 0, 1, 1, 0.35, 1, 0, 0] }) }}>
      <Path d="M-6 -26-20 4h10l-7 26 23-34h-11l9-22z" fill={LAMP} stroke={ART.line} strokeWidth={2} strokeLinejoin="round" />
    </Piece>
  );
}

/** Sương: các dải ngang trôi ngược chiều nhau, chừa thân xe ra. */
function Fog({ k, width, night }: { k: number; width: number; night: boolean }) {
  const v = useLoop(6500, { swing: true, rest: 0.5 });
  return (
    <>
      {["M-30 12h180M216 18h214M160 62h60", "M-30 34h142M252 42h170M-30 62h120M284 78h140"].map((d, i) => (
        <Animated.View key={i} style={{ position: "absolute", left: 0, top: 0, transform: [{ translateX: v.interpolate({ inputRange: [0, 1], outputRange: i ? [16 * k, -16 * k] : [-20 * k, 20 * k] }) }] }}>
          <Svg width={width} height={(GROUND + SKY) * k} viewBox={`0 ${-SKY} 390 ${GROUND + SKY}`}>
            <Path d={d} stroke={night ? "#8296B0" : "#FFFFFF"} strokeWidth={13} strokeLinecap="round" opacity={night ? 0.4 : 0.75} />
          </Svg>
        </Animated.View>
      ))}
    </>
  );
}

/** Gió: vệt cuộn lướt từ trái sang phải rồi tan. */
function Wind({ k, width, color }: { k: number; width: number; color: string }) {
  const v = useLoop(2600, { rest: 0.5 });
  return (
    <Animated.View style={{ position: "absolute", left: 0, top: 0, opacity: v.interpolate({ inputRange: [0, 0.2, 0.75, 1], outputRange: [0, 0.9, 0.9, 0] }), transform: [{ translateX: v.interpolate({ inputRange: [0, 1], outputRange: [-0.45 * width, 0.45 * width] }) }] }}>
      <Svg width={width} height={(GROUND + SKY) * k} viewBox={`0 ${-SKY} 390 ${GROUND + SKY}`}>
        <Path d="M60 22h96c12 0 16-16 5-18-7-1-10 6-6 9M150 44h120c12 0 15 14 5 16-6 1-9-4-7-8M20 62h70M230 6h70" fill="none" stroke={color} strokeWidth={3} strokeLinecap="round" />
      </Svg>
    </Animated.View>
  );
}

/** Mưa: nét xiên trôi xuống đều. */
function Rain({ width, height, heavy, color }: { width: number; height: number; heavy: boolean; color: string }) {
  const v = useLoop(heavy ? 650 : 1300);
  // Mỗi ô 60x60 lặp lại, trôi đúng một ô rồi quay về nên không thấy giật.
  const T = 60;
  let d = "";
  for (let y = -T; y < height + T; y += T)
    for (let x = -T; x < width + T; x += T)
      d += `M${x + 14} ${y + 6}l-5 ${heavy ? 17 : 9}M${x + 44} ${y + 34}l-5 ${heavy ? 17 : 9}`;
  return (
    <View style={{ position: "absolute", top: 0, left: 0, width, height, overflow: "hidden" }}>
      <Animated.View style={{ transform: [{ translateY: v.interpolate({ inputRange: [0, 1], outputRange: [-T, 0] }) }] }}>
        <Svg width={width} height={height + T}><Path d={d} stroke={color} strokeWidth={heavy ? 2 : 1.6} strokeLinecap="round" opacity={0.6} /></Svg>
      </Animated.View>
    </View>
  );
}

/** Cảnh thu trong khung bo góc: màn chào, chưa biết vị trí nên luôn là buổi hiện tại, trời quang. */
export function SceneCard() {
  const sky = useSky();
  const [w, setW] = useState(0);
  return (
    <View onLayout={(e) => setW(e.nativeEvent.layout.width)} style={{ height: 178, borderRadius: 24, overflow: "hidden", justifyContent: "flex-end", backgroundColor: sky.bg, borderWidth: 2, borderColor: color.outline }}>
      {w ? <RoadScene width={w} sky={sky} /> : null}
    </View>
  );
}
