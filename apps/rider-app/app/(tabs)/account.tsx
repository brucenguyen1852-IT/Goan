import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { AccountHeader, ActionGrid, ArtTile, BrandBanner, Icon, MenuGroup, MenuRow, RankCard, Screen, WeatherCredit, closeRealtime, color, font, langName, tap, themeName, tierMedal, tierName, tr, type, useDisplay, useSession, type Rank, type RiderStore, type Trip, type User } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

const YEAR = 365 * 864e5;

export default function Account() {
  const router = useRouter();
  const { vehicle, emergency } = useRider();
  const { theme, lang } = useDisplay();
  const [me, setMe] = useState<User | null>(null);
  const [rank, setRank] = useState<Rank | null>(null);
  const [store, setStore] = useState<RiderStore | null>(null);
  const [trips, setTrips] = useState<Trip[]>([]);
  useFocusEffect(useCallback(() => {
    api.get<User>("/users/me").then(setMe).catch(() => undefined);
    api.get<Rank>("/membership/rank").then(setRank).catch(() => undefined);
    api.get<RiderStore>("/membership/store").then(setStore).catch(() => undefined);
    api.get<Trip[]>("/trips").then(setTrips).catch(() => undefined);
  }, []));

  const km = Math.round(trips
    .filter((t) => (t.status === "completed" || t.status === "rated") && t.requested_at && Date.now() - Date.parse(t.requested_at) < YEAR)
    .reduce((a, t) => a + Number(t.distance_km ?? 0), 0));

  async function logout() {
    const { refreshToken, clear } = useSession.getState();
    await api.post("/auth/logout", { refresh_token: refreshToken }).catch(() => undefined);
    closeRealtime();
    await clear();
    const { save, setDraft, resetDraft } = useRider.getState();
    resetDraft();
    setDraft({ pickup: null });
    await save({ vehicle: null, emergency: null, inspectionDue: null, home: null, work: null, recent: [], favorites: [] });
  }

  const value = (text: string) => <Text style={type.caption}>{text}</Text>;
  return (
    <Screen tabs>
      <View style={{ gap: 24 }}>
        <AccountHeader name={me?.full_name || tr("Khách GoAn")} phone={me?.phone} tier={tierName(rank)} tierIcon={tierMedal(rank?.tier ?? "member")} onPress={() => router.push("/profile")} onTier={() => router.push("/rank")} />
        <View style={{ gap: 12 }}>
          <RankCard rank={rank} km={km} onPress={() => router.push("/rank")} />
          <View style={{ flexDirection: "row", gap: 12 }}>
            <ArtTile title={tr("Xe của tôi")} value={vehicle ? `${vehicle.model}\n${vehicle.plate}` : tr("Thêm xe")} illo="car" onPress={() => router.push("/vehicle")} />
            <ArtTile title={tr("Liên hệ khẩn cấp")} value={emergency ? emergency.name || emergency.phone : tr("Thêm người thân")} illo="shield" onPress={() => router.push("/vehicle")} />
          </View>
        </View>

        <ActionGrid title={tr("Tác vụ")} items={[
          { icon: "credit-card", label: tr("Thanh toán"), onPress: () => router.push("/payment") },
          { icon: "ticket", label: tr("Mã khuyến mãi"), onPress: () => router.push("/promotions") },
        ]} />

        <ActionGrid title={tr("Tiện ích và ưu đãi")} items={[
          { icon: "medal", label: tr("Hạng thành viên"), onPress: () => router.push("/rank") },
          ...(store?.open || store?.membership ? [{ icon: "star-solid" as const, label: tr("Hội viên"), onPress: () => router.push("/membership") }] : []),
          ...(store?.open ? [{ icon: "gift" as const, label: tr("Thẻ quà tặng"), onPress: () => router.push("/gift-cards") }] : []),
          { icon: "user-plus", label: tr("Giới thiệu bạn bè"), onPress: () => router.push("/referral") },
        ]} />

        {store?.open ? <BrandBanner accessibilityLabel={tr("Tặng một chuyến về nhà an toàn")} onPress={() => router.push("/gift-cards")}>
          <Text style={{ fontFamily: font.bold, fontSize: 17, lineHeight: 22, color: color.onColor }}>{tr("Tặng một chuyến về nhà an toàn")}</Text>
          <Text style={{ fontFamily: font.medium, fontSize: 13.5, lineHeight: 19, color: "rgba(255,255,255,0.88)" }}>{tr("Gửi thẻ quà cho người thân qua số điện thoại.")}</Text>
        </BrandBanner> : null}

        <MenuGroup title={tr("Hỗ trợ và hợp tác")}>
          <MenuRow icon="steering" title={tr("Trở thành người lái hộ")} onPress={() => router.push("/become-driver")} />
          <MenuRow icon="file-text" title={tr("Điều khoản và chính sách")} onPress={() => router.push("/legal")} />
          <MenuRow icon="briefcase" title={tr("Thông tin công ty")} onPress={() => router.push("/company")} last />
        </MenuGroup>

        <MenuGroup title={tr("Cài đặt chung")}>
          <MenuRow icon="globe" title={tr("Ngôn ngữ")} value={value(langName(lang))} onPress={() => router.push({ pathname: "/display", params: { k: "lang" } })} />
          <MenuRow icon="moon" title={tr("Chế độ sáng, tối")} value={value(themeName(theme))} onPress={() => router.push({ pathname: "/display", params: { k: "theme" } })} />
          <MenuRow icon="bell" title={tr("Nhận ưu đãi")} onPress={() => router.push("/offers")} />
          <MenuRow icon="shield" title={tr("Đăng nhập và bảo mật")} onPress={() => router.push("/security")} />
          <MenuRow icon="map-pin" title={tr("Địa chỉ đã lưu")} onPress={() => router.push("/places")} />
          <MenuRow icon="list" title={tr("Hoá đơn")} onPress={() => router.push("/invoices")} last />
        </MenuGroup>

        <View style={{ alignItems: "center", gap: 6 }}>
          <Pressable accessibilityRole="button" onPress={() => { tap(); void logout(); }} style={({ pressed }) => [{ flexDirection: "row", alignItems: "center", gap: 10, minHeight: 48, paddingHorizontal: 20 }, pressed && { opacity: 0.6 }]}>
            <Icon name="log-out" size={26} /><Text style={type.title}>{tr("Đăng xuất")}</Text>
          </Pressable>
          <Text style={[type.caption, { textAlign: "center" }]}>{tr("GoAn — Lái hộ an toàn, về nhà an tâm. Phiên bản 0.1.0")}</Text>
          <WeatherCredit />
        </View>
      </View>
    </Screen>
  );
}
