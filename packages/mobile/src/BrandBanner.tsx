/**
 * Thẻ thương hiệu: nền xanh đậm, bên phải là con đường qua đồi về nhà. Dùng cho lời mời quan trọng (hẹn giờ,
 * chuyến đang chạy, mã giới thiệu) — không dùng ảnh minh hoạ hay khối màu phẳng.
 */
import { type ReactNode } from "react";
import { Pressable, View, type StyleProp, type ViewStyle } from "react-native";
import { Hills } from "./Scenery";
import { color } from "./theme";
import { tap } from "./ui";



export function BrandBanner({ children, onPress, style, road = true, accessibilityLabel }: {
  children: ReactNode; onPress?: () => void; style?: StyleProp<ViewStyle>; road?: boolean; accessibilityLabel?: string;
}) {
  const body = (
    <View style={[{ borderRadius: 18, overflow: "hidden", backgroundColor: color.brand, padding: 18, minHeight: 112, justifyContent: "center" }, style]}>
      {road ? (
        <View pointerEvents="none" style={{ position: "absolute", right: 0, top: 0, bottom: 0, width: 166 }}>
          <Hills width={166} height="100%" />
        </View>
      ) : null}
      <View style={{ paddingRight: road ? 112 : 0, gap: 6 }}>{children}</View>
    </View>
  );
  if (!onPress) return body;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={accessibilityLabel} onPress={() => { tap(); onPress(); }} style={({ pressed }) => pressed && { opacity: 0.92 }}>
      {body}
    </Pressable>
  );
}
