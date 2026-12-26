/** Biểu tượng thời tiết sau nhiệt độ và lời nhắc theo trời, dùng ở đầu trang chủ hai app. */
import { useEffect, useRef } from "react";
import { AccessibilityInfo, Animated, Easing, Text, View } from "react-native";
import { Icon } from "./Icon";
import { spin } from "./RoadScene";
import { type Sky, useWeather, weatherCare, weatherIcon } from "./sky";
import { color, elevation, font } from "./theme";

/** Nhún nhẹ để mắt để ý tới; mặt trời thì xoay. Bật Giảm chuyển động thì đứng yên. */
export function WeatherIcon({ sky, size = 24 }: { sky: Sky; size?: number }) {
  const weather = useWeather((s) => s.weather);
  const name = weatherIcon(weather, sky.part);
  const v = useRef(new Animated.Value(0)).current;
  const turn = name === "sun";
  useEffect(() => {
    let loop: Animated.CompositeAnimation | null = null;
    let gone = false;
    AccessibilityInfo.isReduceMotionEnabled().then((still) => {
      if (still || gone || !name) return;
      v.setValue(0);
      const to = (toValue: number) => Animated.timing(v, { toValue, duration: 1300, easing: Easing.inOut(Easing.sin), useNativeDriver: true });
      loop = Animated.loop(turn ? spin(Animated.timing(v, { toValue: 1, duration: 16000, easing: Easing.linear, useNativeDriver: true })) : Animated.sequence([to(1), to(-1), to(0)]));
      loop.start();
    }).catch(() => undefined);
    return () => { gone = true; loop?.stop(); };
  }, [v, name, turn]);
  if (!name) return null;
  return (
    <Animated.View style={{ transform: [turn ? { rotate: v.interpolate({ inputRange: [0, 1], outputRange: ["0deg", "360deg"] }) } : { translateY: v.interpolate({ inputRange: [-1, 1], outputRange: [2, -2] }) }] }}>
      <Icon name={name} size={size} />
    </Animated.View>
  );
}

/** Lời nhắc trên nền trời của app khách. Nền mờ để chữ đọc được khi mây trôi qua phía sau. */
export function WeatherCare({ sky }: { sky: Sky }) {
  const text = weatherCare(useWeather((s) => s.weather), sky.part, "rider");
  if (!text) return null;
  return (
    <View style={{ alignSelf: "flex-start", maxWidth: "100%", borderRadius: 14, paddingHorizontal: 12, paddingVertical: 7, backgroundColor: sky.deep ? "rgba(8,30,33,0.55)" : "rgba(255,255,255,0.78)" }}>
      <Text style={{ fontFamily: font.medium, fontSize: 14, lineHeight: 19, color: sky.ink }}>{text}</Text>
    </View>
  );
}

/** Dải thời tiết trên bản đồ của app tài xế. */
export function WeatherStrip({ sky }: { sky: Sky }) {
  const weather = useWeather((s) => s.weather);
  const text = weatherCare(weather, sky.part, "driver");
  if (!text) return null;
  return (
    <View style={{ alignSelf: "flex-start", maxWidth: "100%", flexDirection: "row", alignItems: "center", gap: 9, borderRadius: 21, paddingLeft: 12, paddingRight: 15, paddingVertical: 8, backgroundColor: color.paper, ...elevation() }}>
      <Text style={{ fontFamily: font.bold, fontSize: 15, color: color.text }}>{weather?.temp_c}°</Text>
      <WeatherIcon sky={sky} size={24} />
      <Text style={{ flexShrink: 1, fontFamily: font.medium, fontSize: 13.5, lineHeight: 18, color: color.text }}>{text}</Text>
    </View>
  );
}
