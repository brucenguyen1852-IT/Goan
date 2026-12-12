import { Link } from "expo-router";
import { Pressable, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { color, font } from "@goan/mobile";

export default function Welcome() {
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.ink, padding: 24, justifyContent: "space-between" }}>
      <View style={{ marginTop: 48, gap: 22 }}>
        <Text style={{ color: color.paper, fontFamily: font.bold, fontSize: 64, letterSpacing: -2.5 }}>GoAn{"\n"}Driver</Text>
        <Text style={{ color: color.paper, fontFamily: font.semibold, fontSize: 24, lineHeight: 30, maxWidth: 310 }}>
          Lái hộ gần nhà, nhận tiền rõ ràng từng chuyến.
        </Text>
      </View>
      <View style={{ gap: 14 }}>
        <Link href="/(auth)/phone" asChild>
          <Pressable accessibilityRole="button" style={{ minHeight: 56, borderRadius: 8, backgroundColor: color.paper, alignItems: "center", justifyContent: "center" }}>
            <Text style={{ fontFamily: font.semibold, fontSize: 18 }}>Tiếp tục bằng số điện thoại</Text>
          </Pressable>
        </Link>
        <Text style={{ color: "#A6A6A6", fontFamily: font.regular, fontSize: 13.5 }}>
          Khi tiếp tục, bạn đồng ý với Điều khoản sử dụng và Chính sách quyền riêng tư của GoAn.
        </Text>
      </View>
    </SafeAreaView>
  );
}
