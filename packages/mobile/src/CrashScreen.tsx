import React from "react";
import { Text, View } from "react-native";
import { tr } from "./i18n";
import { color, font } from "./theme";
import { Button } from "./ui";

export function CrashScreen({ retry }: { retry: () => void }) {
  return (
    <View style={{ flex: 1, backgroundColor: color.paper, justifyContent: "center", padding: 24, gap: 12 }}>
      <Text accessibilityRole="header" style={{ fontFamily: font.bold, fontSize: 20, color: color.text }}>{tr("Màn hình này vừa gặp lỗi")}</Text>
      <Text style={{ fontFamily: font.medium, fontSize: 17, lineHeight: 23, color: color.muted }}>
        {tr("Chuyến đi và tin nhắn vẫn được lưu trên máy chủ. Bấm mở lại để tiếp tục.")}
      </Text>
      <Button title={tr("Mở lại")} onPress={retry} />
    </View>
  );
}
