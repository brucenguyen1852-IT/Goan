/**
 * Màn mở app: biểu tượng GoAn đứng yên đúng chỗ màn chờ hệ thống (không giật), một vòng sóng
 * xanh nhạt lan ra từ ghim định vị — "đã tìm thấy bạn" — rồi biểu tượng lùi sang trái nhường chỗ
 * cho chữ GoAn trượt ra từ phía sau, giữ một nhịp, cả lớp tan nhẹ vào app.
 *
 * Khoảng 1,5 giây, không nảy, không xoay. Máy bật Giảm chuyển động: hiện chữ ngay, chỉ mờ dần.
 */
import { useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Easing, Image, StyleSheet, View } from "react-native";
import { LOGO_ASSETS } from "./logoAssets";

const W = 96; // trùng imageWidth của màn chờ hệ thống
const H = W * (576 / 535);
const MARK_END = 64; // biểu tượng thu lại khi đứng cạnh chữ
const WORD_W = 148;
const WORD_H = WORD_W * (192 / 680);
const GAP = 14;
const LOCK = MARK_END + GAP + WORD_W;
const MARK_X = -LOCK / 2 + MARK_END / 2; // tâm biểu tượng khi ghép với chữ (so với tâm màn hình)
const WORD_X = -LOCK / 2 + MARK_END + GAP + WORD_W / 2;
// Mũi ghim nằm ở khoảng 50% ngang, 13% dọc của ảnh biểu tượng.
const PIN_Y = -H / 2 + H * 0.16;

export function LogoIntro({ onDone }: { onDone?: () => void }) {
  const [gone, setGone] = useState(false);
  const ring = useRef(new Animated.Value(0)).current;
  const slide = useRef(new Animated.Value(0)).current;
  const out = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    let alive = true;
    AccessibilityInfo.isReduceMotionEnabled().then((reduce) => {
      if (!alive) return;
      const finish = () => { setGone(true); onDone?.(); };
      if (reduce) {
        slide.setValue(1);
        Animated.timing(out, { toValue: 0, duration: 240, delay: 500, useNativeDriver: true }).start(finish);
        return;
      }
      Animated.sequence([
        Animated.delay(60),
        Animated.parallel([
          Animated.timing(ring, { toValue: 1, duration: 760, easing: Easing.out(Easing.cubic), useNativeDriver: true }),
          Animated.timing(slide, { toValue: 1, duration: 620, delay: 300, easing: Easing.bezier(0.22, 1, 0.36, 1), useNativeDriver: true }),
        ]),
        Animated.delay(340),
        Animated.timing(out, { toValue: 0, duration: 300, easing: Easing.inOut(Easing.quad), useNativeDriver: true }),
      ]).start(finish);
    });
    return () => { alive = false; };
  }, [ring, slide, out, onDone]);

  if (gone) return null;
  const markScale = slide.interpolate({ inputRange: [0, 1], outputRange: [1, MARK_END / W] });
  const markX = slide.interpolate({ inputRange: [0, 1], outputRange: [0, MARK_X] });
  return (
    <Animated.View pointerEvents="none" accessible={false} importantForAccessibility="no-hide-descendants"
      style={[StyleSheet.absoluteFill, s.wrap, { opacity: out, transform: [{ scale: out.interpolate({ inputRange: [0, 1], outputRange: [1.04, 1] }) }] }]}>
      {/* Điểm neo 0×0 đúng tâm màn hình; mọi lớp đặt tuyệt đối quanh nó (giống nhau trên iOS, Android, web). */}
      <View style={{ width: 0, height: 0 }}>
        {/* Chữ nằm dưới biểu tượng, trượt ra từ phía sau nó. */}
        <Animated.View style={{ position: "absolute", left: -WORD_W / 2, top: -WORD_H / 2, width: WORD_W, height: WORD_H, opacity: slide.interpolate({ inputRange: [0, 0.35, 1], outputRange: [0, 0, 1] }), transform: [{ translateX: slide.interpolate({ inputRange: [0, 1], outputRange: [WORD_X - 36, WORD_X] }) }] }}>
          <Image source={LOGO_ASSETS.wordmark} resizeMode="contain" style={{ width: WORD_W, height: WORD_H }} />
        </Animated.View>
        <Animated.View style={{ position: "absolute", left: -W / 2, top: -H / 2, width: W, height: H, transform: [{ translateX: markX }, { scale: markScale }] }}>
          <View style={{ position: "absolute", left: W * 0.09, top: 6, width: W * 0.82, height: H - 6, borderRadius: W / 2, backgroundColor: "#FFFFFF" }} />
          <Animated.View style={{ position: "absolute", left: W / 2 - 40, top: H / 2 + PIN_Y - 40, width: 80, height: 80, borderRadius: 40, borderWidth: 2, borderColor: "#1C8A44",
            opacity: ring.interpolate({ inputRange: [0, 0.15, 1], outputRange: [0, 0.35, 0] }), transform: [{ scale: ring.interpolate({ inputRange: [0, 1], outputRange: [0.2, 1.9] }) }] }} />
          <Image source={LOGO_ASSETS.mark} resizeMode="contain" style={{ width: W, height: H }} />
        </Animated.View>
      </View>
    </Animated.View>
  );
}

// Nền trắng cố định để khớp màn chờ hệ thống (cả khi máy đang ở chế độ tối).
const s = StyleSheet.create({ wrap: { backgroundColor: "#FFFFFF", alignItems: "center", justifyContent: "center", zIndex: 1000 } });
