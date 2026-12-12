import { Feather } from "@expo/vector-icons";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { View } from "react-native";
import { Button, Empty, H1, Note, P, Row, Screen, closeRealtime, formatDate, formatPhone, useSession, type DriverProfile, type Ticket, type User } from "@goan/mobile";
import { api } from "@/api";
import { useShift } from "@/shift";

const STATUS: Record<string, string> = { new: "Đã nhận", assigned: "Đang xử lý", waiting_customer: "Chờ bạn phản hồi", escalated: "Đã chuyển cấp trên", resolved: "Đã giải quyết", closed: "Đã đóng" };

export default function Account() {
  const router = useRouter();
  const [me, setMe] = useState<User | null>(null);
  const [profile, setProfile] = useState<DriverProfile | null>(null);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [error, setError] = useState<string | null>(null);
  useFocusEffect(useCallback(() => {
    Promise.all([api.get<User>("/users/me"), api.get<DriverProfile>("/drivers/me"), api.get<Ticket[]>("/support/tickets")])
      .then(([u, p, t]) => { setMe(u); setProfile(p); setTickets(t); }).catch((e: Error) => setError(e.message));
  }, []));

  async function logout() {
    if (profile?.online_status === "on_trip") return setError("Đang có chuyến, chưa thể đăng xuất.");
    await api.post("/drivers/me/offline").catch(() => undefined);
    const { refreshToken, clear } = useSession.getState();
    await api.post("/auth/logout", { refresh_token: refreshToken }).catch(() => undefined);
    useShift.getState().setQr(null);
    closeRealtime();
    await clear();
  }

  return (
    <Screen>
      <H1>{me?.full_name || "Tài khoản"}</H1>
      <P muted>{me ? formatPhone(me.phone) : ""}{profile ? `. GPLX ${profile.license_number}` : ""}</P>
      {me && !me.national_id_verified ? <Note tone="warning">Bạn chưa hoàn tất xác minh danh tính. Hoàn tất để bắt đầu nhận chuyến.</Note> : null}
      {me?.status === "suspended" || me?.status === "banned" ? <Note tone="danger">Tài khoản đang bị khoá. Gửi khiếu nại để đội rủi ro xem lại quyết định.</Note> : null}
      <View>
        {me && !me.national_id_verified ? <Row title="Hoàn tất hồ sơ" subtitle="CCCD, GPLX và ảnh chân dung" icon={<Feather name="user-check" size={20} />} onPress={() => router.push("/onboarding")} /> : null}
        <Row title="Vi phạm đã xác nhận" subtitle={`${profile?.fraud_strikes ?? 0} / 3 lần. Đủ 3 lần sẽ khoá tài khoản`} icon={<Feather name="shield" size={20} />} />
        <Row title="Gửi khiếu nại hoặc hỏi CSKH" subtitle="Quyết định phạt, khách huỷ, ví, ký quỹ" icon={<Feather name="message-circle" size={20} />} onPress={() => router.push("/ticket-new")} last />
      </View>
      {error ? <Note tone="danger">{error}</Note> : null}
      <View>
        {tickets.map((t, i) => (
          <Row key={t.id} title={t.subject} subtitle={`${t.code}, ${formatDate(t.created_at)}. ${STATUS[t.status] ?? t.status}`} icon={<Feather name="file-text" size={20} />} onPress={t.conversation_id ? () => router.push(`/chat/${t.conversation_id}`) : undefined} last={i === tickets.length - 1} />
        ))}
        {!tickets.length ? <Empty title="Bạn chưa gửi yêu cầu hỗ trợ nào." /> : null}
      </View>
      <Button variant="danger" title="Đăng xuất" onPress={logout} />
    </Screen>
  );
}
