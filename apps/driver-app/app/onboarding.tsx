import * as ImagePicker from "expo-image-picker";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState, type ReactNode } from "react";
import { ActivityIndicator, Image, Linking, Pressable, RefreshControl, ScrollView, Text, View } from "react-native";
import { Button, Field, H1, Note, P, Screen, color, font, useSession, tr, lz, locale, Icon, parseTs } from "@goan/mobile";
import { api } from "@/api";
import { uploadImage, uploadOfficePortrait, type DocKind } from "@/upload";

type Status = "none" | "submitted" | "needs_changes" | "video_verified" | "appointment" | "activated" | "rejected";
interface Application {
  status: Status; status_label: string; full_name?: string | null; email?: string | null; license_class?: string | null; area?: string | null;
  staff_note?: string | null; video_call_url?: string | null; appointment_at?: string | null; activated_at?: string | null; office_address: string;
  office_portrait?: "none" | "waiting" | "confirmed"; vneid_verified?: boolean;
}

const SLOTS: { key: DocKind; label: string; hint: string; front?: boolean }[] = lz(() => ([
  { key: "id_front", label: tr("CCCD mặt trước"), hint: tr("Đặt thẳng, đủ 4 góc, không loá") },
  { key: "id_back", label: tr("CCCD mặt sau"), hint: tr("Rõ phần chip và mã QR") },
  { key: "license", label: tr("Giấy phép lái xe"), hint: tr("Mặt có ảnh và hạng bằng") },
  { key: "selfie", label: tr("Ảnh chân dung"), hint: tr("Nhìn thẳng, không đeo kính râm, khẩu trang"), front: true },
]));
const CLASSES = ["B1", "B2", "B", "C1", "C", "D", "E"];
const STEPS: { key: string; label: string }[] = lz(() => ([
  { key: "send", label: tr("Gửi hồ sơ trong app") },
  { key: "video", label: tr("GoAn gọi video xác minh") },
  { key: "office", label: tr("Làm thủ tục tại văn phòng") },
  { key: "code", label: tr("Nhập mã kích hoạt") },
]));
const stepIndex = (s: Status) => (s === "none" || s === "needs_changes" ? 0 : s === "submitted" ? 1 : s === "activated" ? 4 : 2);

/** Đăng ký tài xế: hồ sơ → gọi video → thủ tục tại văn phòng → mã kích hoạt nhân viên đưa tận tay. */
export default function Onboarding() {
  const router = useRouter();
  const [app, setApp] = useState<Application | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const a = await api.get<Application>("/drivers/me/application");
      setApp(a);
      if (a.status === "activated") router.replace("/(tabs)");
    } catch {
      /* giữ trạng thái cũ, kéo xuống để thử lại */
    } finally {
      setLoading(false);
    }
  }, [router]);
  useFocusEffect(useCallback(() => {
    load();
    const t = setInterval(load, 15000); // nhân viên mở cuộc gọi video thì nút Tham gia hiện ra
    return () => clearInterval(t);
  }, [load]));

  if (loading || !app) {
    return <Screen><View style={{ flex: 1, alignItems: "center", justifyContent: "center", paddingTop: 120 }}><ActivityIndicator color={color.primary} /></View></Screen>;
  }
  if (app.status === "none" || app.status === "needs_changes") return <ApplicationForm note={app.status === "needs_changes" ? app.staff_note : null} onDone={setApp} />;
  return <StatusView app={app} reload={load} onChange={setApp} onActivated={(a) => { setApp(a); router.replace("/(tabs)"); }} />;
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

