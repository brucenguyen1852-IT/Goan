import { useCallback, useEffect, useRef, useState } from "react";
import { BackHandler, Linking, Pressable, Text, TextInput, View } from "react-native";
import { ApiError, API_BASE, type Api } from "./api";
import { HI, mine, NEW_DRIVER, NEW_RIDER } from "./cute";
import { formatPhone, normalizePhone } from "./format";
import { tr } from "./i18n";
import { lastGmail, useSession } from "./session";
import { Icon } from "./Icon";
import { color, font } from "./theme";
import type { OtpRequestResponse, TokenPair } from "./types";
import { Button, Field, H1, Note, P, Screen, tap } from "./ui";

export const TERMS_URL = `${API_BASE}/api/v1/public/legal/terms`;
export const PRIVACY_URL = `${API_BASE}/api/v1/public/legal/privacy`;

interface AuthMethods { email: boolean; sms?: boolean }

export function useAuthMethods(api: Api, first: AuthMethods): { email: boolean; sms?: boolean } {
  const [m, setM] = useState(first);
  useEffect(() => { api.get<AuthMethods>("/auth/methods").then(setM).catch(() => undefined); }, [api]);
  return m;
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

export type CodeChannel = NonNullable<OtpRequestResponse["channel"]>;

export async function sendPhoneCode(api: Api, phone: string): Promise<{ code: string; via?: CodeChannel }> {
  const r = await api.post<OtpRequestResponse>("/auth/request-otp", { phone });
  return { code: __DEV__ && r.debug_otp ? r.debug_otp : "", via: r.channel };
}

export type AuthMethod = "phone" | "gmail";

export function AgreeLine({ onDark }: { onDark?: boolean }) {
  const link = { fontFamily: font.semibold, color: onDark ? "#FFFFFF" : color.primaryDeep, textDecorationLine: "underline" } as const;
  return (
    <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 19, textAlign: "center", color: onDark ? "#C3D0DD" : color.muted }}>
      {onDark ? tr("Khi tiếp tục, bạn đồng ý với") : tr("Khi tạo tài khoản, bạn đồng ý với")} <Text accessibilityRole="link" style={link} onPress={() => Linking.openURL(TERMS_URL)}>{tr("Điều khoản sử dụng")}</Text> {tr("và")} <Text accessibilityRole="link" style={link} onPress={() => Linking.openURL(PRIVACY_URL)}>{tr("Chính sách bảo mật")}</Text>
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
            <View key={i} style={{ flex: 1, borderRadius: 14, borderWidth: on ? 2 : 1.5, borderColor: on ? color.primary : color.disabled, backgroundColor: color.paper, alignItems: "center", justifyContent: "center" }}>
              <Text style={{ fontFamily: font.bold, fontSize: 25, color: color.text }}>{value[i] ?? ""}</Text>
            </View>
          );
        })}
      </View>
      <TextInput accessibilityLabel={label} autoFocus caretHidden keyboardType="number-pad" inputMode="numeric" textContentType="oneTimeCode" autoComplete={sms ? "sms-otp" : "one-time-code"} maxLength={6} value={value}
        onFocus={() => setFocus(true)} onBlur={() => setFocus(false)} onChangeText={(v) => onChange(v.replace(/\D/g, ""))}
        style={{ position: "absolute", left: 0, right: 0, top: 0, bottom: 0, color: "transparent", backgroundColor: "transparent", fontSize: 17 }} />
    </View>
  );
}

function TextLink({ title, onPress }: { title: string; onPress: () => void }) {
  return <Pressable accessibilityRole="button" hitSlop={8} onPress={onPress} style={{ minHeight: 36, justifyContent: "center", alignSelf: "flex-start" }}><Text style={{ fontFamily: font.semibold, fontSize: 15, color: color.primaryDeep }}>{title}</Text></Pressable>;
}

export type AuthMode = "signup" | "login";

interface Known { ticket?: string; known_name?: string | null; known_phone?: string | null }

const callName = (full: string) => full.trim().split(/\s+/).pop() ?? "";

