import { useLocalSearchParams } from "expo-router";
import { useEffect, useState } from "react";
import { Alert, Image, Linking, Pressable, Text, View } from "react-native";
import { maskPhone } from "./Account";
import type { Api } from "./api";
import { type CodeChannel, isGmail, sendEmailCode, sendPhoneCode, useAuthMethods, useCooldown } from "./Auth";
import { LangPicker, ThemePicker } from "./display";
import { normalizePhone } from "./format";
import { Icon, type IconName } from "./Icon";
import { tr } from "./i18n";
import { LOGO } from "./logoAssets";
import { color, font, scheme, type } from "./theme";
import { BottomSheet } from "./TripKit";
import type { Company, LegalDoc, Ticket, User } from "./types";
import { Button, Card, Field, Note, P, Row, Screen, Section, Tag, tap } from "./ui";

export function DisplayScreen() {
  const theme = useLocalSearchParams<{ k?: string }>().k === "theme";
  return (
    <Screen back title={theme ? tr("Chế độ sáng, tối") : tr("Ngôn ngữ")}>
      <Section>{theme ? <ThemePicker /> : <LangPicker />}</Section>
    </Screen>
  );
}

export function SecurityScreen({ api, role }: { api: Api; role: "rider" | "driver" }) {
  const { email: gmailOn, sms } = useAuthMethods(api, { email: false });
  const [me, setMe] = useState<User | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sheet, setSheet] = useState<"gmail" | "phone" | null>(null);
  const [value, setValue] = useState("");
  const [sent, setSent] = useState(false);
  const [via, setVia] = useState<CodeChannel | undefined>();
  const [otp, setOtp] = useState("");
  const [sheetError, setSheetError] = useState<string | null>(null);
  const [wait, startWait] = useCooldown();
  useEffect(() => { api.get<User>("/users/me").then(setMe).catch((e: Error) => setError(e.message)); }, [api]);

  async function run(kind: string, job: () => Promise<string>, fail = setError) {
    setBusy(kind);
    fail(null);
    setDone(null);
    try {
      setDone(await job());
    } catch (e) {
      fail((e as Error).message);
    } finally {
      setBusy(null);
    }
  }
  const openSheet = (kind: "gmail" | "phone") => { tap(); setSheet(kind); setValue(kind === "phone" ? me?.phone ?? "" : ""); setSent(false); setOtp(""); setSheetError(null); };
  const sendCode = () => {
    const phone = normalizePhone(value);
    if (sheet === "gmail" ? !isGmail(value) : !phone) return setSheetError(sheet === "gmail" ? tr("Nhập địa chỉ Gmail, ví dụ ten@gmail.com.") : tr("Số điện thoại gồm 10 chữ số, bắt đầu bằng 0."));
    void run("sheet", async () => { const got = sheet === "gmail" ? { code: await sendEmailCode(api, value), via: undefined } : await sendPhoneCode(api, phone!); setOtp(got.code); setVia(got.via); setSent(true); startWait(); return ""; }, setSheetError);
  };
  const confirm = () => {
    if (!/^\d{6}$/.test(otp)) return setSheetError(tr("Mã gồm 6 chữ số."));
    void run("sheet", async () => {
      setMe(sheet === "gmail" ? await api.put<User>("/users/me/login-email", { email: value.trim(), otp }) : await api.post<User>("/users/me/verify-phone", { phone: normalizePhone(value), otp }));
      setSheet(null);
      tap("success");
      return sheet === "gmail" ? tr("Đã liên kết. Lần sau bạn đăng nhập bằng Gmail được.") : tr("Đã xác minh số điện thoại.");
    }, setSheetError);
  };
  const unlink = () => Alert.alert(tr("Huỷ liên kết Gmail?"), tr("Bạn vẫn đăng nhập được bằng số điện thoại."), [
    { text: tr("Giữ lại"), style: "cancel" },
    { text: tr("Huỷ liên kết"), style: "destructive", onPress: () => run("unlink", async () => { setMe(await api.del<User>("/users/me/login-email")); return tr("Đã huỷ liên kết Gmail."); }) },
  ]);
  const logoutOthers = () => Alert.alert(tr("Đăng xuất các máy khác?"), tr("Máy bạn đang cầm vẫn đăng nhập."), [
    { text: tr("Huỷ"), style: "cancel" },
    { text: tr("Đăng xuất"), onPress: () => run("out", async () => { await api.post("/auth/logout-others", {}); return tr("Đã đăng xuất. Máy khác mất quyền truy cập trong tối đa 15 phút."); }) },
  ]);
  const remove = () => Alert.alert(tr("Yêu cầu xoá tài khoản?"), role === "driver" ? tr("CSKH sẽ liên hệ xác nhận, đối soát công nợ và hoàn ký quỹ trước khi xoá.") : tr("CSKH sẽ liên hệ xác nhận trước khi xoá. Voucher, thẻ quà và hạng sẽ mất."), [
    { text: tr("Giữ tài khoản"), style: "cancel" },
    { text: tr("Gửi yêu cầu"), style: "destructive", onPress: () => run("del", async () => {
      const t = await api.post<Ticket>("/support/tickets", { subject: "Yêu cầu xoá tài khoản", category: "other", priority: "normal", body: `${role === "driver" ? "Tài xế" : "Khách"} yêu cầu xoá tài khoản và dữ liệu cá nhân từ mục Đăng nhập và bảo mật.` }, { idempotent: true });
      return tr("Đã gửi yêu cầu {0}. Theo dõi trong mục Hỗ trợ.", t.code);
    }) },
  ]);

  const phoneOk = me?.phone_verified !== false;
  const link = (text: string) => <Text style={{ fontFamily: font.semibold, fontSize: 15, color: color.primaryDeep }}>{text}</Text>;
  return (
    <Screen back title={tr("Đăng nhập và bảo mật")}>
      {error ? <Note tone="danger">{error}</Note> : null}
      {done ? <Note>{done}</Note> : null}
      <Section title={tr("Cách đăng nhập")}>
        <Row icon={<Icon name="phone" size={26} />} title={maskPhone(me?.phone) || " "}
          subtitle={phoneOk ? tr("Đăng nhập bằng mã OTP gửi tới số này") : tr("Chưa xác minh, tài xế và CSKH có thể không gọi được")}
          right={me && !phoneOk ? link(tr("Xác minh")) : undefined} onPress={me && !phoneOk ? () => openSheet("phone") : undefined} />
        <Row icon={<Icon name="mail" size={26} />} title="Gmail" last
          subtitle={me?.login_email ?? (gmailOn ? tr("Chưa liên kết") : tr("GoAn đang hoàn tất kết nối với Gmail"))}
          right={me?.login_email ? <Tag>{tr("Đã liên kết")}</Tag> : gmailOn ? link(tr("Liên kết")) : <Tag tone="grey">{tr("Sắp có")}</Tag>}
          onPress={!me ? undefined : me.login_email ? unlink : gmailOn ? () => openSheet("gmail") : undefined} />
      </Section>
      <Card>
        <Text style={type.title}>{tr("Mất điện thoại hoặc thấy lạ?")}</Text>
        <Text style={type.body}>{tr("Đăng xuất GoAn khỏi mọi máy khác đang dùng tài khoản của bạn.")}</Text>
        <View style={{ marginTop: 6 }}><Button title={tr("Đăng xuất các máy khác")} loading={busy === "out"} onPress={logoutOthers} /></View>
      </Card>
      <Note tone="warning">{tr("Không đưa mã OTP cho bất kỳ ai, kể cả người tự nhận là nhân viên GoAn.")}</Note>
      <Button variant="danger" title={tr("Yêu cầu xoá tài khoản")} loading={busy === "del"} onPress={remove} />

      <BottomSheet open={!!sheet} onClose={() => setSheet(null)} title={sheet === "phone" ? tr("Xác minh số điện thoại") : tr("Liên kết Gmail")}
        note={sent && sheet === "phone" && (via ? via === "console" : sms === false) ? tr("Mã của số {0} đang ở chỗ nhân viên GoAn. Liên hệ GoAn để nhận mã.", value.trim()) : sent && sheet === "phone" && via === "zalo" ? tr("Mã đã gửi vào Zalo của số {0}. Mở Zalo để xem.", value.trim()) : sent ? tr("Nhập mã 6 số vừa gửi tới {0}.", value.trim()) : sheet === "phone" ? tr("Gõ nhầm số thì sửa lại ở đây.") : tr("GoAn gửi mã 6 số vào hộp thư. Không cần mật khẩu Gmail.")}>
        {sent
          ? <Field label={tr("Mã 6 số")} keyboardType="number-pad" autoComplete="one-time-code" maxLength={6} value={otp} onChangeText={setOtp} error={sheetError} autoFocus />
          : <Field label={sheet === "phone" ? tr("Số điện thoại") : tr("Địa chỉ Gmail")} keyboardType={sheet === "phone" ? "phone-pad" : "email-address"} autoCapitalize="none" autoCorrect={false} value={value} onChangeText={setValue} error={sheetError} autoFocus />}
        <Button title={sent ? tr("Xác nhận") : tr("Gửi mã")} loading={busy === "sheet"} onPress={sent ? confirm : sendCode} />
        {sent ? <Button variant="secondary" title={wait ? tr("Gửi lại mã sau {0} giây", wait) : tr("Gửi lại mã")} disabled={wait > 0} onPress={sendCode} /> : null}
      </BottomSheet>
    </Screen>
  );
}

