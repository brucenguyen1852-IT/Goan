/**
 * Màn mở app: logo GoAn "vào số" — biểu tượng chữ G xoay như vô-lăng rồi dừng, chữ GoAn hiện
 * lên, vạch đường xanh chạy dưới chữ, rồi cả lớp mờ dần lộ ra app.
 *
 * Bắt đầu đúng vị trí, đúng cỡ biểu tượng của màn chờ hệ thống (splash-mark, rộng 96) nên không
 * có cú giật khi chuyển. Tổng ~1,5 giây; máy bật Giảm chuyển động thì chỉ mờ dần.
 */
import { useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Easing, Image, StyleSheet, View } from "react-native";
import { LOGO_ASSETS } from "./logoAssets";

const MARK = 96;

export function LogoIntro({ onDone }: { onDone?: () => void }) {
  const [gone, setGone] = useState(false);
  const turn = useRef(new Animated.Value(0)).current; // 0 → 1: xoay vô-lăng
  const lift = useRef(new Animated.Value(0)).current; // biểu tượng nhích lên nhường chỗ chữ
  const word = useRef(new Animated.Value(0)).current;
  const road = useRef(new Animated.Value(0)).current;
  const out = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    let alive = true;
    AccessibilityInfo.isReduceMotionEnabled().then((reduce) => {
      if (!alive) return;
      const finish = () => { setGone(true); onDone?.(); };
      if (reduce) {
        turn.setValue(1); lift.setValue(1); word.setValue(1); road.setValue(1);
        Animated.timing(out, { toValue: 0, duration: 250, delay: 300, useNativeDriver: true }).start(finish);
        return;
      }
      Animated.sequence([
        Animated.parallel([
          Animated.timing(turn, { toValue: 1, duration: 650, easing: Easing.bezier(0.2, 0.9, 0.2, 1.08), useNativeDriver: true }),
          Animated.timing(lift, { toValue: 1, duration: 500, delay: 250, easing: Easing.out(Easing.cubic), useNativeDriver: true }),
          Animated.timing(word, { toValue: 1, duration: 420, delay: 380, easing: Easing.out(Easing.cubic), useNativeDriver: true }),
          Animated.timing(road, { toValue: 1, duration: 520, delay: 600, easing: Easing.inOut(Easing.cubic), useNativeDriver: true }),
        ]),
        Animated.delay(180),
        Animated.timing(out, { toValue: 0, duration: 320, easing: Easing.in(Easing.quad), useNativeDriver: true }),
      ]).start(finish);
    });
    return () => { alive = false; };
  }, [turn, lift, word, road, out, onDone]);

  if (gone) return null;
  const rotate = turn.interpolate({ inputRange: [0, 1], outputRange: ["-150deg", "0deg"] });
  const scale = Animated.add(turn.interpolate({ inputRange: [0, 1], outputRange: [0.9, 1] }), out.interpolate({ inputRange: [0, 1], outputRange: [0.08, 0] }));
  return (
    <Animated.View pointerEvents="none" accessible={false} importantForAccessibility="no-hide-descendants" style={[StyleSheet.absoluteFill, s.wrap, { opacity: out }]}>
      <Animated.View style={{ alignItems: "center", transform: [{ translateY: lift.interpolate({ inputRange: [0, 1], outputRange: [0, -34] }) }, { scale }] }}>
        <Animated.Image source={LOGO_ASSETS.mark} resizeMode="contain" style={{ width: MARK, height: MARK * (576 / 535), transform: [{ rotate }] }} />
      </Animated.View>
      <Animated.View style={{ position: "absolute", top: "50%", marginTop: 40, alignItems: "center", opacity: word, transform: [{ translateY: word.interpolate({ inputRange: [0, 1], outputRange: [14, 0] }) }] }}>
        <Image source={LOGO_ASSETS.wordmark} resizeMode="contain" style={{ width: 150, height: 150 * (192 / 680) }} />
        <View style={{ width: 120, height: 4, marginTop: 10, borderRadius: 2, overflow: "hidden", backgroundColor: "#E8F5EB" }}>
          <Animated.View style={{ width: 120, height: 4, borderRadius: 2, backgroundColor: "#27A243", transform: [{ translateX: road.interpolate({ inputRange: [0, 1], outputRange: [-120, 0] }) }] }} />
        </View>
      </Animated.View>
    </Animated.View>
  );
}

// Nền trắng cố định để khớp màn chờ hệ thống (cả khi máy đang ở chế độ tối).
const s = StyleSheet.create({ wrap: { backgroundColor: "#FFFFFF", alignItems: "center", justifyContent: "center", zIndex: 1000 } });
