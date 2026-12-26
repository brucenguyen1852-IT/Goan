/**
 * Đăng nhập bằng Gmail, dùng chung cho hai app: gõ địa chỉ → mã 6 số trong thư → (Gmail mới) điền thông tin.
 * Nút chỉ hiện khi máy chủ báo đã bật (`/auth/methods`): chưa có hộp thư gửi mã mà vẫn mời bấm là dắt vào ngõ cụt.
 */
import { useEffect, useState } from "react";
import { Linking, Pressable, Text, View } from "react-native";
import { ApiError, API_BASE, type Api } from "./api";
import { normalizePhone } from "./format";
import { Icon } from "./Icon";
import { tr } from "./i18n";
import { useSession } from "./session";
import { color, font } from "./theme";
import type { OtpRequestResponse, TokenPair } from "./types";
import { Button, Field, H1, Note, P, Screen } from "./ui";

export const TERMS_URL = `${API_BASE}/api/v1/public/legal/terms`;
export const PRIVACY_URL = `${API_BASE}/api/v1/public/legal/privacy`;

export function useEmailLogin(api: Api): boolean {
  const [on, setOn] = useState(false);
  useEffect(() => { api.get<{ email: boolean }>("/auth/methods").then((m) => setOn(m.email)).catch(() => undefined); }, [api]);
  return on;
}

export function GmailButton({ onPress }: { onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={({ pressed }) => ({ minHeight: 56, borderRadius: 16, borderWidth: 2, borderColor: color.border, backgroundColor: color.paper, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 10, opacity: pressed ? 0.7 : 1 })}>
      <Icon name="send" size={24} />
      <Text style={{ fontFamily: font.semibold, fontSize: 18, color: color.text }}>{tr("Tiếp tục bằng Gmail")}</Text>
    </Pressable>
  );
}

export function AgreeTerms({ value, onChange }: { value: boolean; onChange: (v: boolean) => void }) {
  const link = { fontFamily: font.semibold, color: color.primaryDeep };
  return (
    <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: value }} onPress={() => onChange(!value)} style={{ flexDirection: "row", gap: 12, alignItems: "flex-start", paddingVertical: 4 }}>
      <View style={{ width: 24, height: 24, borderRadius: 6, borderWidth: 2, borderColor: value ? color.primary : color.border, backgroundColor: value ? color.primary : "transparent", alignItems: "center", justifyContent: "center", marginTop: 1 }}>{value ? <Icon name="check" size={16} color={color.onPrimary} mono /> : null}</View>
      <Text style={{ flex: 1, fontFamily: font.regular, fontSize: 14.5, lineHeight: 21, color: color.text }}>
        {tr("Tôi đồng ý")} <Text style={link} onPress={() => Linking.openURL(TERMS_URL)}>{tr("Điều khoản sử dụng")}</Text> {tr("và")} <Text style={link} onPress={() => Linking.openURL(PRIVACY_URL)}>{tr("Chính sách bảo mật")}</Text> {tr("của GoAn.")}
      </Text>
    </Pressable>
  );
}

export const isGmail = (v: string) => /^[^@\s]+@(gmail|googlemail)\.com$/i.test(v.trim());

/** Gửi mã vào Gmail; trả về mã khi máy chủ chạy chế độ thử. */
export async function sendEmailCode(api: Api, email: string): Promise<string> {
  const r = await api.post<{ debug_otp: string | null }>("/auth/email/request", { email: email.trim() });
  return __DEV__ && r.debug_otp ? r.debug_otp : "";
}

