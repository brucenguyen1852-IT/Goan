import { useLocalSearchParams } from "expo-router";
import { useEffect, useState } from "react";
import { Linking, Pressable, Text, View } from "react-native";
import { ApiError, Button, Field, H1, P, Screen, color, font, formatPhone, useSession, type OtpRequestResponse, type TokenPair, tr, Icon } from "@goan/mobile";
import { api } from "@/api";

const TERMS_URL = "http://103.167.88.194:8090/api/v1/public/legal/terms";
const PRIVACY_URL = "http://103.167.88.194:8090/api/v1/public/legal/privacy";

/**
 * Bước 1 nhập OTP. Số mới: máy chủ trả `signup_required` mà không tiêu mã, app chuyển sang bước
 * đăng ký (họ tên, email tuỳ chọn, đồng ý điều khoản) rồi gửi lại cùng mã đó.
 */
export default function OtpScreen() {
  const { phone, debug } = useLocalSearchParams<{ phone: string; debug?: string }>();
  const [otp, setOtp] = useState(__DEV__ && debug ? debug : "");
  const [signup, setSignup] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [agree, setAgree] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [wait, setWait] = useState(30);

  useEffect(() => {
    const t = setInterval(() => setWait((w) => Math.max(0, w - 1)), 1000);
    return () => clearInterval(t);
  }, []);

  async function verify() {
    if (!/^\d{6}$/.test(otp)) return setError(tr("Mã gồm 6 chữ số."));
    if (signup) {
      if (name.trim().length < 2) return setError(tr("Nhập họ và tên để tài xế biết đón ai."));
      if (email.trim() && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) return setError(tr("Email chưa đúng."));
      if (!agree) return setError(tr("Cần đồng ý điều khoản để tạo tài khoản."));
    }
    setLoading(true);
    setError(null);
    try {
      const extra = signup ? { full_name: name.trim(), email: email.trim() || null, accept_terms: true } : {};
      const tokens = await api.post<TokenPair>("/auth/verify-otp", { phone, otp, role: "rider", ...extra });
      await useSession.getState().setTokens(tokens.access_token, tokens.refresh_token, phone);
    } catch (e) {
      if (e instanceof ApiError && e.code === "signup_required") setSignup(true);
      else setError((e as Error).message);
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

  if (signup) {
    return (
      <Screen footer={<Button variant="go" title={tr("Tạo tài khoản")} onPress={verify} loading={loading} />}>
        <H1>{tr("Chào mừng đến GoAn")}</H1>
        <P muted>{tr("Số")} {formatPhone(phone ?? "")} {tr("đã được xác thực. Thêm vài thông tin để tài xế nhận diện bạn.")}</P>
        <Field label={tr("Họ và tên")} autoComplete="name" textContentType="name" value={name} onChangeText={setName} autoFocus />
        <Field label={tr("Email (không bắt buộc, để nhận hoá đơn)")} keyboardType="email-address" autoCapitalize="none" autoComplete="email" value={email} onChangeText={setEmail} />
        <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: agree }} onPress={() => setAgree(!agree)} style={{ flexDirection: "row", gap: 12, alignItems: "flex-start", paddingVertical: 4 }}>
          <View style={{ width: 24, height: 24, borderRadius: 6, borderWidth: 2, borderColor: agree ? color.primary : color.border, backgroundColor: agree ? color.primary : "transparent", alignItems: "center", justifyContent: "center", marginTop: 1 }}>{agree ? <Icon name="check" size={16} color={color.onPrimary} mono /> : null}</View>
          <Text style={{ flex: 1, fontFamily: font.regular, fontSize: 14.5, lineHeight: 21, color: color.text }}>
            {tr("Tôi đồng ý")} <Text style={{ fontFamily: font.semibold, color: color.primaryDeep }} onPress={() => Linking.openURL(TERMS_URL)}>{tr("Điều khoản sử dụng")}</Text> {tr("và")} <Text style={{ fontFamily: font.semibold, color: color.primaryDeep }} onPress={() => Linking.openURL(PRIVACY_URL)}>{tr("Chính sách bảo mật")}</Text> {tr("của GoAn.")}
          </Text>
        </Pressable>
        {error ? <Text accessibilityRole="alert" style={{ color: color.danger, fontFamily: font.semibold, fontSize: 14.5 }}>{error}</Text> : null}
      </Screen>
    );
  }

  return (
    <Screen footer={<><Button title={tr("Xác nhận")} onPress={verify} loading={loading} /><Button variant="secondary" title={wait ? tr("Gửi lại mã sau {0} giây", wait) : tr("Gửi lại mã")} disabled={wait > 0} onPress={resend} /></>}>
      <H1>{tr("Nhập mã 6 số")}</H1>
      <P muted>{tr("Đã gửi tới")} {formatPhone(phone ?? "")}{tr(". Mã dùng được trong 5 phút, nhập sai 5 lần phải xin mã mới.")}</P>
      <Field label={tr("Mã OTP")} keyboardType="number-pad" textContentType="oneTimeCode" autoComplete="sms-otp" maxLength={6} value={otp} onChangeText={setOtp} error={error} autoFocus />
    </Screen>
  );
}
