import { useRouter } from "expo-router";
import { useState } from "react";
import { Button, Field, H1, P, Screen, normalizePhone, type OtpRequestResponse, tr } from "@goan/mobile";
import { api } from "@/api";

export default function PhoneScreen() {
  const router = useRouter();
  // Demo: điền sẵn số mẫu của backend để không lỡ tay đăng nhập bằng số thật.
  const [phone, setPhone] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function submit() {
    const p = normalizePhone(phone);
    if (!p) return setError(tr("Số điện thoại gồm 10 chữ số, bắt đầu bằng 0."));
    setError(null);
    setLoading(true);
    try {
      const res = await api.post<OtpRequestResponse>("/auth/request-otp", { phone: p });
      router.push({ pathname: "/(auth)/otp", params: { phone: p, debug: res.debug_otp ?? "" } });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <Screen footer={<Button title={tr("Nhận mã OTP")} onPress={submit} loading={loading} />}>
      <H1>{tr("Số điện thoại của bạn")}</H1>
      <P muted>{tr("GoAn gửi mã 6 số qua tin nhắn SMS.")}</P>
      <Field label={tr("Số điện thoại")} keyboardType="phone-pad" autoComplete="tel" textContentType="telephoneNumber" value={phone} onChangeText={setPhone} error={error} autoFocus />
    </Screen>
  );
}
