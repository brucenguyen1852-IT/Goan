import { useCallback, useEffect, useRef, useState } from "react";
import { BackHandler, Linking, Pressable, Text, TextInput, View } from "react-native";
import { ApiError, API_BASE, type Api } from "./api";
import { formatPhone, normalizePhone } from "./format";
import { tr } from "./i18n";
import { useSession } from "./session";
import { color, font } from "./theme";
import type { OtpRequestResponse, TokenPair } from "./types";
import { Button, Field, H1, Note, P, Screen, tap } from "./ui";

export const TERMS_URL = `${API_BASE}/api/v1/public/legal/terms`;
export const PRIVACY_URL = `${API_BASE}/api/v1/public/legal/privacy`;

interface AuthMethods { email: boolean; sms?: boolean }

export function useAuthMethods(api: Api, first: AuthMethods): { email: boolean; sms: boolean } {
  const [m, setM] = useState(first);
  useEffect(() => { api.get<AuthMethods>("/auth/methods").then(setM).catch(() => undefined); }, [api]);
  return { email: m.email, sms: m.sms !== false };
}

export const useEmailLogin = (api: Api): boolean => useAuthMethods(api, { email: false }).email;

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

export type AuthMethod = "phone" | "gmail";

export function AgreeLine({ onDark }: { onDark?: boolean }) {
  const link = { fontFamily: font.semibold, color: onDark ? "#FFFFFF" : color.primaryDeep, textDecorationLine: "underline" } as const;
  return (
    <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 19, textAlign: "center", color: onDark ? "#C3D0DD" : color.muted }}>
      {onDark ? tr("Khi tiếp tục, bạn đồng ý với") : tr("Khi bấm Tạo tài khoản, bạn đồng ý với")} <Text accessibilityRole="link" style={link} onPress={() => Linking.openURL(TERMS_URL)}>{tr("Điều khoản sử dụng")}</Text> {tr("và")} <Text accessibilityRole="link" style={link} onPress={() => Linking.openURL(PRIVACY_URL)}>{tr("Chính sách bảo mật")}</Text>
    </Text>
  );
}

function CodeInput({ value, onChange, label, sms }: { value: string; onChange: (v: string) => void; label: string; sms: boolean }) {
  const [focus, setFocus] = useState(true);
  return (
    <View style={{ height: 60 }}>
      <View pointerEvents="none" style={{ flexDirection: "row", gap: 8, height: 60 }}>
        {[0, 1, 2, 3, 4, 5].map((i) => {
          const on = focus && i === Math.min(value.length, 5);
          return (
            <View key={i} style={{ flex: 1, borderRadius: 14, borderWidth: on ? 2 : 1, borderColor: on ? color.primary : color.border, backgroundColor: color.paper, alignItems: "center", justifyContent: "center" }}>
              <Text style={{ fontFamily: font.bold, fontSize: 25, color: color.text }}>{value[i] ?? ""}</Text>
            </View>
          );
        })}
      </View>
      <TextInput accessibilityLabel={label} autoFocus caretHidden keyboardType="number-pad" inputMode="numeric" textContentType="oneTimeCode" autoComplete={sms ? "sms-otp" : "one-time-code"} maxLength={6} value={value}
        onFocus={() => setFocus(true)} onBlur={() => setFocus(false)} onChangeText={(v) => onChange(v.replace(/\D/g, ""))}
        style={{ position: "absolute", left: 0, right: 0, top: 0, bottom: 0, color: "transparent", backgroundColor: "transparent", fontSize: 16 }} />
    </View>
  );
}

function TextLink({ title, onPress }: { title: string; onPress: () => void }) {
  return <Pressable accessibilityRole="button" hitSlop={8} onPress={onPress} style={{ minHeight: 36, justifyContent: "center", alignSelf: "flex-start" }}><Text style={{ fontFamily: font.semibold, fontSize: 15, color: color.primaryDeep }}>{title}</Text></Pressable>;
}

