/**
 * Màn mở app — dựng lại đúng bản animation chủ dự án thiết kế (goan-splash-white.svg):
 *   0,00s  chữ G và vô lăng hiện dần, phóng từ 88% lên 100%
 *   0,12s  vô lăng đánh lái từ −34° quá tay 5° rồi về thẳng
 *   0,24s  con đường cam lộ dần từ trên xuống, vạch kẻ trắng chạy theo
 *   0,48s  ghim định vị rơi xuống, nhún nhẹ rồi đứng yên
 *   0,66s  chữ GoAn trồi lên; 0,82s dòng "Lái hộ an toàn - Về nhà an tâm"
 * Giữ một nhịp rồi cả lớp tan vào app. Các lớp là SVG riêng để chạy chuyển động bằng native driver.
 * Máy bật Giảm chuyển động: hiện ngay hình cuối, chỉ mờ dần.
 */
import { useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Easing, StyleSheet, Text, View, useWindowDimensions } from "react-native";
import Svg, { Circle, Defs, LinearGradient, Path, Stop } from "react-native-svg";

const TEAL = "#0D4F4F";
const ORANGE = "#F97316";
const EASE = Easing.bezier(0.22, 1, 0.36, 1);
const AnimatedPath = Animated.createAnimatedComponent(Path);

const G_PATH = "M 244 185 L 296 185 C 316 185, 329.6 196, 329.6 214 A 94 94 0 1 1 246.5 112.59 L 252 125.5 L 257.5 114.49 A 94 94 0 0 1 305.85 143.1 L 279.84 166.5 A 59 59 0 1 0 294.3 215 L 244 215 Q 240 215 240 211 L 240 189 Q 240 185 244 185 Z";
const ROAD = "M 295 185 L 308 185 C 322 185, 331 190, 336 200 L 372 300 L 236 300 A 94 94 0 0 0 329.6 214 C 329.6 196, 316 185, 295 185 Z";
const LANE = "M 308 187 C 327 189, 336 199, 336 218 C 336 248, 322 278, 291 297";
const WHEEL = "M 204 251 Q 219 245 227 248 Q 235 244 243 248 Q 251 245 266 251 L 265 259 Q 252 257 245 265 L 241 285 L 229 285 L 225 265 Q 218 257 205 259 Z";
const PIN = "M 252 121 C 246 111, 237 96, 233.34 88.66 A 22 22 0 1 1 270.66 88.66 C 267 96, 258 111, 252 121 Z M 252 68 A 9 9 0 1 0 252 86 A 9 9 0 1 0 252 68 Z";

/** Phép xoay/phóng quanh một điểm (đơn vị khung 500) cho lớp vuông cạnh `box` px. */
function around(ox: number, oy: number, k: number, box: number, t: object[]) {
  const dx = ox * k - box / 2;
  const dy = oy * k - box / 2;
  return [{ translateX: dx }, { translateY: dy }, ...t, { translateX: -dx }, { translateY: -dy }] as never;
}

