/**
 * Cảnh đầu trang chủ app khách và màn hình gọi: cả dịch vụ trong một hình. Phố bên trái, tài xế GoAn
 * cầm lái, chủ xe ngồi sau, bên phải là nhà. Trời là trời thật ở khu vực của người dùng (sky.ts):
 * buổi, nắng, mây, mưa, dông, sương mù. Các mảnh vẽ ở `Scenery.tsx`.
 *
 * Khung vẽ cao hơn phần đường và nhà (`SKY` đơn vị phía trên) để mặt trời, mây, mưa phủ lên cả vùng
 * chữ chào. Đặt trong khối cùng màu `sky.bg` nên không thấy mép.
 */
import { useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Easing, View } from "react-native";
import Svg, { Path, Rect } from "react-native-svg";
import { ART, CarSide, Cloud, House, MoonArt, Star, SunFace, Tree } from "./Scenery";
import { type Sky, useSky } from "./sky";
import { color } from "./theme";

const LAMP = ART.sun;
const GROUND = 132, SKY = 110;

/** Chỗ mặt trời theo buổi: mọc sau phố, trưa lên cao, chiều ngả về phía nhà. */
const SUN: Partial<Record<Sky["part"], [x: number, y: number, r: number]>> = {
  dawn: [196, 40, 22],
  morning: [244, 14, 19],
  noon: [262, -12, 21],
  afternoon: [286, -4, 21],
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
  return (
    <View style={{ width, height: GROUND * k }} pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <View style={{ position: "absolute", left: 0, bottom: 0 }}>
        <Svg width={width} height={(GROUND + SKY) * k} viewBox={`0 ${-SKY} 390 ${GROUND + SKY}`}>
          {night && !covered ? (
            <>
              <MoonArt x={286} y={-10} s={0.8} />
              {STARS.map(([x, y], i) => <Star key={i} x={x} y={y} s={i % 3 ? 0.4 : 0.65} />)}
            </>
          ) : null}
          {sun ? <SunFace x={sun[0]} y={sun[1]} s={sun[2] / 24} /> : null}
          {c === "partly" ? <><Cloud x={226} y={night ? -46 : (sun?.[1] ?? 0) + 2} s={0.95} fill={cloud} /><Cloud x={140} y={2} s={0.7} fill={cloud} /></> : null}
          {covered && c !== "fog" ? (
            <>
              <Cloud x={236} y={-72} s={1.25} fill={cloud} />
              <Cloud x={300} y={-14} s={1} fill={cloud} />
              <Cloud x={150} y={12} s={0.75} fill={cloud} />
            </>
          ) : null}
          {c === "storm" ? <Path d="M246 -24 232 6h10l-7 26 23-34h-11l9-22z" fill={LAMP} /> : null}

          <Path d="M-4 100V54H26V36H60V62H80V46H110V100ZM226 100V68H248V52H276V100Z" fill={sky.far} stroke={ART.line} strokeWidth={2.4} strokeLinejoin="round" />
          <Path d="M8 64h7v7H8zM36 46h7v7h-7zM36 60h7v7h-7zM47 60h7v7h-7zM88 56h6v7h-6zM98 70h6v7h-6zM256 62h6v7h-6z" fill={lights ? LAMP : "#FFFFFF"} opacity={lights ? 1 : 0.7} />
          <Path d="M-6 140V94C40 82 90 92 140 90S250 82 300 88S370 86 398 90V140Z" fill={ART.leaf} stroke={ART.line} strokeWidth={2.4} />
          <Tree x={284} y={97} s={0.95} /><Tree x={16} y={97} s={0.8} />
          <House x={332} y={98} s={1.25} lit={lights} />
          <Tree x={378} y={99} s={0.85} />
          <Rect x={-4} y={99} width={398} height={40} fill={deep ? "#4B6068" : ART.slate} stroke={ART.line} strokeWidth={2.4} />
          <Path d="M-6 112H396" stroke={ART.cream} strokeWidth={3} strokeDasharray="18 14" strokeLinecap="round" />
          {wet ? <Path d="M20 107h46M300 106h40M96 109h22" stroke="#FFFFFF" strokeWidth={2.5} strokeLinecap="round" opacity={0.35} /> : null}
          <CarSide x={176} y={107} lights={lights} />
          {c === "fog" ? (
            // Ba dải ngang phủ qua phố và nhà, chừa thân xe ra.
            <Path d="M-10 -34h250M190 -14h220M-10 34h112M252 42h150M-10 62h100M284 78h120" stroke={night ? "#8296B0" : "#FFFFFF"} strokeWidth={13} strokeLinecap="round" opacity={night ? 0.4 : 0.75} />
          ) : null}
        </Svg>
        {wet ? <Rain width={width} height={(97 + SKY) * k} heavy={c !== "drizzle"} color={deep ? "#A9C3E2" : "#FFFFFF"} /> : null}
      </View>
    </View>
  );
}

/** Mưa: nét xiên trôi xuống đều. Bật Giảm chuyển động thì đứng yên. */
function Rain({ width, height, heavy, color }: { width: number; height: number; heavy: boolean; color: string }) {
  const v = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    let loop: Animated.CompositeAnimation | null = null;
    let gone = false;
    AccessibilityInfo.isReduceMotionEnabled().then((still) => {
      if (still || gone) return;
      loop = Animated.loop(Animated.timing(v, { toValue: 1, duration: heavy ? 650 : 1300, easing: Easing.linear, useNativeDriver: true }));
      loop.start();
    }).catch(() => undefined);
    return () => { gone = true; loop?.stop(); };
  }, [v, heavy]);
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
