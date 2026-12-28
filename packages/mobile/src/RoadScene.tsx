import { type ReactNode, useEffect, useRef } from "react";
import { AccessibilityInfo, Animated, Easing, Image, type ImageSourcePropType, Platform, View } from "react-native";
import Svg, { Circle, Defs, LinearGradient, Path, Rect, Stop } from "react-native-svg";
import { type Sky, useSky } from "./sky";

const GROUND = 132, SKY = 160;
const GOLD = "#FCD34D";

type Light = "day" | "dusk" | "night";
const BACK: Record<Light, ImageSourcePropType> = { day: require("../assets/scene/back-day.png"), dusk: require("../assets/scene/back-dusk.png"), night: require("../assets/scene/back-night.png") };
const NEAR: Record<Light, ImageSourcePropType> = { day: require("../assets/scene/near-day.png"), dusk: require("../assets/scene/near-dusk.png"), night: require("../assets/scene/near-night.png") };
const CLOUD: Record<Light, ImageSourcePropType> = { day: require("../assets/scene/cloud-day.png"), dusk: require("../assets/scene/cloud-dusk.png"), night: require("../assets/scene/cloud-night.png") };
const CLOUD_FAR: Record<Light, ImageSourcePropType> = { day: require("../assets/scene/cloud-far-day.png"), dusk: require("../assets/scene/cloud-far-dusk.png"), night: require("../assets/scene/cloud-far-night.png") };
const CAR = require("../assets/scene/car.png"), CAR_LIT = require("../assets/scene/car-lit.png"), WHEEL = require("../assets/scene/wheel.png");
const FIRE = [require("../assets/scene/fire-1.png"), require("../assets/scene/fire-2.png")] as const;

export const DRAGON_NIGHT = BACK.night;

const HORIZON: Record<Light, string> = { day: "#E9F7FF", dusk: "#FFD9AE", night: "#2B5C8C" };
const SUN: Partial<Record<Sky["part"], [x: number, y: number, r: number, fill: string]>> = {
  dawn: [150, 60, 21, "#FFE9B0"],
  morning: [84, 24, 13, "#FFD25A"],
  noon: [60, 14, 14, "#FFC93F"],
  afternoon: [104, 42, 16, "#FFB938"],
  dusk: [150, 60, 21, "#FFE3A0"],
};
const STARS = [[178, -84], [232, -60], [262, -96], [150, 4], [246, 12], [372, -20], [206, -22], [338, -34], [28, -40], [112, -28], [300, 8], [20, 2]] as const;

export const lightOf = (sky: Sky): Light => (sky.deep ? "night" : sky.part === "dusk" || sky.part === "dawn" ? "dusk" : "day");

export function RoadScene({ width, sky: given }: { width: number; sky?: Sky }) {
  const own = useSky();
  const sky = given ?? own;
  const { part, condition: c, lights } = sky;
  const k = width / 390;
  const night = part === "night";
  const light = lightOf(sky);
  const covered = c !== "clear" && c !== "partly";
  const wet = c === "rain" || c === "drizzle" || c === "storm";
  const sun = covered ? undefined : SUN[part];
  const breeze = sky.windy || c === "storm" ? 0.5 : 1;
  const veil = c === "fog" ? 0.55 : c === "rain" ? 0.34 : c === "cloudy" || c === "drizzle" ? 0.26 : c === "storm" ? 0.2 : 0;
  return (
    <View style={{ width, height: GROUND * k }} pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <View style={{ position: "absolute", left: 0, bottom: 0, width, height: (GROUND + SKY) * k }}>
        {covered ? null : (
          <Svg width={width} height={134 * k} style={{ position: "absolute", left: 0, top: (SKY - 40) * k }}>
            <Defs><LinearGradient id="horizon" x1="0" y1="0" x2="0" y2="1"><Stop offset="0" stopColor={HORIZON[light]} stopOpacity={0} /><Stop offset="1" stopColor={HORIZON[light]} stopOpacity={0.9} /></LinearGradient></Defs>
            <Rect x={0} y={0} width={width} height={134 * k} fill="url(#horizon)" />
          </Svg>
        )}
        {night && !covered ? <><Moon k={k} /><Stars k={k} odd /><Stars k={k} /></> : null}
        {sun ? <Sun k={k} at={sun} /> : null}
        <Strip k={k} source={CLOUD_FAR[light]} y={20} w={500} h={20} step={110} ms={12000 * breeze} />
        {c === "fog" ? null : <Strip k={k} source={CLOUD[light]} y={-6} w={630} h={40} step={240} ms={(covered ? 15000 : 12000) * breeze} />}
        {covered && c !== "fog" ? <Strip k={k} source={CLOUD[light]} y={-40} w={630} h={40} step={240} ms={21000 * breeze} dim={0.75} /> : null}
        {c === "storm" ? <Bolt k={k} /> : null}
        <Layer k={k} source={BACK[light]} x={0} y={0} w={390} h={GROUND} />
        {night && !wet && c !== "fog" ? <Fire k={k} /> : null}
        {veil ? <View style={{ position: "absolute", left: 0, right: 0, top: SKY * k, height: 100 * k, backgroundColor: sky.bg, opacity: veil }} /> : null}
        <Strip k={k} source={NEAR[light]} y={38} w={390} h={66} step={390} ms={4000} twice />
        <Dashes k={k} />
        {wet ? <Svg width={width} height={16 * k} viewBox="0 104 390 16" style={{ position: "absolute", left: 0, top: (SKY + 104) * k }}><Path d="M20 107h46M300 106h40M96 117h22M250 116h34" stroke="#FFFFFF" strokeWidth={2} strokeLinecap="round" opacity={0.3} /></Svg> : null}
        <Trail k={k} y={78} length={34} hot ms={600} /><Trail k={k} y={86} length={22} ms={520} /><Trail k={k} y={93} length={42} hot ms={460} /><Trail k={k} y={100} length={26} ms={400} />
        <Car k={k} lit={lights} />
        {c === "fog" ? <Fog k={k} width={width} night={night} /> : null}
        {sky.windy && c !== "fog" ? <Wind k={k} width={width} color={sky.deep ? "#BFD4E8" : "#FFFFFF"} /> : null}
        {wet ? <Rain width={width} height={(97 + SKY) * k} heavy={c !== "drizzle"} color={sky.deep ? "#A9C3E2" : "#FFFFFF"} /> : null}
      </View>
    </View>
  );
}

