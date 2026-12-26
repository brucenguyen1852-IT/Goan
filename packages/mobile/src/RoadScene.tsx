/**
 * Cảnh đầu trang chủ app khách và màn hình gọi: cả dịch vụ trong một hình. Phố bên trái, tài xế GoAn
 * cầm lái, chủ xe ngồi sau, bên phải là nhà. Trời là trời thật ở khu vực của người dùng (sky.ts):
 * buổi, nắng, mây, mưa, dông, sương mù. Đêm quang mây là bản gốc màu navy của logo.
 *
 * Khung vẽ cao hơn phần đường và nhà (`SKY` đơn vị phía trên) để mặt trời, mây, mưa phủ lên cả vùng
 * chữ chào. Đặt trong khối cùng màu `sky.bg` nên không thấy mép.
 */
import { useEffect, useRef } from "react";
import { AccessibilityInfo, Animated, Easing, View } from "react-native";
import Svg, { Circle, G, Path, Rect } from "react-native-svg";
import { type Sky, useSky } from "./sky";

const NAVY = "#13386B", GLASS = "#A9C3E2", LAMP = "#FFB81C", GREEN = "#1C8A44";
const GROUND = 132, SKY = 110;

/** Chỗ mặt trời theo buổi: mọc sau phố, trưa lên cao, chiều ngả về phía nhà. */
const SUN: Partial<Record<Sky["part"], [x: number, y: number, r: number, fill: string]>> = {
  dawn: [196, 40, 22, "#F28A4B"],
  morning: [244, 14, 19, "#FFC23D"],
  noon: [276, -52, 21, "#FFB81C"],
  afternoon: [286, -4, 21, "#F59B23"],
  dusk: [288, 44, 25, "#D9482B"],
};
const STARS = [[178, -84], [232, -60], [262, -96], [150, 4], [246, 12], [372, -20], [206, -22], [298, 6]] as const;

function Cloud({ x, y, s = 1, fill }: { x: number; y: number; s?: number; fill: string }) {
  return <Path transform={`translate(${x} ${y}) scale(${s})`} d="M10 30a10 10 0 0 1 1-20A15 15 0 0 1 39 5a12.5 12.5 0 0 1 17 10 7.6 7.6 0 0 1 1 15z" fill={fill} />;
}

export function RoadScene({ width, sky: given }: { width: number; sky?: Sky }) {
  const own = useSky();
  const sky = given ?? own;
  const { part, condition: c, lights, deep } = sky;
  const k = width / 390;
  const night = part === "night";
  const covered = c !== "clear" && c !== "partly";
  const wet = c === "rain" || c === "drizzle" || c === "storm";
  const sun = covered ? undefined : SUN[part];
  const cloud = night ? (c === "storm" ? "#1E3C64" : "#36588A") : c === "storm" ? "#5D7089" : covered ? "#EDF1F4" : "#FFFFFF";
  return (
    <View style={{ width, height: GROUND * k }} pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <View style={{ position: "absolute", left: 0, bottom: 0 }}>
        <Svg width={width} height={(GROUND + SKY) * k} viewBox={`0 ${-SKY} 390 ${GROUND + SKY}`}>
          {night && !covered ? (
            <>
              <Path d="M330 -30a17 17 0 1 1 -18 -25 14 14 0 0 0 18 25z" fill="#F4E3B2" />
              {STARS.map(([x, y], i) => <Circle key={i} cx={x} cy={y} r={i % 3 ? 1.3 : 2} fill="#FFFFFF" opacity={0.8} />)}
            </>
          ) : null}
          {sun ? <Circle cx={sun[0]} cy={sun[1]} r={sun[2]} fill={sun[3]} /> : null}
          {c === "partly" ? <><Cloud x={226} y={night ? -46 : (sun?.[1] ?? 0) + 2} s={0.95} fill={cloud} /><Cloud x={140} y={2} s={0.7} fill={cloud} /></> : null}
          {covered && c !== "fog" ? (
            <>
              <Cloud x={196} y={-70} s={1.5} fill={cloud} />
              <Cloud x={276} y={-28} s={1.1} fill={cloud} />
              <Cloud x={132} y={-6} s={1} fill={cloud} />
            </>
          ) : null}
          {c === "storm" ? <Path d="M246 -24 232 6h10l-7 26 23-34h-11l9-22z" fill={LAMP} /> : null}

          <Path d="M0 98V52h26V34h34v26h20V44h30v54zM226 98V66h22V50h28v48z" fill={sky.far} />
          <Path d="M8 62h7v7H8zM36 44h7v7h-7zM36 58h7v7h-7zM47 58h7v7h-7zM88 54h6v7h-6zM98 68h6v7h-6zM256 60h6v7h-6z" fill={lights ? LAMP : "#FFFFFF"} opacity={lights ? 0.75 : 0.55} />
          {/* Nhà */}
          <Path d="M306 98V60l28-22 28 22v38z" fill="#FFFFFF" />
          <Path d="M298 62 334 32l36 30-5 6-31-25.5L303 68z" fill="#3DB168" />
          <Path d="M326 98V74h16v24z" fill={GREEN} />
          <Path d="M312 70h9v10h-9zM347 70h9v10h-9z" fill={lights ? LAMP : GLASS} />
          <Circle cx={375} cy={82} r={11} fill="#2B8E52" /><Rect x={373} y={88} width={4} height={10} fill="#16733A" />
          <Rect x={0} y={97} width={390} height={35} fill={GREEN} />
          <Path d="M-6 114H396" stroke="#FFFFFF" strokeWidth={3} strokeDasharray="18 14" opacity={0.85} />
          {wet ? <Path d="M20 107h46M150 123h64M300 106h40M96 126h22" stroke="#FFFFFF" strokeWidth={2.5} strokeLinecap="round" opacity={0.28} /> : null}
          {/* Xe: đuôi trái, đầu phải */}
          {lights ? <Path d="M236 80 306 66v32H238z" fill={LAMP} opacity={deep ? 0.3 : 0.45} /> : null}
          <Path d="M112 94V80c0-6 3-9 9-10l17-2.5 14-15.500c4-4.5 8-6 14-6h26c6 0 10 1.5 14 6l14 15 13 3c7 1.6 11 5 11 12v12z" fill="#FFFFFF" />
          <Path d="M146 68l11-12c2.5-2.8 5-4 9-4h9v16zM181 52h11c4 0 6.5 1 9 3.800L212 68h-31z" fill={GLASS} />
          <G>
            <Path d="M156 68c.4-4 2.8-6.2 6.5-6.200S168.6 64 169 68z" fill={NAVY} /><Circle cx={162.5} cy={58.5} r={4} fill="#F3C7A0" />
            <Path d="M187 68c.4-4 2.8-6.2 6.5-6.200s6.1 2.2 6.5 6.200z" fill={GREEN} /><Circle cx={193.5} cy={58.5} r={4} fill="#F3C7A0" /><Path d="M189 57.500a4.6 4.6 0 0 1 9 0h2.500v1.500H189z" fill={GREEN} />
          </G>
          <Path d="M112 82h132v12H112z" fill="#D5E0EC" />
          <Path d="M236 76h8v7h-10z" fill={LAMP} /><Path d="M112 76h6v7h-6z" fill="#E5533D" />
          <Path d="M172 74h7" stroke={NAVY} strokeWidth={2} />
          {[140, 216].map((x) => <G key={x}><Circle cx={x} cy={95} r={11} fill="#0C2749" /><Circle cx={x} cy={95} r={4.5} fill="#D5E0EC" /></G>)}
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
