import Constants from "expo-constants";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { AccountHeader, Icon, MenuGroup, MenuRow, Pressy, RankCard, Screen, closeRealtime, color, font, langName, tap, themeName, tr, type, useDisplay, useSession, type Rank, type RiderStore, type Trip, type User } from "@goan/mobile";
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
    await save({ vehicle: null, emergency: null, inspectionDue: null, home: null, work: null, recent: [], favorites: [], partyCode: null });
  }

  const value = (text: string) => <Text style={type.caption}>{text}</Text>;
  return (
    <Screen tabs>
      <View style={{ gap: 24 }}>
        <AccountHeader name={me?.full_name || tr("Khách GoAn")} phone={me?.phone} onPress={() => router.push("/profile")} />
        <RankCard rank={rank} km={km} onPress={() => router.push("/rank")} />

        <View style={{ flexDirection: "row", flexWrap: "wrap", rowGap: 18 }}>
          {[
            { icon: "credit-card" as const, label: tr("Thanh toán"), to: "/payment" as const },
            { icon: "ticket" as const, label: tr("Ưu đãi"), to: "/promotions" as const },
            { icon: "map-pin" as const, label: tr("Địa chỉ"), to: "/places" as const },
            { icon: "user-plus" as const, label: tr("Mời bạn"), to: "/referral" as const },
            { icon: "calendar" as const, label: tr("Gói tiệc"), to: "/party" as const },
            ...(store?.open || store?.membership ? [{ icon: "star-solid" as const, label: tr("Hội viên"), to: "/membership" as const }] : []),
            ...(store?.open ? [{ icon: "gift" as const, label: tr("Thẻ quà tặng"), to: "/gift-cards" as const }] : []),
          ].map((x) => (
            <View key={x.to} style={{ width: "25%" }}>
              <Pressy accessibilityLabel={x.label} onPress={() => router.push(x.to)} style={{ alignItems: "center", gap: 8 }}>
                <Icon name={x.icon} size={42} />
                <Text numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 13, color: color.text }}>{x.label}</Text>
              </Pressy>
            </View>
          ))}
        </View>

        <MenuGroup title={tr("Chuyến đi")}>
          <MenuRow icon="car" title={tr("Xe của tôi")} value={value(vehicle ? vehicle.plate : tr("Thêm xe"))} onPress={() => router.push("/vehicle")} />
          <MenuRow icon="phone" title={tr("Liên hệ khẩn cấp")} value={value(emergency ? emergency.name || emergency.phone : tr("Thêm người thân"))} onPress={() => router.push("/vehicle")} />
          <MenuRow icon="file-text" title={tr("Hoá đơn")} onPress={() => router.push("/invoices")} last />
        </MenuGroup>

        <MenuGroup title={tr("Cài đặt")}>
          <MenuRow icon="globe" title={tr("Ngôn ngữ")} value={value(langName(lang))} onPress={() => router.push({ pathname: "/display", params: { k: "lang" } })} />
          <MenuRow icon="moon" title={tr("Chế độ sáng, tối")} value={value(themeName(theme))} onPress={() => router.push({ pathname: "/display", params: { k: "theme" } })} />
          <MenuRow icon="bell" title={tr("Nhận ưu đãi")} onPress={() => router.push("/offers")} />
          <MenuRow icon="user-check" title={tr("Đăng nhập và bảo mật")} onPress={() => router.push("/security")} last />
        </MenuGroup>

        <MenuGroup title={tr("Về GoAn")}>
          <MenuRow icon="steering" title={tr("Trở thành người lái hộ")} onPress={() => router.push("/become-driver")} />
          <MenuRow icon="file-text" title={tr("Điều khoản và chính sách")} onPress={() => router.push("/legal")} />
          <MenuRow icon="briefcase" title={tr("Thông tin công ty")} onPress={() => router.push("/company")} last />
        </MenuGroup>

        <View style={{ alignItems: "center", gap: 6 }}>
          <Pressable accessibilityRole="button" onPress={() => { tap(); void logout(); }} style={({ pressed }) => [{ flexDirection: "row", alignItems: "center", gap: 10, minHeight: 48, paddingHorizontal: 20 }, pressed && { opacity: 0.6 }]}>
            <Icon name="log-out" size={26} /><Text style={type.title}>{tr("Đăng xuất")}</Text>
          </Pressable>
          <Text style={[type.caption, { textAlign: "center" }]}>{tr("Phiên bản {0}", Constants.expoConfig?.version ?? "")}</Text>
        </View>
      </View>
    </Screen>
  );
}
