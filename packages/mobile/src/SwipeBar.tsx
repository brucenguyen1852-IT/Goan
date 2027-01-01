import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Animated, PanResponder, StyleSheet, View } from "react-native";
import { Icon } from "./Icon";
import { color, font } from "./theme";
import { tap } from "./ui";

const H = 58;
const PAD = 4;
const KNOB = H - PAD * 2;

export function SwipeBar({ title, onDone, loading }: { title: string; onDone: () => void; loading?: boolean }) {
  const [width, setWidth] = useState(0);
  const x = useRef(new Animated.Value(0)).current;
  const live = useRef({ end: 0, loading, onDone });
  const end = Math.max(0, width - KNOB - PAD * 2);
  live.current = { end, loading, onDone };
  const back = () => Animated.spring(x, { toValue: 0, bounciness: 4, useNativeDriver: false }).start();

  const pan = useRef(PanResponder.create({
    onStartShouldSetPanResponder: () => !live.current.loading,
    onMoveShouldSetPanResponder: () => !live.current.loading,
    onPanResponderTerminationRequest: () => false,
    onPanResponderMove: (_, g) => x.setValue(Math.min(Math.max(0, g.dx), live.current.end)),
    onPanResponderRelease: (_, g) => {
      const far = g.dx / (live.current.end || Infinity);
      if (far < 0.6 && !(far > 0.25 && g.vx > 0.4)) return back();
      Animated.timing(x, { toValue: live.current.end, duration: 120, useNativeDriver: false }).start();
      tap("success");
      live.current.onDone();
    },
    onPanResponderTerminate: back,
  })).current;

  const was = useRef(loading);
  useEffect(() => {
    if (was.current && !loading) back();
    was.current = loading;
  }, [loading]);

  return (
    <View {...pan.panHandlers} accessible accessibilityRole="button" accessibilityLabel={title} accessibilityState={{ busy: !!loading }}
      accessibilityActions={[{ name: "activate" }]} onAccessibilityAction={() => { if (!loading) onDone(); }}
      onLayout={(e) => setWidth(e.nativeEvent.layout.width)}
      style={{ height: H, borderRadius: H / 2, backgroundColor: color.primarySoft, justifyContent: "center", overflow: "hidden", ...({ touchAction: "none", cursor: "grab" } as object) }}>
      <Animated.View pointerEvents="none" style={[StyleSheet.absoluteFill, { right: undefined, width: Animated.add(x, KNOB + PAD * 2), borderRadius: H / 2, backgroundColor: color.primary }]} />
      <Animated.Text numberOfLines={2} style={{ textAlign: "center", lineHeight: 22, paddingLeft: KNOB + 12, paddingRight: 16, fontFamily: font.semibold, fontSize: 17, color: color.text, opacity: end ? x.interpolate({ inputRange: [0, end * 0.6], outputRange: [1, 0], extrapolate: "clamp" }) : 1 }}>{title}</Animated.Text>
      <Animated.View pointerEvents="none" testID="swipe-knob" style={[{ position: "absolute", left: PAD, width: KNOB, height: KNOB, borderRadius: KNOB / 2, alignItems: "center", justifyContent: "center", backgroundColor: color.paper, transform: [{ translateX: x }] }]}>
        {loading ? <ActivityIndicator color={color.text} /> : <Icon name="chevron-right" size={24} color={color.text} />}
      </Animated.View>
    </View>
  );
}
