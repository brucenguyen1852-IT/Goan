/**
 * Thẻ thương hiệu: nền chuyển từ navy sang xanh lá đúng như chữ G nối vào con đường trong logo,
 * góc phải là đoạn đường phối cảnh có vạch kẻ nét đứt. Dùng cho lời mời quan trọng (hẹn giờ,
 * chuyến đang chạy, mã giới thiệu) — không dùng ảnh minh hoạ hay khối màu phẳng.
 */
import { useId, type ReactNode } from "react";
import { Pressable, View, type StyleProp, type ViewStyle } from "react-native";
import Svg, { Defs, LinearGradient, Path, Rect, Stop } from "react-native-svg";
import { tap } from "./ui";

export function BrandBanner({ children, onPress, style, road = true, accessibilityLabel }: {
  children: ReactNode; onPress?: () => void; style?: StyleProp<ViewStyle>; road?: boolean; accessibilityLabel?: string;
}) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, "");
  const body = (
    <View style={[{ borderRadius: 18, overflow: "hidden", padding: 18, minHeight: 112, justifyContent: "center" }, style]}>
      <Svg style={{ position: "absolute", left: 0, top: 0, right: 0, bottom: 0 } as never} width="100%" height="100%" preserveAspectRatio="none" viewBox="0 0 360 140">
        <Defs>
          <LinearGradient id={`b${id}`} x1="0" y1="0" x2="360" y2="140" gradientUnits="userSpaceOnUse">
            <Stop offset="0.45" stopColor="#13386B" />
            <Stop offset="1" stopColor="#1A5A3F" />
          </LinearGradient>
          <LinearGradient id={`r${id}`} x1="300" y1="0" x2="300" y2="140" gradientUnits="userSpaceOnUse">
            <Stop offset="0" stopColor="#1F8B45" stopOpacity="0.12" />
            <Stop offset="1" stopColor="#1F8B45" stopOpacity="0.75" />
          </LinearGradient>
        </Defs>
        <Rect width="360" height="140" fill={`url(#b${id})`} />
        {road ? (
          <>
            <Path d="M292 0h22l46 140H252z" fill={`url(#r${id})`} />
            <Path d="M304 6v128" stroke="#FFFFFF" strokeOpacity="0.85" strokeWidth="3" strokeDasharray="10 12" strokeLinecap="round" />
          </>
        ) : null}
      </Svg>
      <View style={{ paddingRight: road ? 76 : 0, gap: 6 }}>{children}</View>
    </View>
  );
  if (!onPress) return body;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={accessibilityLabel} onPress={() => { tap(); onPress(); }} style={({ pressed }) => pressed && { opacity: 0.92 }}>
      {body}
    </Pressable>
  );
}
