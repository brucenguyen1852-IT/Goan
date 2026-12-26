import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Text } from "react-native";
import { MemberCard, MenuRow, Note, Screen, Section, closeRealtime, type, formatDate, useSession, type Contract, type DriverProfile, type Ticket, type User, tr, lz, DisplaySettings, useChats, WeatherCredit } from "@goan/mobile";
import { api } from "@/api";
import { useShift } from "@/shift";

const STATUS: Record<string, string> = lz(() => ({ new: tr("Đã nhận"), assigned: tr("Đang xử lý"), waiting_customer: tr("Chờ bạn phản hồi"), escalated: tr("Đã chuyển cấp trên"), resolved: tr("Đã giải quyết"), closed: tr("Đã đóng") }));

export default function Account() {
  const router = useRouter();
  const [me, setMe] = useState<User | null>(null);
  const [profile, setProfile] = useState<DriverProfile | null>(null);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [contract, setContract] = useState<Contract | null>(null);
  const [error, setError] = useState<string | null>(null);
  useFocusEffect(useCallback(() => {
    Promise.all([api.get<User>("/users/me"), api.get<DriverProfile>("/drivers/me"), api.get<Ticket[]>("/support/tickets")])
      .then(([u, p, t]) => { setMe(u); setProfile(p); setTickets(t); }).catch((e: Error) => setError(e.message));
    api.get<Contract>("/contracts/current").then(setContract).catch(() => undefined);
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
  return (
    <Screen tabs>
      <Text accessibilityRole="header" style={[type.display, { fontSize: 30, lineHeight: 36 }]}>{tr("Tài khoản")}</Text>
      <MemberCard
        name={me?.full_name || tr("Tài xế GoAn")}
        phone={me?.phone}
        tier={tr("Đối tác tài xế")}
        stats={profile ? [[tr("Đánh giá"), `${Number(profile.rating_avg).toFixed(1).replace(".", ",")} ★`], [tr("Tổng chuyến"), String(profile.total_trips)], [tr("Vi phạm"), `${profile.fraud_strikes}/3`]] : []}
      />
      {pending ? <Note tone="warning">{tr("Bạn chưa hoàn tất xác minh danh tính. Hoàn tất để bắt đầu nhận chuyến.")}</Note> : null}
      {me?.status === "suspended" || me?.status === "banned" ? <Note tone="danger">{tr("Tài khoản đang bị khoá. Gửi khiếu nại để đội rủi ro xem lại quyết định.")}</Note> : null}
      {error ? <Note tone="danger">{error}</Note> : null}

      <Section title={tr("Công việc")}>
        <MenuRow icon="file-text" title={tr("Hợp đồng hợp tác")} subtitle={contract && !contract.signed ? tr("Chưa ký — cần ký để nhận chuyến") : tr("Đã ký")} onPress={() => router.push("/contract")} />
        <MenuRow icon="clock" title={tr("Chuyến đã chạy")} subtitle={tr("Cước và thu nhập từng chuyến")} onPress={() => router.push("/history")} />
        <MenuRow icon="medal" title={tr("Thưởng")} onPress={() => router.push("/incentives")} />
        <MenuRow icon="ticket" title={tr("Voucher")} subtitle={tr("Tra mã, chuyển voucher cho khách")} onPress={() => router.push("/vouchers")} />
        <MenuRow icon="home" title={tr("Chế độ về nhà")} subtitle={tr("Chỉ nhận chuyến cùng hướng về nhà")} onPress={() => router.push("/home-mode")} />
        <MenuRow icon="shield" title={tr("Vi phạm")} onPress={() => router.push("/violations")} last={!pending} />
        {pending ? <MenuRow icon="users" title={tr("Hồ sơ đăng ký")} onPress={() => router.push("/onboarding")} last /> : null}
      </Section>

      <Section title={tr("Hỗ trợ")}>
        <MenuRow icon="headset" title={tr("Nhắn CSKH")} subtitle={tr("Mở 24/7, phản hồi trong khoảng 5 phút")} onPress={() => router.push("/chat/support")} />
        <MenuRow icon="file-text" title={tr("Gửi khiếu nại")} subtitle={tr("Phạt, khoá, ký quỹ, sự cố với khách")} onPress={() => router.push("/ticket-new")} last={!tickets.length} />
        {tickets.map((t, i) => (
          <MenuRow key={t.id} icon="message-circle" title={t.subject} subtitle={`${t.code} · ${formatDate(t.created_at)} · ${chats.find((c) => c.id === t.conversation_id)?.unread_count ? tr("Có tin mới") : STATUS[t.status] ?? t.status}`} onPress={() => (t.conversation_id ? router.push(`/chat/${t.conversation_id}`) : undefined)} last={i === tickets.length - 1} />
        ))}
      </Section>

      <Section title={tr("Cài đặt")}><DisplaySettings /></Section>
      <Section><MenuRow icon="log-out" title={tr("Đăng xuất")} danger onPress={logout} last /></Section>
      <WeatherCredit />
    </Screen>
  );
}
