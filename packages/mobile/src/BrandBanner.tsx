/**
 * Thẻ thương hiệu: nền navy phẳng, bên phải là con đường xanh phối cảnh có vạch kẻ nét đứt như logo. Dùng cho lời mời quan trọng (hẹn giờ,
 * chuyến đang chạy, mã giới thiệu) — không dùng ảnh minh hoạ hay khối màu phẳng.
 */
import { type ReactNode } from "react";
import { Pressable, View, type StyleProp, type ViewStyle } from "react-native";
import Svg, { Path, Rect } from "react-native-svg";
import { tap } from "./ui";

export function BrandBanner({ children, onPress, style, road = true, accessibilityLabel }: {
  children: ReactNode; onPress?: () => void; style?: StyleProp<ViewStyle>; road?: boolean; accessibilityLabel?: string;
}) {
  const body = (
    <View style={[{ borderRadius: 18, overflow: "hidden", padding: 18, minHeight: 112, justifyContent: "center" }, style]}>
      <Svg style={{ position: "absolute", left: 0, top: 0, right: 0, bottom: 0 } as never} width="100%" height="100%" preserveAspectRatio="none" viewBox="0 0 360 140">
        <Rect width="360" height="140" fill="#13386B" />
        {road ? (
          <>
            <Path d="M292 0h22l46 140H252z" fill="#1C8A44" />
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
