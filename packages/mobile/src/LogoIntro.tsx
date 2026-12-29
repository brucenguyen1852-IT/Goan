import { createRef, useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Easing, Image, StyleSheet, Text, View, useWindowDimensions } from "react-native";
import Svg, { Circle, Defs, LinearGradient, Path, Stop } from "react-native-svg";
import { LOGO } from "./logoAssets";

export const INTRO_DARK = "#0B3A63";
export const introTarget = createRef<Image>();
const FULL = { x: 74.7, y: 52.4, w: 355, h: 374 };

const BLUE = "#1770B6";
const ORANGE = "#F87121";
const EASE = Easing.bezier(0.22, 1, 0.36, 1);
const AnimatedPath = Animated.createAnimatedComponent(Path);

const G_PATH = "M 244 185 L 296 185 C 316 185, 329.6 196, 329.6 214 A 94 94 0 1 1 246.5 112.59 L 252 125.5 L 257.5 114.49 A 94 94 0 0 1 305.85 143.1 L 279.84 166.5 A 59 59 0 1 0 294.3 215 L 244 215 Q 240 215 240 211 L 240 189 Q 240 185 244 185 Z";
const ROAD = "M 295 185 L 308 185 C 322 185, 331 190, 336 200 L 372 300 L 236 300 A 94 94 0 0 0 329.6 214 C 329.6 196, 316 185, 295 185 Z";
const LANE = "M 308 187 C 327 189, 336 199, 336 218 C 336 248, 322 278, 291 297";
const WHEEL = "M 207.4 250 Q 219 245.4 227 248.3 Q 235 244 243 248.3 Q 251 245.4 262.6 250 A 28 28 0 1 1 207.4 250 Z M 209.2 258.8 Q 219.4 258.6 223.6 264 Q 215.6 262.8 209.2 258.8 Z M 260.8 258.8 Q 250.6 258.6 246.4 264 Q 254.4 262.8 260.8 258.8 Z";
const PIN = "M 252 121 C 246 111, 237 96, 233.34 88.66 A 22 22 0 1 1 270.66 88.66 C 267 96, 258 111, 252 121 Z M 252 68 A 9 9 0 1 0 252 86 A 9 9 0 1 0 252 68 Z";

function around(ox: number, oy: number, k: number, box: number, t: object[]) {
  const dx = ox * k - box / 2;
  const dy = oy * k - box / 2;
  return [{ translateX: dx }, { translateY: dy }, ...t, { translateX: -dx }, { translateY: -dy }] as never;
}