type Kind = "terms" | "privacy";
export function LegalScreen({ api }: { api: Api }) {
  const [kind, setKind] = useState<Kind>("terms");
  const [docs, setDocs] = useState<Partial<Record<Kind, LegalDoc>>>({});
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    (["terms", "privacy"] as const).forEach((k) => api.get<LegalDoc>(`/info/legal/${k}`).then((d) => setDocs((o) => ({ ...o, [k]: d }))).catch((e: Error) => setError(e.message)));
  }, [api]);
  const doc = docs[kind];
  return (
    <Screen back title={tr("Điều khoản và chính sách")}>
      <View accessibilityRole="tablist" style={{ flexDirection: "row", backgroundColor: color.field, borderRadius: 16, padding: 4 }}>
        {(["terms", "privacy"] as const).map((k) => (
          <Pressable key={k} accessibilityRole="tab" accessibilityState={{ selected: k === kind }} onPress={() => { tap(); setKind(k); }}
            style={{ flex: 1, minHeight: 44, borderRadius: 12, alignItems: "center", justifyContent: "center", backgroundColor: k === kind ? color.paper : "transparent" }}>
            <Text style={{ fontFamily: font.semibold, fontSize: 15, color: k === kind ? color.text : color.muted }}>{k === "terms" ? tr("Điều khoản") : tr("Bảo mật")}</Text>
          </Pressable>
        ))}
      </View>
      {error ? <Note tone="danger">{error}</Note> : null}
      {doc ? <P muted>{tr("Cập nhật {0}", doc.updated)}</P> : null}
      {doc?.sections.map((s) => <View key={s.title} style={{ gap: 4 }}><Text accessibilityRole="header" style={type.title}>{s.title}</Text><Text style={type.body}>{s.body}</Text></View>)}
      <View style={{ gap: 4 }}>
        <Text accessibilityRole="header" style={type.title}>{tr("Nguồn dữ liệu")}</Text>
        <Text style={type.body}>{tr("Bản đồ và địa chỉ: © OpenStreetMap, Overture Maps, OpenFreeMap, Google Maps.")}</Text>
        <Text accessibilityRole="link" onPress={() => { Linking.openURL("https://api.met.no/doc/License").catch(() => undefined); }} style={type.body}>{tr("Thời tiết dựa trên dữ liệu của MET Norway (CC BY 4.0)")}</Text>
      </View>
    </Screen>
  );
}