export function AuthFlow({ api, role, mode, start }: { api: Api; role: "rider" | "driver"; mode: AuthMode; start: AuthMethod }) {
  const driver = role === "driver";
  const can = useAuthMethods(api, { email: true });
  const [step, setStep] = useState<"id" | "code" | "hello" | "profile" | "phoneCode">("id");
  const [method, setMethod] = useState<AuthMethod>(start);
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [otp, setOtp] = useState("");
  const [phoneOtp, setPhoneOtp] = useState("");
  const [known, setKnown] = useState<Known>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [wait, startWait] = useCooldown();
  const [via, setVia] = useState<CodeChannel | undefined>();
  const sentTo = useRef("");
  const gmail = method === "gmail" && can.email;
  const number = normalizePhone(phone);

  const go = useCallback((to: typeof step) => { setError(null); setStep(to); }, []);
  const goBack = useCallback(() => {
    if (step === "phoneCode") { setPhoneOtp(""); return go("profile"); }
    if (step === "profile" && known.known_name) return go("hello");
    setOtp("");
    go("id");
  }, [step, known, go]);
  useEffect(() => {
    if (step === "id") return;
    const sub = BackHandler.addEventListener("hardwareBackPress", () => { goBack(); return true; });
    return () => sub.remove();
  }, [step, goBack]);

  async function run(job: () => Promise<void>, failed?: (e: ApiError) => boolean | void) {
    setBusy(true);
    setError(null);
    try {
      await job();
    } catch (e) {
      if (!(e instanceof ApiError && failed?.(e))) setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const send = (to: "gmail" | "phone", next: "code" | "phoneCode", again: boolean) => {
    if (to === "gmail" && !isGmail(email)) return setError(tr("Nhập địa chỉ Gmail, ví dụ ten@gmail.com."));
    if (to === "phone" && !number) return setError(tr("Số điện thoại gồm 10 chữ số, bắt đầu bằng 0."));
    const target = to === "gmail" ? email.trim().toLowerCase() : number!;
    if (!again && wait > 0 && sentTo.current === target) return go(next);
    void run(async () => {
      const sent = to === "gmail" ? { code: await sendEmailCode(api, email), via: undefined } : await sendPhoneCode(api, number!);
      const code = sent.code;
      setVia(sent.via);
      if (next === "code") setOtp(code); else setPhoneOtp(code);
      sentTo.current = target;
      startWait();
      setStep(next);
    });
  };

  useEffect(() => { if (mode === "login") void lastGmail.get().then((g) => { if (g) setEmail((old) => old || g); }); }, [mode]);

  const finish = (t: TokenPair) => { if (gmail) void lastGmail.set(email.trim().toLowerCase()); return useSession.getState().setTokens(t.access_token, t.refresh_token, number ?? undefined); };

  const enter = (code: string, person?: { full_name: string; accept_terms: true }) => run(async () => {
    await finish(await api.post<TokenPair>(gmail ? "/auth/email/verify" : "/auth/verify-otp", { ...(gmail ? { email: email.trim() } : { phone: number }), otp: code, role, ...person }));
  }, (e) => {
    if (e.code === "signup_required") {
      const k = (e.details ?? {}) as Known;
      if (gmail) sentTo.current = "";
      setKnown(k);
      setName(k.known_name ?? "");
      setStep(k.known_name ? "hello" : "profile");
      return true;
    }
    if (person && e.status !== 401) return;
    setOtp("");
    if (person) setStep("code");
  });

  const signUp = (code?: string) => run(async () => {
    await finish(await api.post<TokenPair>("/auth/email/signup", { ticket: known.ticket, full_name: name.trim(), accept_terms: true, ...(code ? { phone: number, phone_otp: code } : {}) }));
  }, (e) => {
    setPhoneOtp("");
    if (e.code === "signup_expired") { setOtp(""); sentTo.current = ""; setStep("id"); }
  });

  const typeCode = (v: string) => {
    if (step === "code") setOtp(v); else setPhoneOtp(v);
    if (error) setError(null);
    if (v.length === 6 && !busy) void (step === "code" ? enter(v) : signUp(v));
  };

  const accept = () => {
    if (!gmail) return void enter(otp, { full_name: name.trim(), accept_terms: true });
    if (known.known_phone) return void signUp();
    go("profile");
  };

  const submitProfile = () => {
    if (driver ? name.trim().split(/\s+/).length < 2 : name.trim().length < 2) return setError(driver ? tr("Nhập họ và tên đầy đủ như trên CCCD.") : tr("Nhập họ tên của bạn."));
    if (gmail) return send("phone", "phoneCode", false);
    void enter(otp, { full_name: name.trim().replace(/\s+/g, " "), accept_terms: true });
  };

  const alert = error ? <Note tone="danger">{error}</Note> : null;

  if (step === "code" || step === "phoneCode") {
    const toGmail = step === "code" && gmail;
    const value = step === "code" ? otp : phoneOtp;
    const target = toGmail ? email.trim() : formatPhone(number ?? phone);
    return (
      <Screen back onBack={goBack} footer={<Button title={step === "phoneCode" ? tr("Xác minh và tạo tài khoản") : tr("Tiếp tục")} loading={busy} disabled={value.length < 6} onPress={() => (step === "code" ? enter(value) : signUp(value))} />}>
        <H1>{step === "phoneCode" ? tr("Xác minh số điện thoại") : tr("Nhập mã 6 số")}</H1>
        <P muted>{toGmail ? tr("Mã đã gửi tới {0}. Không thấy thì xem mục Thư rác.", target) : via === "zalo" ? tr("Mã đã gửi vào Zalo của số {0}. Mở Zalo để xem.", target) : via === "sms" || (!via && can.sms) ? tr("Mã đã gửi qua tin nhắn tới {0}.", target) : can.sms === undefined ? tr("Nhập mã xác minh của số {0}.", target) : tr("Mã của số {0} đang ở chỗ nhân viên GoAn. Liên hệ GoAn để nhận mã.", target)}</P>
        <CodeInput key={step} label={tr("Mã 6 số")} value={value} onChange={typeCode} sms={!toGmail && via !== "zalo"} />
        {alert}
        {wait ? <P muted>{tr("Gửi lại mã sau {0} giây", wait)}</P> : <TextLink title={tr("Gửi lại mã")} onPress={() => { if (!busy) send(toGmail ? "gmail" : "phone", step, true); }} />}
      </Screen>
    );
  }

  if (step === "hello") return (
    <Screen back onBack={goBack} footer={<><AgreeLine /><Button title={driver ? tr("Trở thành GOANer") : tr("Dùng app khách")} loading={busy} onPress={accept} /></>}>
      <View style={{ paddingTop: 16 }}><Icon name={driver ? "steering" : "car"} size={56} /></View>
      <H1>{mine(HI, name).replace("{0}", callName(name))}</H1>
      <P>{driver ? tr("Bạn đã có tài khoản khách GoAn. Bạn muốn trở thành GOANer, nhận chuyến lái hộ và có thêm thu nhập?") : tr("Bạn đang là GOANer. Bạn muốn dùng thêm app khách để đặt người lái hộ?")}</P>
      <P muted>{gmail && !known.known_phone ? tr("GoAn dùng lại tên của bạn. Bạn chỉ cần xác minh số điện thoại.") : tr("GoAn dùng lại tên và số điện thoại đã xác minh, bạn không phải nhập lại.")}</P>
      {alert}
    </Screen>
  );

  if (step === "profile") return (
    <Screen back onBack={goBack} footer={<><AgreeLine /><Button title={gmail ? tr("Tiếp tục") : tr("Tạo tài khoản")} loading={busy} onPress={submitProfile} /></>}>
      <H1>{mode === "login" ? tr("Bạn chưa có tài khoản") : mine(driver ? NEW_DRIVER : NEW_RIDER, email || phone)}</H1>
      <P muted>{gmail ? tr("Điền tên và số điện thoại. GoAn gửi mã để xác minh số này.") : tr("Số điện thoại đã xác minh. Điền tên để tạo tài khoản, Gmail có thể thêm sau.")}</P>
      <Field label={driver ? tr("Họ và tên như trên CCCD") : tr("Họ và tên")} autoComplete="name" textContentType="name" autoCapitalize="words" value={name} onChangeText={setName} autoFocus={!name} onSubmitEditing={gmail ? undefined : submitProfile} />
      {gmail ? <Field label={tr("Số điện thoại")} keyboardType="phone-pad" autoComplete="tel" textContentType="telephoneNumber" placeholder="09xx xxx xxx" value={phone} onChangeText={setPhone} autoFocus={!!name} onSubmitEditing={submitProfile} /> : null}
      {alert}
    </Screen>
  );

  const next = () => send(gmail ? "gmail" : "phone", "code", false);
  const pick = (m: AuthMethod) => { tap(); setMethod(m); setOtp(""); setError(null); };
  return (
    <Screen back footer={<Button title={tr("Tiếp tục")} loading={busy} onPress={next} />}>
      <H1>{mode === "login" ? tr("Đăng nhập") : driver ? tr("Đăng ký làm GOANer") : tr("Đăng ký tài khoản")}</H1>
      {can.email ? (
        <View accessibilityRole="tablist" style={{ flexDirection: "row", backgroundColor: color.field, borderRadius: 16, padding: 4 }}>
          {(["gmail", "phone"] as const).map((m) => (
            <Pressable key={m} accessibilityRole="tab" accessibilityState={{ selected: m === method }} onPress={() => pick(m)}
              style={{ flex: 1, minHeight: 44, borderRadius: 12, alignItems: "center", justifyContent: "center", backgroundColor: m === method ? color.paper : "transparent" }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 15, color: m === method ? color.text : color.muted }}>{m === "gmail" ? "Gmail" : tr("Số điện thoại")}</Text>
            </Pressable>
          ))}
        </View>
      ) : null}
      {gmail
        ? <Field key="gmail" label={tr("Địa chỉ Gmail")} keyboardType="email-address" autoCapitalize="none" autoCorrect={false} autoComplete="email" textContentType="emailAddress" value={email} onChangeText={setEmail} placeholder="ten@gmail.com" autoFocus onSubmitEditing={next} />
        : <Field key="phone" label={tr("Nhập số điện thoại")} keyboardType="phone-pad" autoComplete="tel" textContentType="telephoneNumber" placeholder="09xx xxx xxx" value={phone} onChangeText={setPhone} autoFocus onSubmitEditing={next} />}
      <P muted>{mode === "login" ? tr("GoAn gửi mã 6 số để đăng nhập, không cần mật khẩu.") : gmail ? tr("GoAn gửi mã 6 số vào Gmail, sau đó xác minh số điện thoại của bạn.") : tr("GoAn gửi mã 6 số để xác minh số điện thoại.")}</P>
      {!gmail && can.sms === false ? <Note>{tr("GoAn chưa bật gửi mã tự động. Nhân viên GoAn sẽ đọc mã cho bạn.")}</Note> : null}
      {alert}
    </Screen>
  );
}