/** Đếm ngược nút gửi lại mã. */
export function useCooldown(): [number, () => void] {
  const [wait, setWait] = useState(0);
  useEffect(() => {
    if (!wait) return;
    const t = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);
  return [wait, () => setWait(30)];
}

export function EmailLogin({ api, role }: { api: Api; role: "rider" | "driver" }) {
  const [step, setStep] = useState<"email" | "code" | "signup">("email");
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [agree, setAgree] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [wait, startWait] = useCooldown();

  async function run(job: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await job();
    } catch (e) {
      if (e instanceof ApiError && e.code === "signup_required") setStep("signup");
      else setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const send = () => {
    if (!isGmail(email)) return setError(tr("Nhập địa chỉ Gmail, ví dụ ten@gmail.com."));
    void run(async () => { setOtp(await sendEmailCode(api, email)); startWait(); setStep("code"); });
  };
  const verify = () => {
    if (!/^\d{6}$/.test(otp)) return setError(tr("Mã gồm 6 chữ số."));
    const p = normalizePhone(phone);
    if (step === "signup") {
      if (name.trim().length < 2) return setError(tr("Nhập họ tên của bạn."));
      if (!p) return setError(tr("Số điện thoại gồm 10 chữ số, bắt đầu bằng 0."));
      if (!agree) return setError(tr("Cần đồng ý điều khoản để tạo tài khoản."));
    }
    void run(async () => {
      const t = await api.post<TokenPair>("/auth/email/verify", { email: email.trim(), otp, role, ...(step === "signup" ? { full_name: name.trim(), phone: p, accept_terms: true } : {}) });
      await useSession.getState().setTokens(t.access_token, t.refresh_token, p ?? undefined);
    });
  };

  if (step === "email") return (
    <Screen back footer={<Button title={tr("Gửi mã vào Gmail")} loading={busy} onPress={send} />}>
      <H1>{tr("Gmail của bạn")}</H1>
      <P muted>{tr("GoAn gửi mã 6 số vào hộp thư. Không cần mật khẩu Gmail.")}</P>
      <Field label={tr("Địa chỉ Gmail")} keyboardType="email-address" autoCapitalize="none" autoCorrect={false} autoComplete="email" textContentType="emailAddress" value={email} onChangeText={setEmail} placeholder="ten@gmail.com" error={error} onSubmitEditing={send} autoFocus />
    </Screen>
  );
  if (step === "code") return (
    <Screen back footer={<><Button title={tr("Xác nhận")} loading={busy} onPress={verify} /><Button variant="secondary" title={wait ? tr("Gửi lại mã sau {0} giây", wait) : tr("Gửi lại mã")} disabled={wait > 0 || busy} onPress={send} /></>}>
      <H1>{tr("Nhập mã 6 số")}</H1>
      <P muted>{tr("Đã gửi tới {0}. Không thấy thư thì xem mục Thư rác.", email.trim())}</P>
      <Field label={tr("Mã trong thư")} keyboardType="number-pad" textContentType="oneTimeCode" autoComplete="one-time-code" maxLength={6} value={otp} onChangeText={setOtp} error={error} autoFocus />
      <Pressable accessibilityRole="button" hitSlop={8} onPress={() => { setStep("email"); setError(null); }}><Text style={{ fontFamily: font.semibold, fontSize: 15, color: color.primaryDeep }}>{tr("Đổi địa chỉ Gmail")}</Text></Pressable>
    </Screen>
  );
  return (
    <Screen back footer={<Button variant="go" title={role === "driver" ? tr("Tạo tài khoản tài xế") : tr("Tạo tài khoản")} loading={busy} onPress={verify} />}>
      <H1>{role === "driver" ? tr("Đăng ký làm tài xế") : tr("Chào mừng đến GoAn")}</H1>
      <P muted>{tr("Gmail {0} đã xác nhận. Thêm vài thông tin nữa là xong.", email.trim())}</P>
      <Field label={role === "driver" ? tr("Họ và tên như trên CCCD") : tr("Họ và tên")} autoComplete="name" textContentType="name" value={name} onChangeText={setName} autoFocus />
      <Field label={tr("Số điện thoại")} keyboardType="phone-pad" autoComplete="tel" textContentType="telephoneNumber" value={phone} onChangeText={setPhone} />
      <P muted>{role === "driver" ? tr("Tài khoản chỉ nhận chuyến sau khi GoAn xác minh hồ sơ, gọi video và bạn làm thủ tục tại văn phòng.") : tr("Tài xế gọi số này khi tới đón bạn.")}</P>
      <AgreeTerms value={agree} onChange={setAgree} />
      {error ? <Note tone="danger">{error}</Note> : null}
    </Screen>
  );
}

/** Mã OTP gửi tới số điện thoại (xác minh số khai lúc đăng ký bằng Gmail). */
export async function sendPhoneCode(api: Api, phone: string): Promise<string> {
  const r = await api.post<OtpRequestResponse>("/auth/request-otp", { phone });
  return __DEV__ && r.debug_otp ? r.debug_otp : "";
}
