/**
 * Màn mở app: ghim định vị của logo rơi xuống đúng chỗ trên chữ G, nảy nhẹ như vừa "tới nơi",
 * chữ GoAn hiện ra, rồi cả lớp mờ dần lộ ra app.
 *
 * Màn chờ hệ thống hiện sẵn chữ G không có ghim (splash-mark, rộng 96) ở giữa màn, nên khung
 * đầu tiên của lớp này trùng khít với nó — không có cú giật khi chuyển. Tổng khoảng 1,3 giây.
 * Máy bật Giảm chuyển động: ghim hiện tại chỗ, lớp mờ dần, không rơi không nảy.
 */
import { useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Easing, Image, StyleSheet, View } from "react-native";
import { LOGO_ASSETS } from "./logoAssets";

const W = 96;
const H = W * (576 / 535);

export function LogoIntro({ onDone }: { onDone?: () => void }) {
  const [gone, setGone] = useState(false);
  const drop = useRef(new Animated.Value(0)).current; // 0 → 1: ghim rơi
  const squash = useRef(new Animated.Value(1)).current; // nảy khi chạm
  const word = useRef(new Animated.Value(0)).current;
  const out = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    let alive = true;
    AccessibilityInfo.isReduceMotionEnabled().then((reduce) => {
      if (!alive) return;
      const finish = () => { setGone(true); onDone?.(); };
      if (reduce) {
        drop.setValue(1); word.setValue(1);
        Animated.timing(out, { toValue: 0, duration: 220, delay: 350, useNativeDriver: true }).start(finish);
        return;
      }
      Animated.sequence([
        Animated.delay(80),
        Animated.timing(drop, { toValue: 1, duration: 380, easing: Easing.in(Easing.quad), useNativeDriver: true }),
        Animated.parallel([
          Animated.sequence([
            Animated.timing(squash, { toValue: 0.86, duration: 90, easing: Easing.out(Easing.quad), useNativeDriver: true }),
            Animated.spring(squash, { toValue: 1, speed: 14, bounciness: 6, useNativeDriver: true }),
          ]),
          Animated.timing(word, { toValue: 1, duration: 360, delay: 60, easing: Easing.out(Easing.cubic), useNativeDriver: true }),
        ]),
        Animated.delay(260),
        Animated.timing(out, { toValue: 0, duration: 280, easing: Easing.in(Easing.quad), useNativeDriver: true }),
      ]).start(finish);
    });
    return () => { alive = false; };
  }, [drop, squash, word, out, onDone]);

  if (gone) return null;
  const pinY = drop.interpolate({ inputRange: [0, 1], outputRange: [-H * 0.55, 0] });
  // Nảy lấy điểm tựa ở mũi ghim: dịch xuống theo độ nén để mũi ghim đứng yên trên chữ G.
  const squashY = squash.interpolate({ inputRange: [0.86, 1], outputRange: [H * 0.035, 0] });
  return (
    <Animated.View pointerEvents="none" accessible={false} importantForAccessibility="no-hide-descendants" style={[StyleSheet.absoluteFill, s.wrap, { opacity: out }]}>
      <View style={{ width: W, height: H }}>
        <Image source={LOGO_ASSETS.base} resizeMode="contain" style={StyleSheet.absoluteFill} />
        <Animated.Image
          source={LOGO_ASSETS.pin}
          resizeMode="contain"
          style={[StyleSheet.absoluteFill, { opacity: drop.interpolate({ inputRange: [0, 0.25, 1], outputRange: [0, 1, 1] }), transform: [{ translateY: Animated.add(pinY, squashY) }, { scaleY: squash }] }]}
        />
      </View>
      <Animated.View style={{ position: "absolute", top: "50%", marginTop: H / 2 + 18, alignItems: "center", opacity: word, transform: [{ translateY: word.interpolate({ inputRange: [0, 1], outputRange: [8, 0] }) }] }}>
        <Image source={LOGO_ASSETS.wordmark} resizeMode="contain" style={{ width: 132, height: 132 * (192 / 680) }} />
      </Animated.View>
    </Animated.View>
  );
}

// Nền trắng cố định để khớp màn chờ hệ thống (cả khi máy đang ở chế độ tối).
const s = StyleSheet.create({ wrap: { backgroundColor: "#FFFFFF", alignItems: "center", justifyContent: "center", zIndex: 1000 } });
