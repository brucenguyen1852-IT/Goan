import * as ImagePicker from "expo-image-picker";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { ActivityIndicator, BackHandler, Image, Linking, Pressable, RefreshControl, ScrollView, Text, View } from "react-native";
import { Button, Field, H1, Note, P, Screen, color, font, useSession, tr, lz, locale, Icon, parseTs, type IconName, type User } from "@goan/mobile";
import { api } from "@/api";
import { CccdScan, type CccdInfo } from "@/CccdScan";
import { dropDraft, readDraft, saveDraft, saveGate } from "@/gate";
import { uploadImage, uploadOfficePortrait, type DocKind } from "@/upload";

type Source = "photo" | "vneid";
type Status = "none" | "submitted" | "needs_changes" | "video_verified" | "appointment" | "activated" | "rejected";
interface Application {
  status: Status; status_label: string; full_name?: string | null; email?: string | null; license_class?: string | null; area?: string | null; docs_source?: Source;
  license_number?: string | null; license_years?: number | null; national_id_last4?: string | null; docs_done?: string[];
  staff_note?: string | null; video_call_url?: string | null; appointment_at?: string | null; activated_at?: string | null; office_address: string;
  office_portrait?: "none" | "waiting" | "confirmed"; vneid_verified?: boolean;
}

interface Slot { key: DocKind; label: string; hint: string; from: "camera" | "front" | "library" }
const SLOTS: Record<Source, Slot[]> = lz(() => ({
  photo: [
    { key: "id_front", label: tr("CCCD mặt trước"), hint: tr("Đặt thẳng, đủ 4 góc, không loá"), from: "camera" },
    { key: "id_back", label: tr("CCCD mặt sau"), hint: tr("Rõ phần chip và mã QR"), from: "camera" },
    { key: "license", label: tr("Giấy phép lái xe"), hint: tr("Mặt có ảnh và hạng bằng"), from: "camera" },
    { key: "selfie", label: tr("Ảnh chân dung"), hint: tr("Nhìn thẳng, không đeo kính râm, khẩu trang"), from: "front" },
  ],
  vneid: [
    { key: "id_front", label: tr("Căn cước trong VNeID"), hint: tr("Ảnh màn hình thẻ căn cước, thấy rõ số và họ tên"), from: "library" },
    { key: "license", label: tr("GPLX trong VNeID"), hint: tr("Ảnh màn hình giấy phép lái xe, thấy rõ hạng và số"), from: "library" },
    { key: "selfie", label: tr("Ảnh chân dung"), hint: tr("Nhìn thẳng, không đeo kính râm, khẩu trang"), from: "front" },
  ],
}));
const CLASSES = ["B1", "B2", "B", "C1", "C", "D", "E"];
const STEPS: { key: string; label: string }[] = lz(() => ([
  { key: "send", label: tr("Gửi hồ sơ trong app") },
  { key: "video", label: tr("GoAn gọi video xác minh") },
  { key: "office", label: tr("Làm thủ tục tại văn phòng") },
  { key: "code", label: tr("Nhập mã kích hoạt") },
]));
const stepIndex = (s: Status) => (s === "none" || s === "needs_changes" ? 0 : s === "submitted" ? 1 : s === "activated" ? 4 : 2);

export default function Onboarding() {
  const router = useRouter();
  const [app, setApp] = useState<Application | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async () => {
    try {
      const a = await api.get<Application>("/drivers/me/application");
      setFailed(false);
      setApp(a);
      saveGate(a.status === "activated" ? "ok" : "onboarding");
      if (a.status === "activated") router.replace("/(tabs)");
    } catch {
      setFailed(true);
    }
  }, [router]);
  useFocusEffect(useCallback(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [load]));

  if (!app && failed) return (
    <Screen footer={<><Button title={tr("Thử lại")} onPress={() => { setFailed(false); load(); }} /><Button variant="secondary" title={tr("Đăng xuất")} onPress={() => useSession.getState().clear()} /></>}>
      <H1>{tr("Chưa tải được hồ sơ")}</H1>
      <P muted>{tr("Kiểm tra mạng rồi thử lại.")}</P>
    </Screen>
  );
  if (!app || app.status === "activated") {
    return <Screen><View style={{ flex: 1, alignItems: "center", justifyContent: "center", paddingTop: 120 }}><ActivityIndicator color={color.primary} /></View></Screen>;
  }
  if (app.status === "none" || app.status === "needs_changes") return <ApplicationForm old={app} onDone={setApp} />;
  return <StatusView app={app} reload={load} onChange={setApp} onActivated={(a) => { saveGate("ok"); setApp(a); router.replace("/(tabs)"); }} />;
}

