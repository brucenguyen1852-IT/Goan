import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Button, Field, H1, MenuRow, Note, P, Screen, Section, maskPhone, tr, type User } from "@goan/mobile";
import { api } from "@/api";

export default function Profile() {
  const router = useRouter();
  const [me, setMe] = useState<User | null>(null);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.get<User>("/users/me").then((u) => { setMe(u); setName(u.full_name ?? ""); setEmail(u.email ?? ""); }).catch((e: Error) => setError(e.message));
  }, []);
  // Tên đã đối chiếu CCCD tại văn phòng thì máy chủ không cho tự đổi.
  const locked = !!me?.national_id_verified;

  async function save() {
    if (!locked && name.trim().length < 2) return setError(tr("Nhập họ tên của bạn."));
    if (email.trim() && !/^\S+@\S+\.\S+$/.test(email.trim())) return setError(tr("Email chưa đúng dạng."));
    setBusy(true);
    setError(null);
    try {
      await api.put("/users/me", { ...(locked ? {} : { full_name: name.trim() }), ...(email.trim() ? { email: email.trim() } : {}) });
      router.back();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen back footer={<Button title={tr("Lưu")} disabled={!me} loading={busy} onPress={save} />}>
      <H1>{tr("Hồ sơ của bạn")}</H1>
      <Field label={tr("Họ tên")} value={name} onChangeText={setName} autoComplete="name" editable={!locked} />
      {locked ? <P muted>{tr("Tên theo CCCD đã xác minh. Cần sửa thì nhắn CSKH.")}</P> : null}
      <Field label={tr("Email liên hệ")} value={email} onChangeText={setEmail} keyboardType="email-address" autoCapitalize="none" autoComplete="email" placeholder={tr("Không bắt buộc")} />
      <Field label={tr("Số điện thoại")} value={maskPhone(me?.phone)} editable={false} />
      {error ? <Note tone="danger">{error}</Note> : null}
      <Section>
        <MenuRow icon="credit-card" title={tr("Tài khoản nhận tiền")} onPress={() => router.push("/bank")} />
        <MenuRow icon="shield" title={tr("Đăng nhập và bảo mật")} onPress={() => router.push("/security")} last />
      </Section>
    </Screen>
  );
}