export function AuthFlow({ api, role, start }: { api: Api; role: "rider" | "driver"; start: AuthMethod }) {
  const driver = role === "driver";
  const can = useAuthMethods(api, { email: true });
  const [step, setStep] = useState<"id" | "code" | "profile">("id");
  const [method, setMethod] = useState<AuthMethod>(start);
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [otp, setOtp] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [taken, setTaken] = useState(false);
  const [busy, setBusy] = useState(false);
  const [wait, startWait] = useCooldown();
  const sentTo = useRef("");
  const gmail = method === "gmail";
  const number = normalizePhone(phone);
  const target = gmail ? email.trim() : formatPhone(number ?? phone);

  const goBack = useCallback(() => { setStep("id"); setOtp(""); setError(null); setTaken(false); }, []);
  useEffect(() => {
    if (step === "id") return;
    const sub = BackHandler.addEventListener("hardwareBackPress", () => { goBack(); return true; });
    return () => sub.remove();
  }, [step, goBack]);

  const use = (m: AuthMethod) => { setMethod(m); goBack(); };

  async function run(job: () => Promise<void>, failed?: (e: ApiError) => boolean) {
    setBusy(true);
    setError(null);
    setTaken(false);
    try {
      await job();
    } catch (e) {
      if (!(e instanceof ApiError && failed?.(e))) setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const send = (again: boolean) => {
    if (gmail && !isGmail(email)) return setError(tr("Nhập địa chỉ Gmail, ví dụ ten@gmail.com."));
    if (!gmail && !number) return setError(tr("Số điện thoại gồm 10 chữ số, bắt đầu bằng 0."));
    const to = gmail ? email.trim().toLowerCase() : number!;
    if (!again && wait > 0 && sentTo.current === to) { setError(null); return setStep("code"); }
    void run(async () => {
      setOtp(gmail ? await sendEmailCode(api, email) : await sendPhoneCode(api, number!));
      sentTo.current = to;
      startWait();
      setStep("code");
    });
  };

  const enter = (code: string, person?: { full_name: string; accept_terms: true; phone?: string }) => run(async () => {
    const t = await api.post<TokenPair>(gmail ? "/auth/email/verify" : "/auth/verify-otp", { ...(gmail ? { email: email.trim() } : { phone: number }), otp: code, role, ...person });
    await useSession.getState().setTokens(t.access_token, t.refresh_token, number ?? undefined);
  }, (e) => {
    if (e.code === "signup_required") { setStep("profile"); return true; }
    if (person && e.status === 401) { setStep("code"); setOtp(""); }
    else if (!person) setOtp("");
    else setTaken(gmail && e.code === "conflict");
    return false;
  });

  const typeCode = (v: string) => {
    setOtp(v);
    if (error) setError(null);
    if (v.length === 6 && !busy) void enter(v);
  };

  const create = () => {
    if (driver ? name.trim().split(/\s+/).length < 2 : name.trim().length < 2) return setError(driver ? tr("Nhập họ và tên đầy đủ như trên CCCD.") : tr("Nhập họ tên của bạn."));
    if (!number) return setError(tr("Số điện thoại gồm 10 chữ số, bắt đầu bằng 0."));
    void enter(otp, { full_name: name.trim().replace(/\s+/g, " "), accept_terms: true, ...(gmail ? { phone: number } : {}) });
  };

  const alert = error ? <Note tone="danger">{error}</Note> : null;
  const phoneField = (focus: boolean) => <Field label={tr("Số điện thoại")} keyboardType="phone-pad" autoComplete="tel" textContentType="telephoneNumber" placeholder="09xx xxx xxx" value={phone} onChangeText={setPhone} autoFocus={focus} onSubmitEditing={step === "id" ? () => send(false) : undefined} />;

  if (step === "code") return (
    <Screen back onBack={goBack} footer={<Button title={tr("Tiếp tục")} loading={busy} disabled={otp.length < 6} onPress={() => enter(otp)} />}>
      <H1>{tr("Nhập mã 6 số")}</H1>
      <P muted>{gmail ? tr("Mã đã gửi tới {0}. Không thấy thì xem mục Thư rác.", target) : can.sms ? tr("Mã đã gửi qua tin nhắn tới {0}.", target) : tr("GoAn chưa gửi được tin nhắn tới {0}. Nhân viên GoAn sẽ đọc mã cho bạn, hoặc dùng Gmail để nhận mã ngay.", target)}</P>
      <CodeInput label={tr("Mã 6 số")} value={otp} onChange={typeCode} sms={!gmail} />
      {alert}
      {wait ? <P muted>{tr("Gửi lại mã sau {0} giây", wait)}</P> : <TextLink title={tr("Gửi lại mã")} onPress={() => { if (!busy) send(true); }} />}
      {!gmail && can.email ? <TextLink title={tr("Dùng Gmail")} onPress={() => use("gmail")} /> : null}
    </Screen>
  );

  if (step === "profile") return (
    <Screen back onBack={goBack} footer={<><AgreeLine /><Button title={tr("Tạo tài khoản")} loading={busy} onPress={create} /></>}>
      <H1>{driver ? tr("Chào tài xế mới") : tr("Chào bạn mới")}</H1>
      <P muted>{gmail ? tr("Thêm tên và số điện thoại để hai bên gọi được nhau khi đón.") : tr("Còn một bước: cho GoAn biết tên của bạn.")}</P>
      <Field label={driver ? tr("Họ và tên như trên CCCD") : tr("Họ và tên")} autoComplete="name" textContentType="name" autoCapitalize="words" value={name} onChangeText={setName} autoFocus onSubmitEditing={gmail ? undefined : create} />
      {gmail ? phoneField(false) : null}
      {alert}
      {taken ? <TextLink title={tr("Đăng nhập bằng số này")} onPress={() => use("phone")} /> : null}
    </Screen>
  );

  return (
    <Screen back footer={<Button title={tr("Tiếp tục")} loading={busy} onPress={() => send(false)} />}>
      <H1>{gmail ? tr("Nhập Gmail của bạn") : tr("Nhập số điện thoại")}</H1>
      <P muted>{tr("GoAn gửi mã 6 số để xác nhận. Chưa có tài khoản thì tạo luôn ở bước sau.")}</P>
      {gmail
        ? <Field key="gmail" label={tr("Địa chỉ Gmail")} keyboardType="email-address" autoCapitalize="none" autoCorrect={false} autoComplete="email" textContentType="emailAddress" value={email} onChangeText={setEmail} placeholder="ten@gmail.com" autoFocus onSubmitEditing={() => send(false)} />
        : phoneField(true)}
      {!gmail && !can.sms ? <Note tone="warning">{tr("Tin nhắn SMS chưa bật. Dùng Gmail để nhận mã ngay.")}</Note> : null}
      {alert}
      {gmail ? <TextLink title={tr("Dùng số điện thoại")} onPress={() => use("phone")} /> : can.email ? <TextLink title={tr("Dùng Gmail")} onPress={() => use("gmail")} /> : null}
    </Screen>
  );
}
