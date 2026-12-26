import { useEffect, useState } from "react";
import { Alert, Text, View } from "react-native";
import { Button, Card, H1, Icon, Note, Row, Screen, Section, maskPhone, tr, type, type Ticket, type User } from "@goan/mobile";
import { api } from "@/api";

export default function Security() {
  const [me, setMe] = useState<User | null>(null);
  const [busy, setBusy] = useState<"out" | "del" | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.get<User>("/users/me").then(setMe).catch((e: Error) => setError(e.message)); }, []);

  async function run(kind: "out" | "del", job: () => Promise<string>) {
    setBusy(kind);
    setError(null);
    setDone(null);
    try {
      setDone(await job());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }
  const logoutOthers = () => Alert.alert(tr("Đăng xuất các máy khác?"), tr("Máy bạn đang cầm vẫn đăng nhập."), [
    { text: tr("Huỷ"), style: "cancel" },
    { text: tr("Đăng xuất"), onPress: () => run("out", async () => { await api.post("/auth/logout-others", {}); return tr("Đã đăng xuất. Máy khác mất quyền truy cập trong tối đa 15 phút."); }) },
  ]);
  const remove = () => Alert.alert(tr("Yêu cầu xoá tài khoản?"), tr("CSKH sẽ liên hệ xác nhận trước khi xoá. Voucher, thẻ quà và hạng sẽ mất."), [
    { text: tr("Giữ tài khoản"), style: "cancel" },
    { text: tr("Gửi yêu cầu"), style: "destructive", onPress: () => run("del", async () => {
      const t = await api.post<Ticket>("/support/tickets", { subject: "Yêu cầu xoá tài khoản", category: "other", priority: "normal", body: "Khách yêu cầu xoá tài khoản và dữ liệu cá nhân từ mục Đăng nhập và bảo mật." }, { idempotent: true });
      return tr("Đã gửi yêu cầu {0}. Theo dõi trong mục Hỗ trợ.", t.code);
    }) },
  ]);

  return (
    <Screen back>
      <H1>{tr("Đăng nhập và bảo mật")}</H1>
      {error ? <Note tone="danger">{error}</Note> : null}
      {done ? <Note>{done}</Note> : null}
      <Section>
        <Row icon={<Icon name="phone" size={26} />} title={maskPhone(me?.phone) || " "} subtitle={tr("Đăng nhập bằng mã OTP gửi tới số này")} last />
      </Section>
      <Card>
        <Text style={type.title}>{tr("Mất điện thoại hoặc thấy lạ?")}</Text>
        <Text style={type.body}>{tr("Đăng xuất GoAn khỏi mọi máy khác đang dùng tài khoản của bạn.")}</Text>
        <View style={{ marginTop: 6 }}><Button title={tr("Đăng xuất các máy khác")} loading={busy === "out"} onPress={logoutOthers} /></View>
      </Card>
      <Note tone="warning">{tr("Không đưa mã OTP cho bất kỳ ai, kể cả người tự nhận là nhân viên GoAn.")}</Note>
      <Button variant="danger" title={tr("Yêu cầu xoá tài khoản")} loading={busy === "del"} onPress={remove} />
    </Screen>
  );
}
