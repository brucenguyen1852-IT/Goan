import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { AccountHeader, ActionGrid, ArtTile, BrandBanner, DriverCard, Icon, MenuGroup, MenuRow, Note, Screen, WeatherCredit, closeRealtime, color, font, formatDate, formatVnd, langName, lz, tap, themeName, tr, type, useChats, useDisplay, useSession, type BankAccount, type Contract, type DriverProfile, type Ticket, type User, type Wallet } from "@goan/mobile";
import { api } from "@/api";
import { useShift } from "@/shift";

const STATUS: Record<string, string> = lz(() => ({ new: tr("Đã nhận"), assigned: tr("Đang xử lý"), waiting_customer: tr("Chờ bạn phản hồi"), escalated: tr("Đã chuyển cấp trên"), resolved: tr("Đã giải quyết"), closed: tr("Đã đóng") }));

export default function Account() {
  const router = useRouter();
  const { theme, lang } = useDisplay();
  const [me, setMe] = useState<User | null>(null);
  const [profile, setProfile] = useState<DriverProfile | null>(null);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [contract, setContract] = useState<Contract | null>(null);
  const [bank, setBank] = useState<BankAccount | null>(null);
  const [wallet, setWallet] = useState<Wallet | null>(null);
  const [photo, setPhoto] = useState<string | null>();
  const [error, setError] = useState<string | null>(null);
  useFocusEffect(useCallback(() => {
    setError(null);
    Promise.all([api.get<User>("/users/me"), api.get<DriverProfile>("/drivers/me")]).then(([u, p]) => { setMe(u); setProfile(p); }).catch((e: Error) => setError(e.message));
    api.get<{ photo_url: string | null }>("/drivers/me/photo").then((r) => setPhoto(r.photo_url)).catch(() => undefined);
    api.get<Ticket[]>("/support/tickets").then(setTickets).catch(() => undefined);
    api.get<Contract>("/contracts/current").then(setContract).catch(() => undefined);
    api.get<BankAccount>("/drivers/me/bank-account").then(setBank).catch(() => undefined);
    api.get<Wallet>("/drivers/me/wallet").then(setWallet).catch(() => undefined);
  }, []));

  async function logout() {
    if (profile?.online_status === "on_trip") return setError(tr("Đang có chuyến, chưa thể đăng xuất."));
    await api.post("/drivers/me/offline").catch(() => undefined);
    const { refreshToken, clear } = useSession.getState();
    await api.post("/auth/logout", { refresh_token: refreshToken }).catch(() => undefined);
    useShift.getState().setQr(null);
    closeRealtime();
    await clear();
  }

  const chats = useChats((s) => s.list);
  const pending = !!(me && !me.national_id_verified);
  const balance = Number(wallet?.available_balance ?? 0) + Number(wallet?.pending_balance ?? 0);
  const value = (text: string) => <Text style={type.caption}>{text}</Text>;
  const recent = tickets.slice(0, 3);
  return (
    <Screen tabs>
      <View style={{ gap: 24 }}>
        <AccountHeader name={me?.full_name || tr("Tài xế GoAn")} photo={photo} phone={me?.phone} tier={tr("Đối tác tài xế")} tierIcon="steering" onPress={() => router.push("/profile")} onTier={() => router.push("/incentives")} />
        {pending ? <Note tone="warning">{tr("Bạn chưa hoàn tất xác minh danh tính. Hoàn tất để bắt đầu nhận chuyến.")}</Note> : null}
        {me?.status === "suspended" || me?.status === "banned" ? <Note tone="danger">{tr("Tài khoản đang bị khoá. Gửi khiếu nại để đội rủi ro xem lại quyết định.")}</Note> : null}
        {contract && !contract.signed ? <Pressable accessibilityRole="button" onPress={() => { tap(); router.push("/contract"); }}><Note tone="warning">{tr("Hợp đồng hợp tác chưa ký. Chạm để ký, ký xong mới nhận được chuyến.")}</Note></Pressable> : null}
        {error ? <Note tone="danger">{error}</Note> : null}

        <View style={{ gap: 12 }}>
          <DriverCard profile={profile} onPress={() => router.push("/(tabs)/earnings")} />
          <View style={{ flexDirection: "row", gap: 12 }}>
            <ArtTile title={tr("Nhận tiền vào")} value={bank?.account_no ? `${bank.bank_name}\n••• ${bank.account_no.slice(-4)}` : tr("Thêm ngân hàng")} illo="card" onPress={() => router.push("/bank")} />
            <ArtTile title={balance < 0 ? tr("Cần nộp GoAn") : tr("Số dư ví")} value={formatVnd(Math.abs(balance))} illo="coins" onPress={() => router.push(balance < 0 ? "/debt" : "/(tabs)/earnings")} />
          </View>
        </View>

        <ActionGrid title={tr("Tác vụ")} items={[
          { icon: "clock", label: tr("Chuyến đã chạy"), onPress: () => router.push("/history") },
          { icon: "home", label: tr("Chế độ về nhà"), onPress: () => router.push("/home-mode") },
        ]} />

        <ActionGrid title={tr("Thu nhập và ưu đãi")} items={[
          { icon: "medal", label: tr("Thưởng"), onPress: () => router.push("/incentives") },
          { icon: "ticket", label: tr("Voucher"), onPress: () => router.push("/vouchers") },
          { icon: "file-text", label: tr("Hợp đồng hợp tác"), onPress: () => router.push("/contract") },
          { icon: "alert-triangle", label: tr("Vi phạm"), onPress: () => router.push("/violations") },
        ]} />

        <BrandBanner accessibilityLabel={tr("Mã QR cho quán, gara")} onPress={() => router.push("/qr-points")}>
          <Text style={{ fontFamily: font.bold, fontSize: 17, lineHeight: 22, color: color.onColor }}>{tr("Đưa mã QR cho quán, gara quen")}</Text>
          <Text style={{ fontFamily: font.medium, fontSize: 14, lineHeight: 19, color: "rgba(255,255,255,0.88)" }}>{tr("Khách quét mã của bạn, bạn được mời trước.")}</Text>
        </BrandBanner>

        <MenuGroup title={tr("Hỗ trợ và hợp tác")}>
          <MenuRow icon="headset" title={tr("Nhắn CSKH")} subtitle={tr("Nhắn GoAn, chúng tôi trả lời sớm nhất có thể")} onPress={() => router.push("/chat/support")} />
          <MenuRow icon="message-circle" title={tr("Gửi khiếu nại")} subtitle={tr("Phạt, khoá, ký quỹ, sự cố với khách")} onPress={() => router.push("/ticket-new")} />
          {recent.map((t) => (
            <MenuRow key={t.id} icon="list" title={t.subject} subtitle={`${t.code}, ${formatDate(t.created_at)}, ${chats.find((c) => c.id === t.conversation_id)?.unread_count ? tr("có tin mới") : STATUS[t.status] ?? t.status}`} onPress={() => (t.conversation_id ? router.push(`/chat/${t.conversation_id}`) : undefined)} />
          ))}
          {pending ? <MenuRow icon="users" title={tr("Hồ sơ đăng ký")} onPress={() => router.push("/onboarding")} /> : null}
          <MenuRow icon="file-text" title={tr("Điều khoản và chính sách")} onPress={() => router.push("/legal")} />
          <MenuRow icon="briefcase" title={tr("Thông tin công ty")} onPress={() => router.push("/company")} last />
        </MenuGroup>

        <MenuGroup title={tr("Cài đặt chung")}>
          <MenuRow icon="globe" title={tr("Ngôn ngữ")} value={value(langName(lang))} onPress={() => router.push({ pathname: "/display", params: { k: "lang" } })} />
          <MenuRow icon="moon" title={tr("Chế độ sáng, tối")} value={value(themeName(theme))} onPress={() => router.push({ pathname: "/display", params: { k: "theme" } })} />
          <MenuRow icon="shield" title={tr("Đăng nhập và bảo mật")} onPress={() => router.push("/security")} last />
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