function Progress({ status }: { status: Status }) {
  const at = stepIndex(status);
  return (
    <View style={{ gap: 0, marginVertical: 4 }}>
      {STEPS.map((s, i) => {
        const done = i < at, now = i === at;
        return (
          <View key={s.key} style={{ flexDirection: "row", gap: 12, minHeight: 40 }}>
            <View style={{ alignItems: "center", width: 24 }}>
              <View style={{ width: 24, height: 24, borderRadius: 12, alignItems: "center", justifyContent: "center", backgroundColor: done ? color.primary : now ? color.paper : color.field, borderWidth: now ? 2 : 0, borderColor: color.primary }}>
                {done ? <Icon name="check" size={14} color={color.onPrimary} mono /> : <Text style={{ fontFamily: font.semibold, fontSize: 12, color: now ? color.primaryDeep : color.muted }}>{i + 1}</Text>}
              </View>
              {i < STEPS.length - 1 ? <View style={{ flex: 1, width: 2, backgroundColor: done ? color.primary : color.line }} /> : null}
            </View>
            <Text style={{ flex: 1, paddingTop: 2, fontFamily: now ? font.semibold : font.regular, fontSize: 15, color: done || now ? color.text : color.muted }}>{s.label}</Text>
          </View>
        );
      })}
    </View>
  );
}

function TopRow() {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", minHeight: 32 }}>
      <Text style={{ fontFamily: font.semibold, fontSize: 15, color: color.muted }}>{tr("Đăng ký tài xế")}</Text>
      <Pressable accessibilityRole="button" hitSlop={10} onPress={() => useSession.getState().clear()}><Text style={{ fontFamily: font.semibold, fontSize: 15, color: color.primaryDeep }}>{tr("Đăng xuất")}</Text></Pressable>
    </View>
  );
}

function OfficeTask({ icon, title, note, done, children }: { icon: "camera" | "shield"; title: string; note: string; done: boolean; children?: ReactNode }) {
  return (
    <View style={{ padding: 16, borderRadius: 18, backgroundColor: color.paper, gap: 12 }}>
      <View style={{ flexDirection: "row", gap: 12 }}>
        <Icon name={icon} size={28} />
        <View style={{ flex: 1, gap: 3 }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 16, color: color.text }}>{title}</Text>
          <Text style={{ fontFamily: font.regular, fontSize: 14.5, lineHeight: 21, color: color.muted }}>{note}</Text>
        </View>
        {done ? <View accessibilityLabel={tr("Đã xong")} style={{ width: 26, height: 26, borderRadius: 13, alignItems: "center", justifyContent: "center", backgroundColor: color.positive }}><Icon name="check" size={15} color={color.onColor} mono /></View> : null}
      </View>
      {children}
    </View>
  );
}