export function CompanyScreen({ api }: { api: Api }) {
  const [c, setC] = useState<Company | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.get<Company>("/info/company").then(setC).catch((e: Error) => setError(e.message)); }, [api]);
  const rows = c ? ([
    ["briefcase", tr("Tên công ty"), c.name], ["file-text", tr("Mã số thuế"), c.tax_code], ["map-pin", tr("Địa chỉ"), c.address],
    ["phone", tr("Tổng đài"), c.hotline, `tel:${c.hotline}`], ["mail", tr("Email"), c.email, `mailto:${c.email}`],
  ] as [IconName, string, string, string?][]).filter((r) => r[2]) : [];
  return (
    <Screen back title={tr("Thông tin công ty")}>
      <View style={{ alignItems: "center", paddingVertical: 12 }}><Image accessibilityLabel="GoAn" source={scheme() === "dark" ? LOGO.fullDark : LOGO.full} style={{ width: 170, height: 178 }} resizeMode="contain" /></View>
      <P>{tr("GoAn là dịch vụ lái hộ: tài xế đã xác minh tới tận nơi, lái chính xe của bạn đưa bạn về nhà.")}</P>
      {error ? <Note tone="danger">{error}</Note> : null}
      {rows.length ? <Section>{rows.map(([icon, k, v, url], i) => <Row key={k} icon={<Icon name={icon} size={24} />} title={v} subtitle={k} last={i === rows.length - 1} onPress={url ? () => { Linking.openURL(url).catch(() => undefined); } : undefined} />)}</Section>
        : c ? <Note>{tr("Thông tin pháp lý đang được cập nhật. Cần liên hệ, mở mục Hỗ trợ.")}</Note> : null}
    </Screen>
  );
}