/** Một việc tại văn phòng: biểu tượng, tên việc, và đang tới đâu. */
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
        : <Button variant="secondary" title={tr("Đăng xuất")} onPress={() => useSession.getState().clear()} />
      }
    >
      <ScrollView contentContainerStyle={{ gap: 16, padding: 20, paddingBottom: 32 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await reload(); setRefreshing(false); }} />}>
        <H1>{app.status === "rejected" ? tr("Hồ sơ không được duyệt") : canActivate ? tr("Lên văn phòng để kích hoạt") : tr("Hồ sơ đang chờ xác minh")}</H1>
        {app.status === "rejected" ? <Note tone="danger">{app.staff_note || tr("Liên hệ tổng đài GoAn để biết thêm.")}</Note> : <Progress status={app.status} />}

        {app.video_call_url ? (
          <View style={{ padding: 16, borderRadius: 14, backgroundColor: color.primarySoft, gap: 6 }}>
            <Text style={{ fontFamily: font.semibold, fontSize: 16.5, color: color.text }}>{tr("GoAn đang gọi video xác minh")}</Text>
            <Text style={{ fontFamily: font.regular, fontSize: 14.5, lineHeight: 21, color: color.text }}>{tr("Chuẩn bị CCCD và GPLX bản gốc, ngồi chỗ đủ sáng. Nhân viên sẽ đối chiếu mặt bạn với giấy tờ.")}</Text>
          </View>
        ) : null}

        {app.status === "submitted" && !app.video_call_url ? (
          <P muted>{tr("GoAn đã nhận hồ sơ của")} {app.full_name}{tr(". Nhân viên sẽ gọi video trong giờ hành chính để xác minh. Khi có cuộc gọi, app báo và hiện nút Tham gia ở màn hình này.")}</P>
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

function ApplicationForm({ note, onDone }: { note?: string | null; onDone: (a: Application) => void }) {
  const [f, setF] = useState({ full_name: "", email: "", national_id: "", license_class: "B2", license_number: "", license_years: "", area: "" });
  const [photos, setPhotos] = useState<Partial<Record<DocKind, string>>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (v: string) => setF((p) => ({ ...p, [k]: v }));

  async function shoot(slot: DocKind, front?: boolean) {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) return setError(tr("Cần quyền camera để chụp giấy tờ."));
    const r = await ImagePicker.launchCameraAsync({ quality: 0.7, cameraType: front ? ImagePicker.CameraType.front : ImagePicker.CameraType.back });
    if (!r.canceled && r.assets[0]) setPhotos((p) => ({ ...p, [slot]: r.assets[0]!.uri }));
  }

  async function submit() {
    const nid = f.national_id.replace(/\s/g, "");
    if (f.full_name.trim().split(/\s+/).length < 2) return setError(tr("Nhập họ và tên đầy đủ như trên CCCD."));
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(f.email.trim())) return setError(tr("Email chưa đúng."));
    if (!/^\d{12}$/.test(nid)) return setError(tr("Số CCCD gồm 12 chữ số."));
    if (f.license_number.trim().length < 6) return setError(tr("Nhập số GPLX."));
    const years = Number(f.license_years);
    if (!Number.isInteger(years) || years < 0 || years > 60) return setError(tr("Số năm cầm lái chưa đúng."));
    if (!f.area.trim()) return setError(tr("Chọn khu vực bạn hay chạy."));
    const missing = SLOTS.find((s) => !photos[s.key]);
    if (missing) return setError(tr("Còn thiếu ảnh: {0}.", missing.label));
    setBusy(true);
    setError(null);
    try {
      const refs = await Promise.all(SLOTS.map(async (s) => [s.key, await uploadImage(photos[s.key]!, "document", s.key)] as const));
      onDone(await api.post<Application>("/drivers/me/application", {
        full_name: f.full_name.trim(), email: f.email.trim(), national_id: nid, license_class: f.license_class, license_number: f.license_number.trim(),
        license_years: years, area: f.area.trim(), docs: Object.fromEntries(refs),
      }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen footer={<Button title={tr("Gửi hồ sơ cho GoAn")} loading={busy} onPress={submit} />}>
      <H1>{tr("Đăng ký làm tài xế")}</H1>
      <P muted>{tr("Hồ sơ được nhân viên GoAn xem từng bộ. Sau khi gọi video xác minh, bạn lên văn phòng làm thủ tục và nhận mã kích hoạt.")}</P>
      {note ? <Note tone="danger">{tr("Cần bổ sung:")} {note}</Note> : null}
      <Field label={tr("Họ và tên như trên CCCD")} autoComplete="name" value={f.full_name} onChangeText={set("full_name")} />
      <Field label="Email" keyboardType="email-address" autoCapitalize="none" autoComplete="email" value={f.email} onChangeText={set("email")} />
      <Field label={tr("Số CCCD gắn chip")} keyboardType="number-pad" maxLength={14} value={f.national_id} onChangeText={set("national_id")} />
      <View style={{ gap: 8 }}>
        <Text style={{ fontFamily: font.medium, fontSize: 14, color: color.muted }}>{tr("Hạng GPLX")}</Text>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
          {CLASSES.map((c) => {
            const on = f.license_class === c;
            return (
              <Pressable key={c} accessibilityRole="radio" accessibilityState={{ selected: on }} onPress={() => set("license_class")(c)} style={{ minWidth: 52, height: 40, paddingHorizontal: 14, borderRadius: 20, alignItems: "center", justifyContent: "center", backgroundColor: on ? color.text : color.field }}>
                <Text style={{ fontFamily: font.semibold, fontSize: 14.5, color: on ? color.paper : color.text }}>{c}</Text>
              </Pressable>
            );
          })}
        </View>
      </View>
      <Field label={tr("Số GPLX")} autoCapitalize="characters" value={f.license_number} onChangeText={set("license_number")} />
      <Field label={tr("Số năm cầm lái ô tô")} keyboardType="number-pad" maxLength={2} value={f.license_years} onChangeText={set("license_years")} />
      <Field label={tr("Khu vực hay chạy (VD: Hải Châu, Sơn Trà)")} value={f.area} onChangeText={set("area")} />
      <Text style={{ fontFamily: font.semibold, fontSize: 17, color: color.text, marginTop: 6 }}>{tr("Ảnh giấy tờ")}</Text>
      <View style={{ gap: 8 }}>
        {SLOTS.map((s) => (
          <Pressable key={s.key} accessibilityRole="button" accessibilityLabel={tr("Chụp {0}", s.label)} onPress={() => shoot(s.key, s.front)} style={{ flexDirection: "row", alignItems: "center", gap: 12, minHeight: 68, padding: 10, borderRadius: 12, backgroundColor: photos[s.key] ? color.primarySoft : color.field }}>
            {photos[s.key] ? <Image source={{ uri: photos[s.key] }} style={{ width: 48, height: 48, borderRadius: 8 }} accessibilityIgnoresInvertColors /> : <View style={{ width: 48, height: 48, borderRadius: 8, backgroundColor: color.paper, alignItems: "center", justifyContent: "center" }}><Icon name="camera" size={20} color={color.muted} /></View>}
            <View style={{ flex: 1 }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 15.5, color: color.text }}>{s.label}</Text>
              <Text style={{ fontFamily: font.regular, fontSize: 13, color: color.muted }}>{s.hint}</Text>
            </View>
            <Text style={{ fontFamily: font.medium, fontSize: 14, color: photos[s.key] ? color.primaryDeep : color.muted }}>{photos[s.key] ? tr("Chụp lại") : tr("Chụp")}</Text>
          </Pressable>
        ))}
      </View>
      {error ? <Note tone="danger">{error}</Note> : null}
    </Screen>
  );
}
