import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { View } from "react-native";
import { Button, H1, P, Plate, Row, Screen, closeRealtime, formatPhone, useSession, type User, tr, DisplaySettings, Icon } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

export default function Account() {
  const router = useRouter();
  const { vehicle, emergency, home, work } = useRider();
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
      <H1>{me?.full_name || tr("Tài khoản")}</H1>
      <P muted>{me ? formatPhone(me.phone) : ""}</P>
      <View>
        <Row title={vehicle ? vehicle.model : tr("Thêm xe của bạn")} subtitle={vehicle ? (vehicle.gearbox === "auto" ? tr("Số tự động") : tr("Số sàn")) : tr("Tài xế cần biết xe để lái đúng xe")} icon={<Icon name="truck" size={20} />} right={vehicle ? <Plate value={vehicle.plate} /> : null} onPress={() => router.push("/vehicle")} />
        <Row title={tr("Người liên hệ khẩn cấp")} subtitle={emergency ? `${emergency.name}, ${formatPhone(emergency.phone)}` : tr("Chưa thiết lập")} icon={<Icon name="shield" size={20} />} onPress={() => router.push("/vehicle")} />
        <Row title={tr("Nhà")} subtitle={home ? [home.name, home.address].filter(Boolean).join(", ") : tr("Thêm địa chỉ nhà để đặt nhanh")} icon={<Icon name="home" size={20} />} onPress={() => router.push({ pathname: "/search", params: { k: "home" } })} />
        <Row title={tr("Công ty")} subtitle={work ? [work.name, work.address].filter(Boolean).join(", ") : tr("Thêm địa chỉ công ty")} icon={<Icon name="briefcase" size={20} />} onPress={() => router.push({ pathname: "/search", params: { k: "work" } })} />
        <Row title={tr("Ưu đãi")} subtitle={tr("Mã khuyến mãi và voucher của bạn")} icon={<Icon name="tag" size={20} />} onPress={() => router.push("/promotions")} />
        <Row title={tr("Giới thiệu bạn bè")} subtitle={tr("Bạn bè giảm chuyến đầu, bạn nhận voucher")} icon={<Icon name="users" size={20} />} onPress={() => router.push("/referral")} />
        <Row title={tr("Thanh toán")} subtitle={tr("Trả tài xế bằng tiền mặt hoặc chuyển khoản khi tới nơi. Chỉ trả đúng số tiền hiện trên app.")} icon={<Icon name="credit-card" size={20} />} last />
      </View>
      <DisplaySettings />
      <Button variant="danger" title={tr("Đăng xuất")} onPress={logout} />
      <P muted style={{ textAlign: "center" }}>{tr("GoAn — Lái hộ an toàn, về nhà an tâm. Phiên bản 0.1.0")}</P>
    </Screen>
  );
}
