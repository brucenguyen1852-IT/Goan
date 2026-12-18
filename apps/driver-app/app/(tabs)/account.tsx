import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Text, View } from "react-native";
import { ActionTile, Button, Empty, Note, Row, Screen, Section, closeRealtime, color, elevation, font, type, formatDate, formatPhone, useSession, type Contract, type DriverProfile, type Ticket, type User, tr, lz, DisplaySettings, Icon } from "@goan/mobile";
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

  const initials = (me?.full_name ?? "").trim().split(/\s+/).slice(-2).map((w) => w[0]?.toUpperCase() ?? "").join("") || "G";
  return (
    <Screen tabs>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 16 }}>
        <View style={{ width: 72, height: 72, borderRadius: 36, backgroundColor: color.brand, alignItems: "center", justifyContent: "center", borderWidth: 3, borderColor: color.paper, ...elevation() }}>
          <Text style={{ fontFamily: font.bold, fontSize: 26, color: "#FFFFFF" }}>{initials}</Text>
        </View>
        <View style={{ flex: 1, gap: 3 }}>
          <Text numberOfLines={1} style={{ fontFamily: font.bold, fontSize: 24, letterSpacing: -0.5, color: color.text }}>{me?.full_name || tr("Tài khoản")}</Text>
          <Text style={[type.caption, { fontSize: 15 }]}>{me ? formatPhone(me.phone) : " "}{profile ? ` · GPLX ${profile.license_number}` : ""}</Text>
        </View>
      </View>
      {profile ? (
        <View style={{ flexDirection: "row", backgroundColor: color.paper, borderRadius: 24, paddingVertical: 16, ...elevation() }}>
          {[[tr("Đánh giá"), `${Number(profile.rating_avg).toFixed(1).replace(".", ",")} ★`], [tr("Tổng chuyến"), String(profile.total_trips)], [tr("Vi phạm"), `${profile.fraud_strikes}/3`]].map(([k, v], i) => (
            <View key={k} style={{ flex: 1, alignItems: "center", gap: 2, borderLeftWidth: i ? 1 : 0, borderLeftColor: color.line }}>
              <Text style={{ fontFamily: font.bold, fontSize: 22, letterSpacing: -0.4, color: color.ink }}>{v}</Text>
              <Text style={type.caption}>{k}</Text>
            </View>
          ))}
        </View>
      ) : null}
      {me && !me.national_id_verified ? <Note tone="warning">{tr("Bạn chưa hoàn tất xác minh danh tính. Hoàn tất để bắt đầu nhận chuyến.")}</Note> : null}
      {me?.status === "suspended" || me?.status === "banned" ? <Note tone="danger">{tr("Tài khoản đang bị khoá. Gửi khiếu nại để đội rủi ro xem lại quyết định.")}</Note> : null}
      {contract && !contract.signed ? <Note tone="warning">{tr("Chưa ký hợp đồng hợp tác. Cần ký để nhận chuyến")}</Note> : null}
      <Text accessibilityRole="header" style={[type.title, { fontSize: 20 }]}>{tr("Tác vụ")}</Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 12 }}>
        <ActionTile title={tr("Hợp đồng hợp tác")} illo="doc" badge={contract && !contract.signed ? "!" : undefined} onPress={() => router.push("/contract")} />
        <ActionTile title={tr("Thưởng")} illo="medal" onPress={() => router.push("/incentives")} />
        <ActionTile title={tr("Chuyến đã chạy")} illo="clock" onPress={() => router.push("/history")} />
        <ActionTile title={tr("Chế độ về nhà")} illo="home" onPress={() => router.push("/home-mode")} />
        <ActionTile title={tr("Vi phạm")} illo="shield" onPress={() => router.push("/violations")} />
        <ActionTile title={tr("Hỏi CSKH")} illo="headset" onPress={() => router.push("/ticket-new")} />
        {me && !me.national_id_verified ? <ActionTile title={tr("Hồ sơ đăng ký")} illo="people" onPress={() => router.push("/onboarding")} /> : null}
      </View>
      {error ? <Note tone="danger">{error}</Note> : null}
      <Section title={tr("Yêu cầu hỗ trợ")}>
        {tickets.map((t, i) => (
          <Row key={t.id} title={t.subject} subtitle={`${t.code}, ${formatDate(t.created_at)}. ${STATUS[t.status] ?? t.status}`} icon={<Icon name="file-text" size={20} />} onPress={t.conversation_id ? () => router.push(`/chat/${t.conversation_id}`) : undefined} last={i === tickets.length - 1} />
        ))}
        {!tickets.length ? <Empty title={tr("Bạn chưa gửi yêu cầu hỗ trợ nào.")} /> : null}
      </Section>
      <Section title={tr("Cài đặt")}><DisplaySettings /></Section>
      <Button variant="danger" title={tr("Đăng xuất")} onPress={logout} />
    </Screen>
  );
}