function Layer({ k, source, x, y, w, h, style }: { k: number; source: ImageSourcePropType; x: number; y: number; w: number; h: number; style?: object }) {
  return <Animated.Image source={source} fadeDuration={0} resizeMode="stretch" style={[{ position: "absolute", left: x * k, top: (y + SKY) * k, width: w * k, height: h * k }, style]} />;
}

function Strip({ k, source, y, w, h, step, ms, twice, dim = 1 }: { k: number; source: ImageSourcePropType; y: number; w: number; h: number; step: number; ms: number; twice?: boolean; dim?: number }) {
  const v = useLoop(ms);
  const size = { width: w * k, height: h * k };
  return (
    <Animated.View style={{ position: "absolute", left: 0, top: (y + SKY) * k, flexDirection: "row", width: w * k * (twice ? 2 : 1), opacity: dim, transform: [{ translateX: v.interpolate({ inputRange: [0, 1], outputRange: [0, -step * k] }) }] }}>
      <Image source={source} fadeDuration={0} resizeMode="stretch" style={size} />
      {twice ? <Image source={source} fadeDuration={0} resizeMode="stretch" style={size} /> : null}
    </Animated.View>
  );
}

function Dashes({ k }: { k: number }) {
  const v = useLoop(267);
  return (
    <Animated.View style={{ position: "absolute", left: 0, top: (SKY + 108) * k, transform: [{ translateX: v.interpolate({ inputRange: [0, 1], outputRange: [0, -26 * k] }) }] }}>
      <Svg width={420 * k} height={4 * k} viewBox="0 0 420 4"><Path d="M2 2H420" stroke="#FFFFFF" strokeOpacity={0.75} strokeWidth={2.2} strokeDasharray="14 12" /></Svg>
    </Animated.View>
  );
}

function Trail({ k, y, length, ms, hot }: { k: number; y: number; length: number; ms: number; hot?: boolean }) {
  const v = useLoop(ms, { rest: 1 });
  return <Animated.View style={{ position: "absolute", left: 0, top: (SKY + y) * k, width: length * k, height: 1.3 * k, borderRadius: k, backgroundColor: hot ? "#FF9A4D" : "#FFFFFF", opacity: v.interpolate({ inputRange: [0, 1], outputRange: [0.85, 0] }), transform: [{ translateX: v.interpolate({ inputRange: [0, 1], outputRange: [96 * k, -20 * k] }) }] }} />;
}

function Car({ k, lit }: { k: number; lit: boolean }) {
  const bob = useLoop(330, { swing: true, rest: 0.5 });
  const turn = useLoop(545);
  const spinning = { transform: [{ rotate: turn.interpolate({ inputRange: [0, 1], outputRange: ["0deg", "360deg"] }) }] };
  return (
    <>
      <Layer k={k} source={lit ? CAR_LIT : CAR} x={104} y={58} w={226} h={56} style={{ transform: [{ translateY: bob.interpolate({ inputRange: [0, 1], outputRange: [-0.6 * k, 0.6 * k] }) }] }} />
      {[48, 190].map((c) => <Layer key={c} k={k} source={WHEEL} x={118 + c * 0.58 - 10} y={67 + 55 * 0.58 - 10} w={20} h={20} style={spinning} />)}
    </>
  );
}

