import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Alert, Text } from "react-native";
import { DisplaySettings, MemberCard, MenuRow, Screen, Section, closeRealtime, type, useSession, type Trip, type User, tr, WeatherCredit } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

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
  const places = [home && tr("Nhà"), work && tr("Công ty")].filter(Boolean).join(", ");

  async function logout() {
    const { refreshToken, clear } = useSession.getState();
    await api.post("/auth/logout", { refresh_token: refreshToken }).catch(() => undefined);
    closeRealtime();
    await clear();
  }

  return (
    <Screen tabs>
      <Text accessibilityRole="header" style={[type.display, { fontSize: 30, lineHeight: 36 }]}>{tr("Tài khoản")}</Text>
      <MemberCard
        name={me?.full_name || tr("Khách GoAn")}
        phone={me?.phone}
        tier={done.length >= 10 ? tr("Thân thiết") : tr("Thành viên")}
        stats={[[tr("Chuyến đã đi"), String(done.length)], [tr("Quãng đường"), `${km} km`]]}
      />

      <Section title={tr("Xe và địa chỉ")}>
        <MenuRow icon="car" title={tr("Xe của tôi")} subtitle={vehicle ? `${vehicle.model} · ${vehicle.plate}` : tr("Thêm xe để tài xế nhận đúng xe")} onPress={() => router.push("/vehicle")} />
        <MenuRow icon="home" title={tr("Địa chỉ quen")} subtitle={places || tr("Lưu nhà, công ty để đặt một chạm")} onPress={() => router.push({ pathname: "/search", params: { k: home ? "work" : "home" } })} />
        <MenuRow icon="phone" title={tr("Liên hệ khẩn cấp")} subtitle={emergency ? `${emergency.name} · ${emergency.phone}` : tr("Người được báo khi bạn bấm SOS")} onPress={() => router.push("/vehicle")} last />
      </Section>

      <Section title={tr("Thanh toán và ưu đãi")}>
        <MenuRow icon="credit-card" title={tr("Thanh toán")} subtitle={tr("Tiền mặt hoặc chuyển khoản")} onPress={() => Alert.alert(tr("Thanh toán"), tr("Trả tài xế bằng tiền mặt hoặc chuyển khoản khi tới nơi. Chỉ trả đúng số tiền hiện trên app."))} />
        <MenuRow icon="ticket" title={tr("Mã khuyến mãi")} onPress={() => router.push("/promotions")} />
        <MenuRow icon="gift" title={tr("Giới thiệu bạn bè")} onPress={() => router.push("/referral")} last />
      </Section>

      <Section title={tr("Hỗ trợ")}>
        <MenuRow icon="message-circle" title={tr("Nhắn CSKH")} subtitle={tr("Mở 24/7, phản hồi trong khoảng 5 phút")} onPress={() => router.push("/chat/support")} />
        <MenuRow icon="headset" title={tr("Trung tâm hỗ trợ")} subtitle={tr("Khiếu nại và yêu cầu đã gửi")} onPress={() => router.push("/(tabs)/support")} last />
      </Section>

      <Section title={tr("Cài đặt")}>
        <DisplaySettings />
      </Section>

      <Section>
        <MenuRow icon="log-out" title={tr("Đăng xuất")} danger onPress={logout} last />
      </Section>
      <Text style={[type.caption, { textAlign: "center" }]}>{tr("GoAn — Lái hộ an toàn, về nhà an tâm. Phiên bản 0.1.0")}</Text>
      <WeatherCredit />
    </Screen>
  );
}
