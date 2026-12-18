import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { View } from "react-native";
import { Button, Empty, H1, Note, P, Row, Screen, closeRealtime, color, formatDate, formatPhone, useSession, type Contract, type DriverProfile, type Ticket, type User, tr, lz, DisplaySettings, Icon } from "@goan/mobile";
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

  return (
    <Screen>
      <H1>{me?.full_name || tr("Tài khoản")}</H1>
      <P muted>{me ? formatPhone(me.phone) : ""}{profile ? `. GPLX ${profile.license_number}` : ""}</P>
      {me && !me.national_id_verified ? <Note tone="warning">{tr("Bạn chưa hoàn tất xác minh danh tính. Hoàn tất để bắt đầu nhận chuyến.")}</Note> : null}
      {me?.status === "suspended" || me?.status === "banned" ? <Note tone="danger">{tr("Tài khoản đang bị khoá. Gửi khiếu nại để đội rủi ro xem lại quyết định.")}</Note> : null}
      <View>
        {me && !me.national_id_verified ? <Row title={tr("Hồ sơ đăng ký")} subtitle={tr("Xem bước xác minh và kích hoạt")} icon={<Icon name="user-check" size={20} />} onPress={() => router.push("/onboarding")} /> : null}
        <Row title={tr("Hợp đồng hợp tác")} subtitle={contract ? (contract.signed ? tr("Đã ký ngày {0}, phiên bản {1}", formatDate(contract.signed_at), contract.version) : tr("Chưa ký. Cần ký để nhận chuyến")) : tr("Đang tải…")} icon={<Icon name="file-text" size={20} color={contract && !contract.signed ? color.danger : color.ink} />} onPress={() => router.push("/contract")} />
        <Row title={tr("Thưởng")} subtitle={tr("Mốc chuyến trong ngày, trong tuần và tài xế 5 sao")} icon={<Icon name="gift" size={20} />} onPress={() => router.push("/incentives")} />
        <Row title={tr("Vi phạm và khiếu nại")} subtitle={tr("{0} / 3 lần đã xác nhận. Đủ 3 lần sẽ khoá tài khoản", profile?.fraud_strikes ?? 0)} icon={<Icon name="shield" size={20} />} onPress={() => router.push("/violations")} />
        <Row title={tr("Gửi khiếu nại hoặc hỏi CSKH")} subtitle={tr("Quyết định phạt, khách huỷ, ví, ký quỹ")} icon={<Icon name="message-circle" size={20} />} onPress={() => router.push("/ticket-new")} last />
      </View>
      {error ? <Note tone="danger">{error}</Note> : null}
      <View>
        {tickets.map((t, i) => (
          <Row key={t.id} title={t.subject} subtitle={`${t.code}, ${formatDate(t.created_at)}. ${STATUS[t.status] ?? t.status}`} icon={<Icon name="file-text" size={20} />} onPress={t.conversation_id ? () => router.push(`/chat/${t.conversation_id}`) : undefined} last={i === tickets.length - 1} />
        ))}
        {!tickets.length ? <Empty title={tr("Bạn chưa gửi yêu cầu hỗ trợ nào.")} /> : null}
      </View>
      <DisplaySettings />
      <Button variant="danger" title={tr("Đăng xuất")} onPress={logout} />
    </Screen>
  );
}