function Fire({ k }: { k: number }) {
  const v = useLoop(4000);
  const flick = useLoop(130, { swing: true });
  const on = v.interpolate({ inputRange: [0, 0.12, 0.42, 0.55, 1], outputRange: [0, 1, 1, 0, 0] });
  const grow = { transformOrigin: "left center", transform: [{ scaleX: v.interpolate({ inputRange: [0, 0.18, 0.42, 0.55, 1], outputRange: [0.1, 1, 1.05, 0.6, 0.1] }) }] };
  return (
    <Animated.View style={{ position: "absolute", left: 0, top: 0, opacity: on }}>
      <Layer k={k} source={FIRE[0]} x={322} y={8} w={68} h={52} style={grow} />
      <Layer k={k} source={FIRE[1]} x={322} y={8} w={68} h={52} style={[grow, { opacity: flick }]} />
    </Animated.View>
  );
}

function Moon({ k }: { k: number }) {
  return (
    <Piece k={k} x={70} y={24} r={26}>
      <Circle r={24} fill="#FFE9B0" opacity={0.1} /><Circle r={17} fill="#FFE9B0" opacity={0.14} />
      <Circle r={11} fill="#FBEFC9" /><Circle cx={-4} cy={-3} r={2.2} fill="#E3D19C" /><Circle cx={4} cy={4} r={1.6} fill="#E3D19C" />
    </Piece>
  );
}

export const spin = (a: Animated.CompositeAnimation) => (Platform.OS === "web" ? Animated.sequence([a]) : a);

function useLoop(duration: number, { swing, rest = 0 }: { swing?: boolean; rest?: number } = {}) {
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

function Piece({ k, x, y, r, style, children }: { k: number; x: number; y: number; r: number; style?: object; children: ReactNode }) {
  return (
    <Animated.View style={[{ position: "absolute", left: (x - r) * k, top: (y - r + SKY) * k, width: 2 * r * k, height: 2 * r * k }, style]}>
      <Svg width={2 * r * k} height={2 * r * k} viewBox={`${-r} ${-r} ${2 * r} ${2 * r}`}>{children}</Svg>
    </Animated.View>
  );
}

function Sun({ k, at: [x, y, r, fill] }: { k: number; at: [number, number, number, string] }) {
  const v = useLoop(3200, { swing: true, rest: 0.5 });
  return (
    <>
      <Piece k={k} x={x} y={y} r={r * 2.6} style={{ opacity: v.interpolate({ inputRange: [0, 1], outputRange: [0.55, 1] }), transform: [{ scale: v.interpolate({ inputRange: [0, 1], outputRange: [0.92, 1.06] }) }] }}>
        <Circle r={r * 2.4} fill="#FFF3C9" opacity={0.22} /><Circle r={r * 1.8} fill="#FFF3C9" opacity={0.3} /><Circle r={r * 1.35} fill="#FFF3C9" opacity={0.4} />
      </Piece>
      <Piece k={k} x={x} y={y} r={r}><Circle r={r} fill={fill} /></Piece>
    </>
  );
}

function Stars({ k, odd }: { k: number; odd?: boolean }) {
  const v = useLoop(odd ? 1700 : 2300, { swing: true, rest: 1 });
  return (
    <Animated.View style={{ position: "absolute", left: 0, top: 0, opacity: v.interpolate({ inputRange: [0, 1], outputRange: [0.3, 1] }) }}>
      <Svg width={390 * k} height={(SKY + 40) * k} viewBox={`0 ${-SKY} 390 ${SKY + 40}`}>
        {STARS.map(([x, y], i) => (i % 2 === 1) === !!odd ? <Circle key={i} cx={x} cy={y} r={i % 3 ? 1 : 1.6} fill="#FFFFFF" /> : null)}
      </Svg>
    </Animated.View>
  );
}

function Bolt({ k }: { k: number }) {
  const v = useLoop(4800, { rest: 0.74 });
  return (
    <Piece k={k} x={262} y={52} r={34} style={{ opacity: v.interpolate({ inputRange: [0, 0.68, 0.7, 0.76, 0.78, 0.82, 0.95, 1], outputRange: [0, 0, 1, 1, 0.35, 1, 0, 0] }) }}>
      <Path d="M-6 -26-20 4h10l-7 26 23-34h-11l9-22z" fill={GOLD} />
    </Piece>
  );
}

function Fog({ k, width, night }: { k: number; width: number; night: boolean }) {
  const v = useLoop(6500, { swing: true, rest: 0.5 });
  return (
    <>
      {["M-30 12h180M216 18h214M160 62h60", "M-30 34h142M252 42h170M-30 62h120M284 78h140"].map((d, i) => (
        <Animated.View key={i} style={{ position: "absolute", left: 0, top: 0, transform: [{ translateX: v.interpolate({ inputRange: [0, 1], outputRange: i ? [16 * k, -16 * k] : [-20 * k, 20 * k] }) }] }}>
          <Svg width={width} height={(GROUND + SKY) * k} viewBox={`0 ${-SKY} 390 ${GROUND + SKY}`}>
            <Path d={d} stroke={night ? "#8296B0" : "#FFFFFF"} strokeWidth={17} strokeLinecap="round" opacity={night ? 0.2 : 0.4} />
          </Svg>
        </Animated.View>
      ))}
    </>
  );
}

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

function Rain({ width, height, heavy, color }: { width: number; height: number; heavy: boolean; color: string }) {
  const v = useLoop(heavy ? 650 : 1300);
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
