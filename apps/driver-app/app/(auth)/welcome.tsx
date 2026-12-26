import { Link, useRouter } from "expo-router";
import { Image, Pressable, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { GmailButton, LangButton, SceneCard, LOGO, color, font, tr, scheme, useEmailLogin } from "@goan/mobile";
import { api } from "@/api";

export default function Welcome() {
  const router = useRouter();
  const gmail = useEmailLogin(api);
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.paper, padding: 24, justifyContent: "space-between" }}>
      <LangButton />
      <View style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: 28 }}>
        <View><Image source={scheme() === "dark" ? LOGO.fullDark : LOGO.full} accessibilityLabel={tr("GoAn — Lái hộ an toàn, về nhà an tâm")} resizeMode="contain" style={{ width: 200, height: 211 }} /></View>
        <View style={{ backgroundColor: color.primarySoft, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 6 }}>
          <Text style={{ color: color.primaryDeep, fontFamily: font.semibold, fontSize: 15 }}>{tr("Ứng dụng dành cho tài xế")}</Text>
        </View>
      </View>
      <SceneCard />
      <View style={{ gap: 14, marginTop: 22 }}>
        <Text style={{ color: color.ink, fontFamily: font.semibold, fontSize: 20, lineHeight: 27, textAlign: "center", marginBottom: 6 }}>
          {tr("Lái hộ gần nhà, nhận tiền rõ ràng từng chuyến.")}
        </Text>
        <Link href="/(auth)/phone" asChild>
          <Pressable accessibilityRole="button" style={{ minHeight: 56, borderRadius: 16, borderWidth: 2, borderColor: color.outline, backgroundColor: color.primary, alignItems: "center", justifyContent: "center" }}>
            <Text style={{ fontFamily: font.semibold, fontSize: 18, color: color.onPrimary }}>{tr("Tiếp tục bằng số điện thoại")}</Text>
          </Pressable>
        </Link>
        {gmail ? <GmailButton onPress={() => router.push("/(auth)/email")} /> : null}
        <Text style={{ color: color.muted, fontFamily: font.regular, fontSize: 13.5, textAlign: "center" }}>
          {tr("Khi tiếp tục, bạn đồng ý với Điều khoản sử dụng và Chính sách quyền riêng tư của GoAn.")}
        </Text>
      </View>
    </SafeAreaView>
  );
}