function StatusView({ app, reload, onChange, onActivated }: { app: Application; reload: () => Promise<void>; onChange: (a: Application) => void; onActivated: (a: Application) => void }) {
  const router = useRouter();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const canActivate = app.status === "video_verified" || app.status === "appointment";

  async function activate() {
    const c = code.replace(/[\s-]/g, "").toUpperCase();
    if (c.length !== 8) return setError(tr("Mã kích hoạt gồm 8 ký tự, nhân viên GoAn đưa tận tay tại văn phòng."));
    setBusy(true);
    setError(null);
    try {
      onActivated(await api.post<Application>("/drivers/me/activate", { code: c }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const [shooting, setShooting] = useState(false);
  const [photoError, setPhotoError] = useState<string | null>(null);
  const portrait = app.office_portrait ?? "none";

  async function shootPortrait() {
    setPhotoError(null);
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) return setPhotoError(tr("Cần quyền camera để chụp chân dung."));
    const r = await ImagePicker.launchCameraAsync({ quality: 0.7, cameraType: ImagePicker.CameraType.front });
    if (r.canceled || !r.assets[0]) return;
    setShooting(true);
    try {
      onChange(await uploadOfficePortrait<Application>(r.assets[0].uri));
    } catch (e) {
      setPhotoError((e as Error).message);
    } finally {
      setShooting(false);
    }
  }

  const when = app.appointment_at ? parseTs(app.appointment_at).toLocaleString(locale(), { weekday: "long", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" }) : null;
  return (
    <Screen
      scroll={false}
      footer={
        app.video_call_url ? <Button variant="go" title={tr("Tham gia cuộc gọi video")} onPress={() => Linking.openURL(app.video_call_url!)} />
        : canActivate ? <Button title={tr("Kích hoạt tài khoản")} loading={busy} onPress={activate} />
        : <Button variant="secondary" title={tr("Nhắn GoAn hỗ trợ")} onPress={() => router.push("/chat/support")} />
      }
    >
      <ScrollView contentContainerStyle={{ gap: 16, padding: 20, paddingBottom: 32 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await reload(); setRefreshing(false); }} />}>
        <TopRow />
        {app.status === "submitted" ? <View style={{ width: 84, height: 84, borderRadius: 42, alignItems: "center", justifyContent: "center", backgroundColor: color.primarySoft }}><Icon name="clock" size={46} /></View> : null}
        <H1>{app.status === "rejected" ? tr("Hồ sơ không được duyệt") : canActivate ? tr("Lên văn phòng để kích hoạt") : tr("Hồ sơ đang chờ duyệt")}</H1>
        {app.status === "rejected" ? <Note tone="danger">{app.staff_note || tr("Liên hệ tổng đài GoAn để biết thêm.")}</Note> : <Progress status={app.status} />}

        {app.video_call_url ? (
          <View style={{ padding: 16, borderRadius: 14, backgroundColor: color.primarySoft, gap: 6 }}>
            <Text style={{ fontFamily: font.semibold, fontSize: 16.5, color: color.text }}>{tr("GoAn đang gọi video xác minh")}</Text>
            <Text style={{ fontFamily: font.regular, fontSize: 14.5, lineHeight: 21, color: color.text }}>{tr("Chuẩn bị CCCD và GPLX bản gốc, ngồi chỗ đủ sáng. Nhân viên sẽ đối chiếu mặt bạn với giấy tờ.")}</Text>
          </View>
        ) : null}

        {app.status === "submitted" && !app.video_call_url ? (
          <P muted>{tr("GoAn đã nhận hồ sơ của {0}. Nhân viên sẽ gọi video trong giờ hành chính để xác minh. Bạn có thể đóng app, có cuộc gọi GoAn sẽ báo.", app.full_name ?? "")}</P>
        ) : null}

        {canActivate ? (
          <>
            <View style={{ padding: 16, borderRadius: 14, backgroundColor: color.field, gap: 8 }}>
              {when ? <Text style={{ fontFamily: font.semibold, fontSize: 16, color: color.text }}>{tr("Lịch hẹn:")} {when}</Text> : <Text style={{ fontFamily: font.semibold, fontSize: 16, color: color.text }}>{tr("GoAn sẽ gọi điện hẹn lịch")}</Text>}
              <Text style={{ fontFamily: font.regular, fontSize: 14.5, color: color.text }}>{app.office_address}</Text>
              <Text style={{ fontFamily: font.regular, fontSize: 14.5, lineHeight: 21, color: color.muted }}>{tr("Mang CCCD, GPLX bản gốc và điện thoại có VNeID. Xong thủ tục, ký hợp đồng và lái thử, nhân viên đưa bạn mã kích hoạt 8 ký tự, dùng một lần trong 24 giờ.")}</Text>
              {app.staff_note ? <Text style={{ fontFamily: font.medium, fontSize: 14.5, color: color.text }}>{tr("Ghi chú:")} {app.staff_note}</Text> : null}
            </View>
            <OfficeTask icon="shield" title={tr("Đối chiếu giấy tờ qua VNeID")} done={!!app.vneid_verified}
              note={app.vneid_verified ? tr("CCCD và GPLX đã khớp với VNeID.") : tr("Trước khi đến: VNeID đã lên mức 2 và có GPLX trong Ví giấy tờ. Tại văn phòng: mở mã QR định danh cho nhân viên quét. Không đưa mật khẩu hay mã OTP cho ai.")} />
            <OfficeTask icon="camera" title={tr("Ảnh chân dung tại văn phòng")} done={portrait === "confirmed"}
              note={portrait === "confirmed" ? tr("Nhân viên đã xác nhận ảnh của bạn.") : portrait === "waiting" ? tr("Đã gửi ảnh. Nhờ nhân viên xác nhận trên máy của họ.") : tr("Chỉ chụp khi đã ở văn phòng. Nhìn thẳng, đủ sáng, bỏ mũ và kính râm.")}>
              {photoError ? <Note tone="danger">{photoError}</Note> : null}
              {portrait !== "confirmed" ? <Button variant="secondary" title={portrait === "waiting" ? tr("Chụp lại") : tr("Chụp chân dung")} loading={shooting} onPress={shootPortrait} /> : null}
            </OfficeTask>
            <Field label={tr("Mã kích hoạt")} autoCapitalize="characters" autoCorrect={false} maxLength={9} value={code} onChangeText={setCode} error={error} />
          </>
        ) : null}
      </ScrollView>
    </Screen>
  );
}

const AREAS = ["Hải Châu", "Thanh Khê", "Sơn Trà", "Ngũ Hành Sơn", "Liên Chiểu", "Cẩm Lệ", "Hoà Vang"];
const YEARS: { value: number; label: string }[] = lz(() => [{ value: 1, label: tr("Dưới 2 năm") }, { value: 3, label: tr("2 đến 5 năm") }, { value: 6, label: tr("Trên 5 năm") }]);
const yearsChoice = (n?: number | null) => (n == null ? null : n < 2 ? 1 : n <= 5 ? 3 : 6);

function Chips({ label, items, on, onPick, many }: { label: string; items: { key: string; label: string }[]; on: (key: string) => boolean; onPick: (key: string) => void; many?: boolean }) {
  return (
    <View style={{ gap: 8 }}>
      <Text style={{ fontFamily: font.medium, fontSize: 14, color: color.muted }}>{label}</Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
        {items.map((c) => {
          const active = on(c.key);
          return (
            <Pressable key={c.key} accessibilityRole={many ? "checkbox" : "radio"} accessibilityLabel={c.label} accessibilityState={many ? { checked: active } : { selected: active }} onPress={() => onPick(c.key)} style={{ minWidth: 52, height: 44, paddingHorizontal: 15, borderRadius: 22, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: active ? color.primary : color.border, backgroundColor: active ? color.primary : color.paper }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 14.5, color: active ? color.onPrimary : color.text }}>{c.label}</Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

function Steps({ at }: { at: 1 | 2 }) {
  return (
    <View accessibilityLabel={tr("Bước {0} trên 2", at)} style={{ gap: 8 }}>
      <View style={{ flexDirection: "row", gap: 6 }}>{[1, 2].map((i) => <View key={i} style={{ flex: 1, height: 5, borderRadius: 3, backgroundColor: i <= at ? color.accent : color.border }} />)}</View>
      <Text style={{ fontFamily: font.medium, fontSize: 13.5, color: color.muted }}>{tr("Bước {0} trên 2", at)}</Text>
    </View>
  );
}

interface Draft {
  step: 1 | 2; source: Source; refs: Partial<Record<DocKind, string>>; card: CccdInfo | null;
  f: { full_name: string; national_id: string; license_class: string; license_number: string; years: number | null; area: string[] };
}

function ApplicationForm({ old, onDone }: { old: Application; onDone: (a: Application) => void }) {
  const note = old.status === "needs_changes" ? old.staff_note : null;
  const [d, setD] = useState<Draft>(() => readDraft<Draft>() ?? {
    step: 1, source: old.docs_source ?? "photo", refs: {}, card: null,
    f: { full_name: old.full_name ?? "", national_id: "", license_class: old.license_class ?? "B2", license_number: old.license_number ?? "", years: yearsChoice(old.license_years), area: (old.area ?? "").split(",").map((a) => a.trim()).filter((a) => AREAS.includes(a)) },
  });
  const [thumbs, setThumbs] = useState<Partial<Record<DocKind, string>>>({});
  const [sending, setSending] = useState<Partial<Record<DocKind, boolean>>>({});
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { f, source, refs } = d;
  const sent = useRef(false);
  const latest = useRef(source);
  latest.current = source;
  const set = (v: Partial<Draft["f"]>) => { setError(null); setD((p) => ({ ...p, f: { ...p.f, ...v } })); };
  const go = (step: 1 | 2) => { setError(null); setD((p) => ({ ...p, step })); };

  useEffect(() => { if (!sent.current) saveDraft(d); }, [d]);
  useEffect(() => {
    api.get<User>("/users/me").then((u) => setD((p) => (p.f.full_name ? p : { ...p, f: { ...p.f, full_name: u.full_name ?? "" } }))).catch(() => undefined);
  }, []);
  useEffect(() => {
    if (d.step === 1) return;
    const sub = BackHandler.addEventListener("hardwareBackPress", () => { go(1); return true; });
    return () => sub.remove();
  }, [d.step]);

  const slots = SLOTS[source];
  const kept = (k: DocKind) => source === (old.docs_source ?? "photo") && !!old.docs_done?.includes(k);
  const has = (k: DocKind) => !!refs[k] || kept(k);

  function change(next: Source) {
    if (next === source) return;
    setError(null);
    setThumbs((t) => ({ selfie: t.selfie }));
    setD((p) => ({ ...p, source: next, refs: p.refs.selfie ? { selfie: p.refs.selfie } : {} }));
  }

  async function shoot(slot: Slot) {
    setError(null);
    let r: ImagePicker.ImagePickerResult;
    if (slot.from === "library") r = await ImagePicker.launchImageLibraryAsync({ quality: 0.8, mediaTypes: ["images"] });
    else {
      const perm = await ImagePicker.requestCameraPermissionsAsync();
      if (!perm.granted) return setError(tr("Cần quyền camera để chụp giấy tờ. Mở Cài đặt của máy để cho phép."));
      r = await ImagePicker.launchCameraAsync({ quality: 0.7, cameraType: slot.from === "front" ? ImagePicker.CameraType.front : ImagePicker.CameraType.back });
    }
    const uri = r.canceled ? null : r.assets[0]?.uri;
    if (!uri) return;
    setSending((p) => ({ ...p, [slot.key]: true }));
    try {
      const ref = await uploadImage(uri, "document", slot.key);
      if (slot.key !== "selfie" && latest.current !== source) return;
      setThumbs((p) => ({ ...p, [slot.key]: uri }));
      setD((p) => ({ ...p, refs: { ...p.refs, [slot.key]: ref } }));
    } catch (e) {
      setError(`${slot.label}: ${(e as Error).message}`);
    } finally {
      setSending((p) => ({ ...p, [slot.key]: false }));
    }
  }

  function next() {
    if (Object.values(sending).some(Boolean)) return setError(tr("Đợi ảnh tải lên xong đã."));
    const missing = slots.find((s) => !has(s.key));
    if (missing) return setError(tr("Còn thiếu ảnh: {0}.", missing.label));
    go(2);
  }

  async function submit() {
    const nid = f.national_id.replace(/\D/g, "");
    if (f.full_name.trim().split(/\s+/).length < 2) return setError(tr("Nhập họ và tên đầy đủ như trên CCCD."));
    if (!/^\d{12}$/.test(nid) && !(nid === "" && old.national_id_last4)) return setError(tr("Số CCCD gồm 12 chữ số."));
    if (f.license_number.trim().length < 6) return setError(tr("Nhập số GPLX."));
    if (f.years === null) return setError(tr("Chọn số năm cầm lái."));
    if (!f.area.length) return setError(tr("Chọn khu vực bạn hay chạy."));
    setBusy(true);
    setError(null);
    try {
      const a = await api.post<Application>("/drivers/me/application", {
        full_name: f.full_name.trim(), ...(nid ? { national_id: nid } : {}), license_class: f.license_class, license_number: f.license_number.trim(),
        license_years: f.years, area: f.area.join(", ").slice(0, 80), docs: refs, docs_source: source,
        ...(d.card && d.card.national_id === nid ? { date_of_birth: d.card.date_of_birth, address: d.card.address } : {}),
      });
      sent.current = true;
      dropDraft();
      onDone(a);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const needs = note ? <Note tone="danger">{tr("Cần bổ sung:")} {note}</Note> : null;
  const alert = error ? <Note tone="danger">{error}</Note> : null;

  if (d.step === 1) return (
    <Screen footer={<>{alert}<Button title={tr("Tiếp tục")} onPress={next} /></>}>
      <TopRow />
      <Steps at={1} />
      <H1>{tr("Ảnh giấy tờ")}</H1>
      {needs}
      <View accessibilityRole="tablist" style={{ flexDirection: "row", padding: 4, gap: 4, borderRadius: 16, backgroundColor: color.field }}>
        {([["photo", tr("Chụp giấy tờ"), "camera"], ["vneid", tr("Dùng VNeID"), "id-card"]] as [Source, string, IconName][]).map(([key, label, icon]) => {
          const on = source === key;
          return (
            <Pressable key={key} accessibilityRole="tab" accessibilityLabel={label} accessibilityState={{ selected: on }} onPress={() => change(key)} style={{ flex: 1, height: 46, borderRadius: 12, flexDirection: "row", gap: 8, alignItems: "center", justifyContent: "center", backgroundColor: on ? color.paper : "transparent" }}>
              <Icon name={icon} size={19} color={on ? undefined : color.muted} />
              <Text style={{ fontFamily: font.semibold, fontSize: 15, color: on ? color.text : color.muted }}>{label}</Text>
            </Pressable>
          );
        })}
      </View>
      {source === "vneid" ? <P muted>{tr("Mở VNeID, vào Ví giấy tờ, chụp màn hình thẻ căn cước và giấy phép lái xe rồi chọn ảnh ở đây. Máy không cho chụp màn hình thì chuyển sang Chụp giấy tờ. Không đưa mật khẩu hay mã OTP cho ai.")}</P> : null}
      <View style={{ gap: 10 }}>
        {slots.map((s) => {
          const ok = has(s.key), up = sending[s.key], lib = s.from === "library";
          return (
            <Pressable key={s.key} accessibilityRole="button" accessibilityLabel={lib ? tr("Chọn {0}", s.label) : tr("Chụp {0}", s.label)} disabled={up} onPress={() => shoot(s)} style={{ flexDirection: "row", alignItems: "center", gap: 12, minHeight: 76, padding: 12, borderRadius: 16, borderWidth: 1, borderColor: ok ? color.primary : color.border, backgroundColor: color.paper }}>
              {thumbs[s.key] ? <Image source={{ uri: thumbs[s.key] }} style={{ width: 52, height: 52, borderRadius: 10 }} accessibilityIgnoresInvertColors /> : <View style={{ width: 52, height: 52, borderRadius: 10, backgroundColor: color.field, alignItems: "center", justifyContent: "center" }}><Icon name={lib ? "image" : "camera"} size={24} /></View>}
              <View style={{ flex: 1 }}>
                <Text style={{ fontFamily: font.semibold, fontSize: 15.5, color: color.text }}>{s.label}</Text>
                <Text style={{ fontFamily: font.regular, fontSize: 13, color: color.muted }}>{ok ? (lib ? tr("Đã tải lên. Chạm để chọn lại") : tr("Đã tải lên. Chạm để chụp lại")) : s.hint}</Text>
              </View>
              {up ? <ActivityIndicator color={color.primary} /> : ok ? <Icon name="check-circle" size={24} color={color.positive} /> : <Icon name="chevron-right" size={18} color={color.muted} />}
            </Pressable>
          );
        })}
      </View>
    </Screen>
  );

  return (
    <Screen back onBack={() => go(1)} footer={<>{alert}<Button title={tr("Gửi hồ sơ cho GoAn")} loading={busy} onPress={submit} /></>}>
      <Steps at={2} />
      <H1>{tr("Thông tin của bạn")}</H1>
      {needs}
      <Button variant="secondary" title={d.card ? tr("Đã điền từ CCCD. Quét lại") : tr("Quét mã QR trên CCCD để tự điền")} onPress={() => setScanning(true)} />
      <CccdScan open={scanning} onClose={() => setScanning(false)} onRead={(info) => { setD((p) => ({ ...p, card: info, f: { ...p.f, full_name: info.full_name, national_id: info.national_id } })); setScanning(false); setError(null); }} />
      <Field label={tr("Họ và tên như trên CCCD")} autoComplete="name" autoCapitalize="words" value={f.full_name} onChangeText={(v) => set({ full_name: v })} />
      <Field label={tr("Số CCCD gắn chip")} keyboardType="number-pad" maxLength={14} value={f.national_id} onChangeText={(v) => set({ national_id: v })} placeholder={old.national_id_last4 ? tr("Đã có số đuôi {0}, bỏ trống để giữ", old.national_id_last4) : tr("12 chữ số")} />
      <Chips label={tr("Hạng GPLX")} items={CLASSES.map((c) => ({ key: c, label: c }))} on={(k) => f.license_class === k} onPick={(k) => set({ license_class: k })} />
      <Field label={tr("Số GPLX")} autoCapitalize="characters" value={f.license_number} onChangeText={(v) => set({ license_number: v })} />
      <Chips label={tr("Số năm cầm lái ô tô")} items={YEARS.map((y) => ({ key: String(y.value), label: y.label }))} on={(k) => String(f.years) === k} onPick={(k) => set({ years: Number(k) })} />
      <Chips many label={tr("Khu vực hay chạy, chọn một hoặc nhiều")} items={AREAS.map((a) => ({ key: a, label: a }))} on={(k) => f.area.includes(k)} onPick={(k) => set({ area: f.area.includes(k) ? f.area.filter((a) => a !== k) : [...f.area, k] })} />
    </Screen>
  );
}