export function LogoIntro({ onDone }: { onDone?: () => void }) {
  const { width, height } = useWindowDimensions();
  const [gone, setGone] = useState(false);
  const v = useRef({
    core: new Animated.Value(0), wheel: new Animated.Value(0), road: new Animated.Value(0), lane: new Animated.Value(0),
    pin: new Animated.Value(0), title: new Animated.Value(0), tag: new Animated.Value(0), out: new Animated.Value(1),
  }).current;

  useEffect(() => {
    let alive = true;
    AccessibilityInfo.isReduceMotionEnabled().then((reduce) => {
      if (!alive) return;
      const finish = () => { setGone(true); onDone?.(); };
      if (reduce) {
        Object.entries(v).forEach(([key, a]) => { if (key !== "out") a.setValue(1); });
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
          run(v.lane, 260, 720, false), // strokeDashoffset không chạy được bằng native driver
          run(v.pin, 480, 540),
          run(v.title, 660, 500),
          run(v.tag, 820, 480),
        ]),
        Animated.delay(450),
        Animated.timing(v.out, { toValue: 0, duration: 320, easing: Easing.inOut(Easing.quad), useNativeDriver: true }),
      ]).start(finish);
    });
    return () => { alive = false; };
  }, [v, onDone]);

  if (gone) return null;

  // Khung thiết kế 500×500; dòng khẩu hiệu rộng ~360 đơn vị nên co theo bề ngang màn hình.
  const k = Math.min((width - 32) / 370, 1.05);
  const box = 500 * k;
  const layer = { position: "absolute" as const, left: 0, top: 0, width: box, height: box };
  const roadTop = 183 * k;
  const roadH = 120 * k;
  const hidden = v.road.interpolate({ inputRange: [0, 1], outputRange: [roadH, 0] });
  const shown = v.road.interpolate({ inputRange: [0, 1], outputRange: [-roadH, 0] });

  return (
    <Animated.View pointerEvents="none" accessible={false} importantForAccessibility="no-hide-descendants"
      style={[StyleSheet.absoluteFill, s.wrap, { opacity: v.out, transform: [{ scale: v.out.interpolate({ inputRange: [0, 1], outputRange: [1.03, 1] }) }] }]}>
      {/* Tâm khung (252, 250) trùng tâm màn hình, nhích lên một chút cho cân thị giác. */}
      <View style={{ position: "absolute", width: box, height: box, left: width / 2 - 252 * k, top: height / 2 - 262 * k }}>
        {/* Con đường: cửa sổ cắt trượt xuống, nội dung bên trong đứng yên → lộ dần từ trên xuống. */}
        <Animated.View style={{ position: "absolute", left: 0, top: roadTop, width: box, height: roadH, overflow: "hidden", opacity: v.road.interpolate({ inputRange: [0, 0.2, 1], outputRange: [0, 1, 1] }), transform: [{ translateY: shown }] }}>
          <Animated.View style={{ position: "absolute", left: 0, top: -roadTop, width: box, height: box, transform: [{ translateY: hidden }] }}>
            <Svg width={box} height={box} viewBox="0 0 500 500">
              <Defs>
                <LinearGradient id="introRoad" x1="0.1" y1="0" x2="0.3" y2="1">
                  <Stop offset="0" stopColor="#FB8A3C" />
                  <Stop offset="0.45" stopColor="#F97316" />
                  <Stop offset="1" stopColor="#EE6608" />
                </LinearGradient>
              </Defs>
              <Path d={ROAD} fill="url(#introRoad)" />
              <AnimatedPath d={LANE} fill="none" stroke="#FFFFFF" strokeWidth={4.5} strokeDasharray="14 8"
                strokeDashoffset={v.lane.interpolate({ inputRange: [0, 1], outputRange: [44, 0] })} />
            </Svg>
          </Animated.View>
        </Animated.View>

        {/* Chữ G + vô lăng */}
        <Animated.View style={[layer, { opacity: v.core, transform: around(252, 210, k, box, [{ scale: v.core.interpolate({ inputRange: [0, 1], outputRange: [0.88, 1] }) }]) }]}>
          <Animated.View style={[layer, { transform: around(235, 255, k, box, [{ rotate: v.wheel.interpolate({ inputRange: [0, 0.62, 1], outputRange: ["-34deg", "5deg", "0deg"] }) }]) }]}>
            <Svg width={box} height={box} viewBox="0 0 500 500">
              <Circle cx={235} cy={255} r={30.5} fill="none" stroke={TEAL} strokeWidth={7} />
              <Path d={WHEEL} fill={TEAL} />
              <Circle cx={235} cy={255} r={5.8} fill="#FFFFFF" />
            </Svg>
          </Animated.View>
          <View style={layer}>
            <Svg width={box} height={box} viewBox="0 0 500 500">
              <Path d={G_PATH} fill={TEAL} />
            </Svg>
          </View>
        </Animated.View>

        {/* Ghim định vị */}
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
                <Stop offset="0" stopColor="#FB8A3C" />
                <Stop offset="1" stopColor="#EE6608" />
              </LinearGradient>
            </Defs>
            <Path d={PIN} fill="url(#introPin)" fillRule="evenodd" />
          </Svg>
        </Animated.View>

        {/* GoAn + khẩu hiệu */}
        <Animated.View style={{ position: "absolute", left: 0, width: box, top: 318 * k, alignItems: "center", opacity: v.title, transform: [{ translateY: v.title.interpolate({ inputRange: [0, 1], outputRange: [14 * k, 0] }) }] }}>
          <Text allowFontScaling={false} style={{ fontFamily: "Montserrat_800ExtraBold", fontSize: 82 * k, lineHeight: 92 * k, letterSpacing: -1.5 * k, color: TEAL }}>
            Go<Text style={{ color: ORANGE }}>An</Text>
          </Text>
        </Animated.View>
        <Animated.View style={{ position: "absolute", left: -40, width: box + 80, top: 408 * k, alignItems: "center", opacity: v.tag, transform: [{ translateY: v.tag.interpolate({ inputRange: [0, 1], outputRange: [8 * k, 0] }) }] }}>
          <Text allowFontScaling={false} numberOfLines={1} style={{ fontFamily: "Montserrat_700Bold", fontSize: 13 * k, lineHeight: 18 * k, letterSpacing: 2 * k, color: TEAL }}>
            <Text style={{ color: ORANGE }}>—  </Text>LÁI HỘ AN TOÀN - VỀ NHÀ AN TÂM<Text style={{ color: ORANGE }}>  —</Text>
          </Text>
        </Animated.View>
      </View>
    </Animated.View>
  );
}

// Nền trắng cố định để khớp màn chờ hệ thống (cả khi máy đang ở chế độ tối).
const s = StyleSheet.create({ wrap: { backgroundColor: "#FFFFFF", zIndex: 1000 } });
