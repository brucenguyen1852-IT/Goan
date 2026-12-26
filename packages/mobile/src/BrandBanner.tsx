/**
 * Thẻ thương hiệu: nền navy phẳng, bên phải là con đường xanh phối cảnh có vạch kẻ nét đứt như logo. Dùng cho lời mời quan trọng (hẹn giờ,
 * chuyến đang chạy, mã giới thiệu) — không dùng ảnh minh hoạ hay khối màu phẳng.
 */
import { type ReactNode } from "react";
import { Pressable, StyleSheet, View, type StyleProp, type ViewStyle } from "react-native";
import Svg, { Path } from "react-native-svg";
import { tap } from "./ui";

const NAVY = "#13386B";

export function BrandBanner({ children, onPress, style, road = true, accessibilityLabel }: {
  children: ReactNode; onPress?: () => void; style?: StyleProp<ViewStyle>; road?: boolean; accessibilityLabel?: string;
}) {
  const body = (
    <View style={[{ borderRadius: 18, overflow: "hidden", backgroundColor: NAVY, padding: 18, minHeight: 112, justifyContent: "center" }, style]}>
      {/* Hình nằm trong một View phủ kín: trên iPhone, "100%" của Svg đặt thẳng vào đây bị trừ mất lề trong của thẻ. */}
      {road ? (
        <View pointerEvents="none" style={StyleSheet.absoluteFill}>
          <Svg width="100%" height="100%" preserveAspectRatio="none" viewBox="0 0 360 140">
            <Path d="M292 0h22l46 140H252z" fill="#1C8A44" />
            <Path d="M304 6v128" stroke="#FFFFFF" strokeOpacity="0.85" strokeWidth="3" strokeDasharray="10 12" strokeLinecap="round" />
          </Svg>
        </View>
      ) : null}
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
