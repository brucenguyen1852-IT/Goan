import { useEffect, useState } from "react";
import { Linking, Pressable, Text, View } from "react-native";
import { ApiError, API_BASE, type Api } from "./api";
import { DEMO } from "./demo";
import { formatPhone, normalizePhone } from "./format";
import { Icon } from "./Icon";
import { tr } from "./i18n";
import { useSession } from "./session";
import { color, font } from "./theme";
import type { OtpRequestResponse, TokenPair } from "./types";
import { Button, Field, H1, Note, P, Screen, tap } from "./ui";

export const TERMS_URL = `${API_BASE}/api/v1/public/legal/terms`;
export const PRIVACY_URL = `${API_BASE}/api/v1/public/legal/privacy`;

export function useEmailLogin(api: Api): boolean {
  const [on, setOn] = useState(false);
  useEffect(() => { api.get<{ email: boolean }>("/auth/methods").then((m) => setOn(m.email)).catch(() => undefined); }, [api]);
  return on;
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

export async function sendEmailCode(api: Api, email: string): Promise<string> {
  const r = await api.post<{ debug_otp: string | null }>("/auth/email/request", { email: email.trim() });
  return __DEV__ && r.debug_otp ? r.debug_otp : "";
}

export function useCooldown(): [number, () => void] {
  const [wait, setWait] = useState(0);
  useEffect(() => {
    if (!wait) return;
    const t = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);
  return [wait, () => setWait(30)];
}

export async function sendPhoneCode(api: Api, phone: string): Promise<string> {
  const r = await api.post<OtpRequestResponse>("/auth/request-otp", { phone });
  return __DEV__ && r.debug_otp ? r.debug_otp : "";
}

type Method = "phone" | "gmail";
type Mode = "login" | "signup";

const roleOf = (token: string): string | undefined => {
  try {
    return (JSON.parse(atob(token.split(".")[1]!.replace(/-/g, "+").replace(/_/g, "/"))) as { role?: string }).role;
  } catch {
    return undefined;
  }
};

function MethodTabs({ value, onChange }: { value: Method; onChange: (m: Method) => void }) {
  return (
    <View accessibilityRole="tablist" style={{ flexDirection: "row", padding: 4, gap: 4, borderRadius: 16, backgroundColor: color.field }}>
      {([["phone", tr("Số điện thoại"), "device"], ["gmail", "Gmail", "mail"]] as const).map(([key, label, icon]) => {
        const on = value === key;
        return (
          <Pressable key={key} accessibilityRole="tab" accessibilityState={{ selected: on }} onPress={() => { tap(); onChange(key); }}
            style={{ flex: 1, height: 46, borderRadius: 12, flexDirection: "row", gap: 8, alignItems: "center", justifyContent: "center", backgroundColor: on ? color.paper : "transparent" }}>
            <Icon name={icon} size={19} color={on ? undefined : color.muted} />
            <Text style={{ fontFamily: font.semibold, fontSize: 15.5, color: on ? color.text : color.muted }}>{label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

function TextLink({ title, onPress }: { title: string; onPress: () => void }) {
  return <Pressable accessibilityRole="button" hitSlop={8} onPress={onPress} style={{ minHeight: 36, justifyContent: "center", alignSelf: "flex-start" }}><Text style={{ fontFamily: font.semibold, fontSize: 15, color: color.primaryDeep }}>{title}</Text></Pressable>;
}

export function AuthFlow({ api, role, start }: { api: Api; role: "rider" | "driver"; start: Mode }) {
  const driver = role === "driver";
  const gmailOn = useEmailLogin(api);
  const [mode, setMode] = useState<Mode>(start);
  const [step, setStep] = useState<"form" | "code" | "profile">("form");
  const [method, setMethod] = useState<Method>("phone");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [otp, setOtp] = useState("");
  const [agree, setAgree] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [wait, startWait] = useCooldown();
  const gmail = method === "gmail";
  const signup = mode === "signup";
  const number = normalizePhone(phone);
  const target = gmail ? email.trim() : formatPhone(number ?? phone);

  async function run(job: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await job();
    } catch (e) {
      if (e instanceof ApiError && e.code === "signup_required") setStep("profile");
      else setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function personProblem(): string | null {
    if (driver ? name.trim().split(/\s+/).length < 2 : name.trim().length < 2) return driver ? tr("Nhập họ và tên đầy đủ như trên CCCD.") : tr("Nhập họ tên của bạn.");
    if (!number) return tr("Số điện thoại gồm 10 chữ số, bắt đầu bằng 0.");
    if (!agree) return tr("Cần đồng ý điều khoản để tạo tài khoản.");
    return null;
  }

  const send = () => {
    if (gmail && !isGmail(email)) return setError(tr("Nhập địa chỉ Gmail, ví dụ ten@gmail.com."));
    if (!gmail && !number) return setError(tr("Số điện thoại gồm 10 chữ số, bắt đầu bằng 0."));
    const problem = signup ? personProblem() : null;
    if (problem) return setError(problem);
    void run(async () => {
      setOtp(gmail ? await sendEmailCode(api, email) : await sendPhoneCode(api, number!));
      startWait();
      setStep("code");
    });
  };

  const verify = () => {
    if (!/^\d{6}$/.test(otp)) return setError(tr("Mã gồm 6 chữ số."));
    const fresh = signup || step === "profile";
    const problem = fresh ? personProblem() : null;
    if (problem) return setError(problem);
    void run(async () => {
      const person = fresh ? { full_name: name.trim(), accept_terms: true, ...(gmail ? { phone: number } : {}) } : {};
      const t = await api.post<TokenPair>(gmail ? "/auth/email/verify" : "/auth/verify-otp", { ...(gmail ? { email: email.trim() } : { phone: number }), otp, role, ...person });
      const got = roleOf(t.access_token);
      if (got && got !== role) {
        setStep("form");
        setError(driver
          ? tr("Số {0} đang là tài khoản khách, không dùng cho app tài xế được. Dùng số khác để đăng ký tài xế{1}.", target, DEMO ? " (demo: 0902 000 001)" : "")
          : tr("Số {0} đang là tài khoản tài xế. Dùng số khác cho app khách.", target));
        return;
      }
      await useSession.getState().setTokens(t.access_token, t.refresh_token, number ?? undefined);
    });
  };

  const alert = error ? <Note tone="danger">{error}</Note> : null;
  const nameField = <Field label={driver ? tr("Họ và tên như trên CCCD") : tr("Họ và tên")} autoComplete="name" textContentType="name" value={name} onChangeText={setName} />;
  const phoneField = <Field label={tr("Số điện thoại")} keyboardType="phone-pad" autoComplete="tel" textContentType="telephoneNumber" value={phone} onChangeText={setPhone} />;

  if (step === "code") return (
    <Screen back footer={<><Button title={signup ? tr("Tạo tài khoản") : tr("Đăng nhập")} loading={busy} onPress={verify} /><Button variant="secondary" title={wait ? tr("Gửi lại mã sau {0} giây", wait) : tr("Gửi lại mã")} disabled={wait > 0 || busy} onPress={send} /></>}>
      <H1>{tr("Nhập mã 6 số")}</H1>
      <P muted>{gmail ? tr("Đã gửi tới {0}. Không thấy thư thì xem mục Thư rác.", target) : tr("Đã gửi tới {0}. Mã dùng được trong 5 phút.", target)}</P>
      <Field label={gmail ? tr("Mã trong thư") : tr("Mã OTP")} keyboardType="number-pad" textContentType="oneTimeCode" autoComplete={gmail ? "one-time-code" : "sms-otp"} maxLength={6} value={otp} onChangeText={setOtp} autoFocus />
      {alert}
      <TextLink title={tr("Sửa thông tin đã nhập")} onPress={() => { setStep("form"); setError(null); }} />
    </Screen>
  );

  if (step === "profile") return (
    <Screen back footer={<Button title={tr("Tạo tài khoản")} loading={busy} onPress={verify} />}>
      <H1>{tr("Tạo tài khoản mới")}</H1>
      <P muted>{tr("{0} chưa có tài khoản GoAn. Thêm vài thông tin để đăng ký luôn.", target)}</P>
      {nameField}
      {gmail ? phoneField : null}
      <AgreeTerms value={agree} onChange={setAgree} />
      {alert}
      <TextLink title={tr("Nhập lại mã")} onPress={() => { setStep("code"); setError(null); }} />
    </Screen>
  );

  return (
    <Screen back footer={<Button title={gmail ? tr("Gửi mã vào Gmail") : tr("Nhận mã qua tin nhắn")} loading={busy} onPress={send} />}>
      <H1>{signup ? (driver ? tr("Đăng ký làm tài xế") : tr("Đăng ký tài khoản")) : tr("Đăng nhập")}</H1>
      <P muted>{signup
        ? driver ? tr("Tạo tài khoản trước, rồi gửi giấy tờ để GoAn duyệt.") : tr("Chỉ cần tên và số điện thoại để tài xế gọi khi tới đón.")
        : tr("GoAn gửi mã 6 số để đăng nhập, không cần mật khẩu.")}</P>
      {gmailOn ? <MethodTabs value={method} onChange={(m) => { setMethod(m); setError(null); }} /> : null}
      {signup ? nameField : null}
      {gmail ? <Field label={tr("Địa chỉ Gmail")} keyboardType="email-address" autoCapitalize="none" autoCorrect={false} autoComplete="email" textContentType="emailAddress" value={email} onChangeText={setEmail} placeholder="ten@gmail.com" /> : null}
      {signup || !gmail ? phoneField : null}
      {signup ? <AgreeTerms value={agree} onChange={setAgree} /> : null}
      {alert}
      <TextLink title={signup ? tr("Đã có tài khoản? Đăng nhập") : tr("Chưa có tài khoản? Đăng ký")} onPress={() => { setMode(signup ? "login" : "signup"); setError(null); }} />
    </Screen>
  );
}
