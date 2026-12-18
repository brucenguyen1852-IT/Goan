import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Alert, Pressable, ScrollView, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { ActionTile, Backdrop, Button, DisplaySettings, Icon, Illo, IlloCard, Section, TAB_SPACE, closeRealtime, color, elevation, font, formatPhone, tap, type, useSession, type Trip, type User, tr } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

const initials = (name?: string | null) => (name ?? "").trim().split(/\s+/).slice(-2).map((w) => w[0]?.toUpperCase() ?? "").join("") || "G";

export default function Account() {
  const router = useRouter();
  const { vehicle, emergency, home, work } = useRider();
  const [me, setMe] = useState<User | null>(null);
  const [trips, setTrips] = useState<Trip[]>([]);
  useFocusEffect(useCallback(() => {
    api.get<User>("/users/me").then(setMe).catch(() => undefined);
    api.get<Trip[]>("/trips").then(setTrips).catch(() => undefined);
  }, []));

  const done = trips.filter((t) => t.status === "completed" || t.status === "rated");
  const km = Math.round(done.reduce((a, t) => a + Number(t.distance_km ?? 0), 0));

  async function logout() {
    const { refreshToken, clear } = useSession.getState();
    await api.post("/auth/logout", { refresh_token: refreshToken }).catch(() => undefined);
    closeRealtime();
    await clear();
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.canvas }} edges={["top"]}>
      <Backdrop height={420} />
      <ScrollView contentContainerStyle={{ paddingHorizontal: 16, paddingTop: 16, gap: 16, paddingBottom: TAB_SPACE }}>
        <Pressable accessibilityRole="button" onPress={() => router.push("/vehicle")} style={{ flexDirection: "row", alignItems: "center", gap: 16 }}>
          <View style={{ width: 72, height: 72, borderRadius: 36, backgroundColor: color.brand, alignItems: "center", justifyContent: "center", borderWidth: 3, borderColor: color.paper, ...elevation() }}>
            <Text style={{ fontFamily: font.bold, fontSize: 26, letterSpacing: -0.5, color: "#FFFFFF" }}>{initials(me?.full_name)}</Text>
          </View>
          <View style={{ flex: 1, gap: 4 }}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
              <Text numberOfLines={1} style={{ flexShrink: 1, fontFamily: font.bold, fontSize: 24, letterSpacing: -0.5, color: color.text }}>{me?.full_name || tr("Tài khoản")}</Text>
              <Icon name="chevron-right" size={20} color={color.muted} />
            </View>
            <Text style={[type.caption, { fontSize: 15 }]}>{me ? formatPhone(me.phone) : " "}</Text>
          </View>
        </Pressable>
        <View style={{ alignSelf: "flex-start", flexDirection: "row", alignItems: "center", gap: 6, backgroundColor: color.paper, borderRadius: 18, paddingLeft: 6, paddingRight: 14, paddingVertical: 5, ...elevation() }}>
          <Illo name="shield" size={24} />
          <Text style={{ fontFamily: font.semibold, fontSize: 14, color: color.text }}>{done.length >= 10 ? tr("Thành viên thân thiết") : tr("Thành viên GoAn")}</Text>
        </View>

        <View style={{ backgroundColor: color.paper, borderRadius: 26, padding: 20, gap: 14, overflow: "hidden", ...elevation() }}>
          <View style={{ flexDirection: "row", alignItems: "center" }}>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={[type.caption, { fontSize: 14.5 }]}>{tr("Bạn đã về nhà an toàn")}</Text>
              <Text style={{ fontFamily: font.bold, fontSize: 46, lineHeight: 52, letterSpacing: -1.5, color: color.ink }}>{done.length}<Text style={{ fontFamily: font.semibold, fontSize: 18, letterSpacing: 0, color: color.greenDeep }}>  {tr("chuyến")}</Text></Text>
              <Text style={[type.body, { color: color.muted }]}>{km > 0 ? tr("{0} km tài xế GoAn đã lái thay bạn", km) : tr("Chuyến đầu tiên sẽ được ghi ở đây")}</Text>
            </View>
            <Illo name="medal" size={96} />
          </View>
          <Button title={tr("Xem hoạt động")} onPress={() => router.push("/(tabs)/trips")} />
        </View>

        <View style={{ flexDirection: "row", gap: 12 }}>
          <IlloCard title={tr("Xe của tôi")} subtitle={vehicle ? `${vehicle.model}\n${vehicle.plate}` : tr("Thêm xe để tài xế nhận đúng xe")} illo="car" onPress={() => router.push("/vehicle")} />
          <IlloCard title={tr("Địa chỉ quen")} subtitle={[home && tr("Nhà"), work && tr("Công ty")].filter(Boolean).join(", ") || tr("Về nhà một chạm")} illo="home" onPress={() => router.push({ pathname: "/search", params: { k: home ? "work" : "home" } })} />
        </View>

        <Text accessibilityRole="header" style={[type.title, { fontSize: 20, marginTop: 4 }]}>{tr("Tác vụ")}</Text>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 12 }}>
          <ActionTile title={tr("Thanh toán")} illo="card" onPress={() => Alert.alert(tr("Thanh toán"), tr("Trả tài xế bằng tiền mặt hoặc chuyển khoản khi tới nơi. Chỉ trả đúng số tiền hiện trên app."))} />
          <ActionTile title={tr("Mã khuyến mãi")} illo="ticket" onPress={() => router.push("/promotions")} />
          <ActionTile title={tr("Trung tâm hỗ trợ")} illo="headset" onPress={() => router.push("/(tabs)/support")} />
          <ActionTile title={tr("Giới thiệu bạn bè")} illo="gift" onPress={() => router.push("/referral")} />
          <ActionTile title={emergency ? tr("Liên hệ khẩn cấp") : tr("Thêm liên hệ khẩn cấp")} illo="shield" onPress={() => router.push("/vehicle")} />
          <ActionTile title={tr("Đặt hộ người thân")} illo="people" onPress={() => { tap(); useRider.getState().setDraft({ forOther: true, scheduledAt: null }); router.push("/search"); }} />
        </View>

        <Section title={tr("Cài đặt")}>
          <DisplaySettings />
        </Section>
        <Button variant="danger" title={tr("Đăng xuất")} onPress={logout} />
        <Text style={[type.caption, { textAlign: "center" }]}>{tr("GoAn — Lái hộ an toàn, về nhà an tâm. Phiên bản 0.1.0")}</Text>
      </ScrollView>
    </SafeAreaView>
  );
}
