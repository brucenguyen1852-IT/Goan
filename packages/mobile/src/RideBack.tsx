/**
 * Mở app gọi xe của hãng khác: tài xế cần xe về sau cuốc, khách cần taxi khi chưa có tài xế.
 * Chỉ mở app hoặc trang cửa hàng ứng dụng, không gửi dữ liệu chuyến nào sang.
 */
import { Linking, Platform, Pressable, Text, View } from "react-native";
import { tr } from "./i18n";
import { color, font, type } from "./theme";
import { SheetCard } from "./TripKit";
import { tap } from "./ui";

const APPS = [
  { name: "Grab", scheme: "grab://open", ios: "https://apps.apple.com/vn/app/id647268330", android: "https://play.google.com/store/apps/details?id=com.grabtaxi.passenger" },
  { name: "Xanh SM", scheme: null, ios: "https://apps.apple.com/vn/app/id6446425595", android: "https://play.google.com/store/apps/details?id=com.gsm.customer" },
];

function open(a: (typeof APPS)[number]) {
  tap();
  const store = Platform.OS === "ios" ? a.ios : a.android;
  if (!a.scheme || Platform.OS === "web") return void Linking.openURL(store).catch(() => undefined);
  Linking.openURL(a.scheme).catch(() => Linking.openURL(store).catch(() => undefined));
}

export function RideBack({ title, note }: { title: string; note: string }) {
  return (
    <SheetCard>
      <View style={{ gap: 2 }}>
        <Text style={type.bodyStrong}>{title}</Text>
        <Text style={type.caption}>{note}</Text>
      </View>
      <View style={{ flexDirection: "row", gap: 8 }}>
        {APPS.map((a) => (
          <Pressable key={a.name} accessibilityRole="button" accessibilityLabel={tr("Mở {0}", a.name)} onPress={() => open(a)}
            style={({ pressed }) => ({ flex: 1, minHeight: 46, borderRadius: 16, borderWidth: 1, borderColor: color.border, alignItems: "center", justifyContent: "center", opacity: pressed ? 0.7 : 1 })}>
            <Text style={{ fontFamily: font.semibold, fontSize: 15, color: color.text }}>{tr("Mở {0}", a.name)}</Text>
          </Pressable>
        ))}
      </View>
    </SheetCard>
  );
}