export function LogoIntro({ onDone }: { onDone?: () => void }) {
  const { width, height } = useWindowDimensions();
  const [gone, setGone] = useState(false);
  const [spot, setSpot] = useState<{ x: number; y: number; w: number } | null>(null);
  const root = useRef<View>(null);
  const v = useRef({
    core: new Animated.Value(0), wheel: new Animated.Value(0), road: new Animated.Value(0), lane: new Animated.Value(0),
    pin: new Animated.Value(0), title: new Animated.Value(0), tag: new Animated.Value(0), out: new Animated.Value(1), fly: new Animated.Value(0),
  }).current;

  const done = useRef(onDone);
  done.current = onDone;
  const finish = useRef(() => { setGone(true); done.current?.(); }).current;

  useEffect(() => {
    let alive = true;
    let wait: ReturnType<typeof setTimeout> | undefined;
    const fade = () => Animated.timing(v.out, { toValue: 0, duration: 320, easing: Easing.inOut(Easing.quad), useNativeDriver: true }).start(finish);
    const leave = () => {
      if (!alive) return;
      const target = introTarget.current;
      if (!target || !root.current) return fade();
      let settled = false;
      const settle = (next: { x: number; y: number; w: number } | null) => {
        if (settled || !alive) return;
        settled = true;
        clearTimeout(wait);
        if (next) setSpot(next); else fade();
      };
      wait = setTimeout(() => settle(null), 400);
      root.current.measureInWindow((ox, oy) => target.measureInWindow((x, y, w, h) => settle(w > 0 ? { x: x - ox + w / 2, y: y - oy + h / 2, w } : null)));
    };
    AccessibilityInfo.isReduceMotionEnabled().catch(() => true).then((reduce) => {
      if (!alive) return;
      if (reduce) {
        Object.entries(v).forEach(([key, a]) => { if (key !== "out" && key !== "fly") a.setValue(1); });
        Animated.timing(v.out, { toValue: 0, duration: 260, delay: 700, useNativeDriver: true }).start(finish);
        return;
      }
      const run = (a: Animated.Value, delay: number, duration: number, native = true) =>
        Animated.timing(a, { toValue: 1, delay, duration, easing: EASE, useNativeDriver: native });
      Animated.sequence([
        Animated.parallel([
          run(v.core, 0, 550),
          run(v.wheel, 120, 880),
          run(v.road, 240, 600),
          run(v.lane, 260, 720, false),
          run(v.pin, 480, 540),
          run(v.title, 660, 500),
          run(v.tag, 820, 480),
        ]),
        Animated.delay(450),
      ]).start(leave);
    });
    return () => { alive = false; clearTimeout(wait); };
  }, [v, finish]);

  useEffect(() => {
    if (!spot) return;
    const move = Animated.sequence([
      Animated.timing(v.fly, { toValue: 1, duration: 720, easing: Easing.bezier(0.65, 0, 0.2, 1), useNativeDriver: true }),
      Animated.timing(v.out, { toValue: 0, duration: 300, useNativeDriver: true }),
    ]);
    move.start(({ finished }) => { if (finished) finish(); });
    return () => move.stop();
  }, [v, spot, finish]);

  if (gone) return null;

  const k = Math.min((width - 32) / 370, 1.05);
  const box = 500 * k;
  const layer = { position: "absolute" as const, left: 0, top: 0, width: box, height: box };
  const roadTop = 183 * k;
  const roadH = 120 * k;
  const hidden = v.road.interpolate({ inputRange: [0, 1], outputRange: [roadH, 0] });
  const shown = v.road.interpolate({ inputRange: [0, 1], outputRange: [-roadH, 0] });

  const cx = FULL.x + FULL.w / 2;
  const cy = FULL.y + FULL.h / 2;
  const to = (value: number) => v.fly.interpolate({ inputRange: [0, 1], outputRange: [0, value] });
  const flight = spot ? around(cx, cy, k, box, [
    { translateX: to(spot.x - width / 2 - (cx - 252) * k) },
    { translateY: to(spot.y - height / 2 - (cy - 262) * k) },
    { scale: v.fly.interpolate({ inputRange: [0, 1], outputRange: [1, spot.w / (FULL.w * k)] }) },
  ]) : undefined;

  return (
    <Animated.View ref={root} pointerEvents="none" accessible={false} importantForAccessibility="no-hide-descendants"
      style={[StyleSheet.absoluteFill, s.wrap, { opacity: v.out, transform: spot ? undefined : [{ scale: v.out.interpolate({ inputRange: [0, 1], outputRange: [1.03, 1] }) }] }]}>
      <Animated.View style={[StyleSheet.absoluteFill, { backgroundColor: INTRO_DARK, opacity: v.fly.interpolate({ inputRange: [0, 0.6, 1], outputRange: [0, 1, 1] }) }]} />
      <Animated.View style={{ position: "absolute", width: box, height: box, left: width / 2 - 252 * k, top: height / 2 - 262 * k, transform: flight }}>
        <Animated.Image source={LOGO.fullDark} fadeDuration={0} resizeMode="contain" style={{ position: "absolute", left: FULL.x * k, top: FULL.y * k, width: FULL.w * k, height: FULL.h * k, opacity: v.fly.interpolate({ inputRange: [0, 0.12, 0.5, 1], outputRange: [0, 0, 1, 1] }) }} />
        <Animated.View style={[layer, { opacity: v.fly.interpolate({ inputRange: [0, 0.12, 0.5, 1], outputRange: [1, 1, 0, 0] }) }]}>
        <Animated.View style={{ position: "absolute", left: 0, top: roadTop, width: box, height: roadH, overflow: "hidden", opacity: v.road.interpolate({ inputRange: [0, 0.2, 1], outputRange: [0, 1, 1] }), transform: [{ translateY: shown }] }}>
          <Animated.View style={{ position: "absolute", left: 0, top: -roadTop, width: box, height: box, transform: [{ translateY: hidden }] }}>
            <Svg width={box} height={box} viewBox="0 0 500 500">
              <Defs>
                <LinearGradient id="introRoad" x1="0.1" y1="0" x2="0.3" y2="1">
                  <Stop offset="0" stopColor="#FB8037" />
                  <Stop offset="0.45" stopColor="#F87121" />
                  <Stop offset="1" stopColor="#EA641A" />
                </LinearGradient>
              </Defs>
              <Path d={ROAD} fill="url(#introRoad)" />
              <AnimatedPath d={LANE} fill="none" stroke="#FFFFFF" strokeWidth={4.5} strokeDasharray="14 8"
                strokeDashoffset={v.lane.interpolate({ inputRange: [0, 1], outputRange: [44, 0] })} />
            </Svg>
          </Animated.View>
        </Animated.View>

        <Animated.View style={[layer, { opacity: v.core, transform: around(252, 210, k, box, [{ scale: v.core.interpolate({ inputRange: [0, 1], outputRange: [0.88, 1] }) }]) }]}>
          <Animated.View style={[layer, { transform: around(235, 255, k, box, [{ rotate: v.wheel.interpolate({ inputRange: [0, 0.62, 1], outputRange: ["-34deg", "5deg", "0deg"] }) }]) }]}>
            <Svg width={box} height={box} viewBox="0 0 500 500">
              <Circle cx={235} cy={255} r={30.5} fill="none" stroke={BLUE} strokeWidth={7} />
              <Path d={WHEEL} fill={BLUE} fillRule="evenodd" />
              <Circle cx={235} cy={255} r={5.8} fill="#FFFFFF" />
            </Svg>
          </Animated.View>
          <View style={layer}>
            <Svg width={box} height={box} viewBox="0 0 500 500">
              <Path d={G_PATH} fill={BLUE} />
            </Svg>
          </View>
        </Animated.View>

        <Animated.View style={[layer, {
          opacity: v.pin.interpolate({ inputRange: [0, 0.68, 1], outputRange: [0, 1, 1] }),
          transform: around(252, 121, k, box, [
            { translateY: v.pin.interpolate({ inputRange: [0, 0.68, 1], outputRange: [-24 * k, 2.5 * k, 0] }) },
            { scale: v.pin.interpolate({ inputRange: [0, 0.68, 1], outputRange: [0.75, 1.04, 1] }) },
          ]),
        }]}>
          <Svg width={box} height={box} viewBox="0 0 500 500">
            <Defs>
              <LinearGradient id="introPin" x1="0" y1="0" x2="0" y2="1">
                <Stop offset="0" stopColor="#FB8037" />
                <Stop offset="1" stopColor="#EA641A" />
              </LinearGradient>
            </Defs>
            <Path d={PIN} fill="url(#introPin)" fillRule="evenodd" />
          </Svg>
        </Animated.View>

        <Animated.View style={{ position: "absolute", left: 0, width: box, top: 318 * k, alignItems: "center", opacity: v.title, transform: [{ translateY: v.title.interpolate({ inputRange: [0, 1], outputRange: [14 * k, 0] }) }] }}>
          <Text allowFontScaling={false} style={{ fontFamily: "Montserrat_800ExtraBold", fontSize: 82 * k, lineHeight: 92 * k, letterSpacing: -1.5 * k, color: BLUE }}>
            Go<Text style={{ color: ORANGE }}>An</Text>
          </Text>
        </Animated.View>
        <Animated.View style={{ position: "absolute", left: -40, width: box + 80, top: 408 * k, alignItems: "center", opacity: v.tag, transform: [{ translateY: v.tag.interpolate({ inputRange: [0, 1], outputRange: [8 * k, 0] }) }] }}>
          <Text allowFontScaling={false} numberOfLines={1} style={{ fontFamily: "Montserrat_700Bold", fontSize: 13 * k, lineHeight: 18 * k, letterSpacing: 2 * k, color: BLUE }}>
            <Text style={{ color: ORANGE }}>—  </Text>LÁI HỘ AN TOÀN - VỀ NHÀ AN TÂM<Text style={{ color: ORANGE }}>  —</Text>
          </Text>
        </Animated.View>
        </Animated.View>
      </Animated.View>
    </Animated.View>
  );
}

const s = StyleSheet.create({ wrap: { backgroundColor: "#FFFFFF", zIndex: 1000 } });
