import { type ReactNode } from "react";
import { Image, Pressable, View, type StyleProp, type ViewStyle } from "react-native";
import Svg, { Defs, LinearGradient, Rect, Stop } from "react-native-svg";
import { DRAGON_NIGHT } from "./RoadScene";
import { color } from "./theme";
import { tap } from "./ui";

const FILL = { position: "absolute", left: 0, right: 0, top: 0, bottom: 0 } as const;
const NIGHT = "#0F2F52";

export function BrandBanner({ children, onPress, style, road = true, slim, accessibilityLabel }: {
  children: ReactNode; onPress?: () => void; style?: StyleProp<ViewStyle>; road?: boolean; slim?: boolean; accessibilityLabel?: string;
}) {
  const body = (
    <View style={[{ borderRadius: 18, overflow: "hidden", backgroundColor: road ? NIGHT : color.brand, padding: slim ? 12 : 18, paddingHorizontal: slim ? 16 : 18, minHeight: slim ? 64 : 112, justifyContent: "center" }, style]}>
      {road ? (
        <View pointerEvents="none" style={FILL}>
          <Image source={DRAGON_NIGHT} fadeDuration={0} resizeMode="stretch" style={{ position: "absolute", right: -8, bottom: 0, width: slim ? 189 : 384, height: slim ? 64 : 130 }} />
          <Svg width="100%" height="100%" style={FILL}>
            <Defs><LinearGradient id="banner" x1="0" y1="0" x2="1" y2="0"><Stop offset={slim ? 0.76 : 0.6} stopColor={NIGHT} stopOpacity={1} /><Stop offset={slim ? 0.86 : 0.74} stopColor={NIGHT} stopOpacity={0} /></LinearGradient></Defs>
            <Rect x={0} y={0} width="100%" height="100%" fill="url(#banner)" />
          </Svg>
        </View>
      ) : null}
      <View style={{ paddingRight: road ? (slim ? 58 : 128) : 0, gap: slim ? 1 : 6 }}>{children}</View>
    </View>
  );
  if (!onPress) return body;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={accessibilityLabel} onPress={() => { tap(); onPress(); }} style={({ pressed }) => pressed && { opacity: 0.92 }}>
      {body}
    </Pressable>
  );
}
