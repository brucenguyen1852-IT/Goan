import { useLocalSearchParams } from "expo-router";
import { useEffect, useState } from "react";
import { Linking, Pressable, Text, View } from "react-native";
import { ApiError, Button, DEMO, Field, H1, P, Screen, color, font, formatPhone, useSession, type OtpRequestResponse, type TokenPair, tr, Icon } from "@goan/mobile";
import { api } from "@/api";

/** Nhập OTP. Số chưa có tài khoản: máy chủ báo `signup_required`, app hỏi họ tên + điều khoản rồi gửi lại đúng mã đó. */
export default function OtpScreen() {
  const { phone, debug } = useLocalSearchParams<{ phone: string; debug?: string }>();
  const [otp, setOtp] = useState(__DEV__ && debug ? debug : "");
  const [signup, setSignup] = useState(false);
  const [name, setName] = useState("");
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
    if (signup && name.trim().length < 4) return setError(tr("Nhập họ và tên như trên CCCD."));
    if (signup && !agree) return setError(tr("Cần đồng ý điều khoản để đăng ký."));
    setLoading(true);
    setError(null);
    try {
      const tokens = await api.post<TokenPair>("/auth/verify-otp", { phone, otp, role: "driver", ...(signup ? { full_name: name.trim(), accept_terms: true } : {}) });
      const role = (JSON.parse(atob(tokens.access_token.split(".")[1]!.replace(/-/g, "+").replace(/_/g, "/"))) as { role?: string }).role;
      if (role !== "driver") {
        setError(tr("Số {0} đang là tài khoản khách, không dùng cho app tài xế được. Dùng số khác để đăng ký tài xế{1}.", formatPhone(phone ?? ""), DEMO ? " (demo: 0902 000 001)" : ""));
        return;
      }
      await useSession.getState().setTokens(tokens.access_token, tokens.refresh_token, phone);
    } catch (e) {
      if (e instanceof ApiError && e.code === "signup_required") { setSignup(true); setError(null); }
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

  return (
    <Screen footer={<><Button title={signup ? tr("Tạo tài khoản tài xế") : tr("Xác nhận")} onPress={verify} loading={loading} />{signup ? null : <Button variant="secondary" title={wait ? tr("Gửi lại mã sau {0} giây", wait) : tr("Gửi lại mã")} disabled={wait > 0} onPress={resend} />}</>}>
      <H1>{signup ? tr("Đăng ký làm tài xế") : tr("Nhập mã 6 số")}</H1>
      <P muted>{signup ? tr("Số {0} chưa có tài khoản. Tạo tài khoản rồi gửi hồ sơ để GoAn xét duyệt.", formatPhone(phone ?? "")) : tr("Đã gửi tới {0}. Mã dùng được trong 5 phút.", formatPhone(phone ?? ""))}</P>
      {signup ? null : <Field label={tr("Mã OTP")} keyboardType="number-pad" textContentType="oneTimeCode" autoComplete="sms-otp" maxLength={6} value={otp} onChangeText={setOtp} autoFocus />}
      {signup ? (
        <>
          <Field label={tr("Họ và tên như trên CCCD")} autoComplete="name" textContentType="name" value={name} onChangeText={setName} autoFocus />
          <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: agree }} onPress={() => setAgree(!agree)} style={{ flexDirection: "row", gap: 12, alignItems: "flex-start" }}>
            <View style={{ width: 24, height: 24, borderRadius: 6, borderWidth: 2, borderColor: agree ? color.primary : color.border, backgroundColor: agree ? color.primary : "transparent", alignItems: "center", justifyContent: "center", marginTop: 1 }}>{agree ? <Icon name="check" size={16} color={color.onPrimary} mono /> : null}</View>
            <Text style={{ flex: 1, fontFamily: font.regular, fontSize: 14.5, lineHeight: 21, color: color.text }}>
              {tr("Tôi đồng ý")} <Text style={{ fontFamily: font.semibold, color: color.primaryDeep }} onPress={() => Linking.openURL("http://103.167.88.194:8090/api/v1/public/legal/terms")}>{tr("Điều khoản sử dụng")}</Text> {tr("và")} <Text style={{ fontFamily: font.semibold, color: color.primaryDeep }} onPress={() => Linking.openURL("http://103.167.88.194:8090/api/v1/public/legal/privacy")}>{tr("Chính sách bảo mật")}</Text> {tr("của GoAn.")}
            </Text>
          </Pressable>
          <P muted>{tr("Tài khoản chỉ nhận chuyến sau khi GoAn xác minh hồ sơ, gọi video và bạn làm thủ tục tại văn phòng.")}</P>
        </>
      ) : null}
      {error ? <Text accessibilityRole="alert" style={{ color: color.danger, fontFamily: font.semibold, fontSize: 14.5 }}>{error}</Text> : null}
    </Screen>
  );
}
