import { Feather } from "@expo/vector-icons";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { View } from "react-native";
import { Button, H1, P, Plate, Row, Screen, closeRealtime, formatPhone, useSession, type User } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

export default function Account() {
  const router = useRouter();
  const { vehicle, emergency } = useRider();
  const [me, setMe] = useState<User | null>(null);
  useFocusEffect(useCallback(() => {
    api.get<User>("/users/me").then(setMe).catch(() => undefined);
  }, []));
  async function logout() {
    const { refreshToken, clear } = useSession.getState();
    await api.post("/auth/logout", { refresh_token: refreshToken }).catch(() => undefined);
    closeRealtime();
    await clear();
  }
  return (
    <Screen>
      <H1>{me?.full_name || "Tài khoản"}</H1>
      <P muted>{me ? formatPhone(me.phone) : ""}</P>
      <View>
        <Row title={vehicle ? vehicle.model : "Thêm xe của bạn"} subtitle={vehicle ? (vehicle.gearbox === "auto" ? "Số tự động" : "Số sàn") : "Tài xế cần biết xe để lái đúng xe"} icon={<Feather name="truck" size={20} />} right={vehicle ? <Plate value={vehicle.plate} /> : null} onPress={() => router.push("/vehicle")} />
        <Row title="Người liên hệ khẩn cấp" subtitle={emergency ? `${emergency.name}, ${formatPhone(emergency.phone)}` : "Chưa thiết lập"} icon={<Feather name="shield" size={20} />} onPress={() => router.push("/vehicle")} />
        <Row title="Thanh toán" subtitle="Thẻ và ví liên kết qua cổng thanh toán. GoAn không nhận tiền mặt." icon={<Feather name="credit-card" size={20} />} last />
      </View>
      <Button variant="danger" title="Đăng xuất" onPress={logout} />
    </Screen>
  );
}
