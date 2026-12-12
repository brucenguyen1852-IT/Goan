import { useLocalSearchParams } from "expo-router";
import { useEffect, useState } from "react";
import { Button, Field, H1, P, Screen, formatPhone, useSession, type OtpRequestResponse, type TokenPair } from "@goan/mobile";
import { api } from "@/api";

export default function OtpScreen() {
  const { phone, debug } = useLocalSearchParams<{ phone: string; debug?: string }>();
  const [otp, setOtp] = useState(__DEV__ && debug ? debug : "");
  const [name, setName] = useState("");
  const [license, setLicense] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [wait, setWait] = useState(30);

  useEffect(() => {
    const t = setInterval(() => setWait((w) => Math.max(0, w - 1)), 1000);
    return () => clearInterval(t);
  }, []);

  async function verify() {
    if (!/^\d{6}$/.test(otp)) return setError("Mã gồm 6 chữ số.");
    setLoading(true);
    setError(null);
    try {
      const tokens = await api.post<TokenPair>("/auth/verify-otp", { phone, otp, role: "driver", full_name: name.trim() || null, license_number: license.trim().toUpperCase() || null });
      await useSession.getState().setTokens(tokens.access_token, tokens.refresh_token, phone);
      // Cổng đăng nhập ở _layout chuyển sang (tabs); màn Ca làm kiểm tra eKYC.
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function resend() {
    try {
      await api.post<OtpRequestResponse>("/auth/request-otp", { phone });
      setWait(30);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <Screen footer={<><Button title="Xác nhận" onPress={verify} loading={loading} /><Button variant="secondary" title={wait ? `Gửi lại mã sau ${wait} giây` : "Gửi lại mã"} disabled={wait > 0} onPress={resend} /></>}>
      <H1>Nhập mã 6 số</H1>
      <P muted>Đã gửi tới {formatPhone(phone ?? "")}. Mã dùng được trong 5 phút, nhập sai 5 lần phải xin mã mới.</P>
      <Field label="Mã OTP" keyboardType="number-pad" textContentType="oneTimeCode" autoComplete="sms-otp" maxLength={6} value={otp} onChangeText={setOtp} error={error} autoFocus />
      <P muted>Lần đầu đăng ký làm tài xế? Điền thêm hai mục dưới đây.</P>
      <Field label="Họ và tên như trên CCCD" autoComplete="name" textContentType="name" value={name} onChangeText={setName} />
      <Field label="Số giấy phép lái xe" autoCapitalize="characters" value={license} onChangeText={setLicense} />
    </Screen>
  );
}
