import React from "react";
import { Text, View } from "react-native";
import { tr } from "./i18n";
import { color, font } from "./theme";
import { Button } from "./ui";

/**
 * Hiện khi một màn hình bị lỗi lúc vẽ. Không có nó thì cả app trắng trang, đúng lúc đang chạy xe
 * hoặc đang chờ tài xế, và người dùng chỉ còn cách tắt hẳn app.
 */
export function CrashScreen({ retry }: { retry: () => void }) {
  return (
    <View style={{ flex: 1, backgroundColor: color.paper, justifyContent: "center", padding: 24, gap: 12 }}>
      <Text accessibilityRole="header" style={{ fontFamily: font.bold, fontSize: 22, color: color.text }}>{tr("Màn hình này vừa gặp lỗi")}</Text>
      <Text style={{ fontFamily: font.medium, fontSize: 16, lineHeight: 23, color: color.muted }}>
        {tr("Chuyến đi và tin nhắn vẫn được lưu trên máy chủ. Bấm mở lại để tiếp tục.")}
      </Text>
      <Button title={tr("Mở lại")} onPress={retry} />
    </View>
  );
}
