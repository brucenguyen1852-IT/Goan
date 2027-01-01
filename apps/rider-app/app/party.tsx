import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Alert, Image, Linking, Pressable, Share, Text, View } from "react-native";
import {
  Button, Card, Empty, Field, KV, MenuRow, Note, Screen, Section, color, dayToIso, font, formatDate, formatTime, formatVnd, lz, normalizePhone,
  tap, tr, type, typeDay, type Party, type PartyDetail, type PartyOffer, type User,
} from "@goan/mobile";
import { api } from "@/api";
import { BankTransfer } from "@/transfer";

const STATE: Record<Party["state"], string> = lz(() => ({
  waiting: tr("Chờ chuyển khoản"), upcoming: tr("Chưa tới giờ"), active: tr("Đang chạy"), spent: tr("Đã dùng hết"), ended: tr("Đã kết thúc"), expired: tr("Hết hạn, chưa trả tiền"), void: tr("Đã huỷ"),
}));
const STEP = 100_000;
const typeTime = (v: string) => { const d = v.replace(/\D/g, "").slice(0, 4); return d.length > 2 ? `${d.slice(0, 2)}:${d.slice(2)}` : d; };
const digits = (v: string) => v.replace(/\D/g, "").slice(0, 9);

export default function PartyScreen() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  return id ? <Detail key={id} id={id} /> : <Start />;
}

function Start() {
  const router = useRouter();
  const [offer, setOffer] = useState<PartyOffer | null>(null);
  const [mine, setMine] = useState<Party[]>([]);
  const [f, setF] = useState({ event_name: "", day: "", time: "18:00", guests: "", name: "", phone: "", company: "" });
  const [cap, setCap] = useState<string | null>(null);
  const [typed, setTyped] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const set = (patch: Partial<typeof f>) => setF((old) => ({ ...old, ...patch }));
  useFocusEffect(useCallback(() => {
    api.get<PartyOffer>("/parties/offer").then((o) => { setOffer(o); setCap((c) => c ?? o.caps[2] ?? o.caps[0] ?? null); }).catch((e: Error) => setError(e.message));
    api.get<Party[]>("/parties").then(setMine).catch(() => undefined);
  }, []));
  useEffect(() => { api.get<User>("/users/me").then((u) => setF((old) => ({ ...old, name: old.name || u.full_name, phone: old.phone || u.phone }))).catch(() => undefined); }, []);

  if (sent) {
    return (
      <Screen back title={tr("Gói tiệc")} footer={<Button title={tr("Về trang chủ")} onPress={() => router.replace("/(tabs)")} />}>
        <Empty illo="chat" title={tr("Đã nhận yêu cầu. GoAn sẽ gọi cho bạn để chốt gói.")} />
      </Screen>
    );
  }
  if (!offer) return <Screen back title={tr("Gói tiệc")}>{error ? <Note tone="danger">{error}</Note> : null}</Screen>;

  const low = Number(offer.budget_min), high = Number(offer.budget_max);
  const wish = Math.ceil((Number(f.guests) * Number(cap)) / 2 / STEP) * STEP;
  const budget = typed ?? String(Math.min(high, Math.max(low, wish)));

  async function submit() {
    const day = dayToIso(f.day);
    const time = /^([01]\d|2[0-3]):[0-5]\d$/.test(f.time) ? f.time : null;
    if (f.event_name.trim().length < 2) return setError(tr("Nhập tên tiệc."));
    if (!day) return setError(tr("Nhập đủ ngày, tháng, năm, ví dụ 15/08/2027."));
    if (!time) return setError(tr("Nhập giờ bắt đầu, ví dụ 18:00."));
    if (Number(budget) < low || Number(budget) > high) return setError(tr("Ngân sách từ {0} tới {1}.", formatVnd(low), formatVnd(high)));
    if (!offer!.open && (f.name.trim().length < 2 || !normalizePhone(f.phone))) return setError(tr("Nhập tên và số điện thoại để GoAn gọi lại."));
    setBusy(true);
    setError(null);
    const body = { event_name: f.event_name.trim(), event_at: `${day}T${time}:00+07:00`, guests: Number(f.guests) || null, cap, budget };
    try {
      if (offer!.open) router.push({ pathname: "/party", params: { id: (await api.post<PartyDetail>("/parties", body, { idempotent: true })).id } });
      else {
        await api.post("/parties/request", { ...body, name: f.name.trim(), phone: f.phone, company: f.company.trim() || null }, { idempotent: true });
        setSent(true);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen back title={tr("Gói tiệc")} footer={<>{error ? <Note tone="danger">{error}</Note> : null}<Button title={offer.open ? tr("Mua gói {0}", formatVnd(budget || 0)) : tr("Gửi yêu cầu")} loading={busy} onPress={submit} /></>}>
      {mine.length ? (
        <Section title={tr("Tiệc của bạn")}>
          {mine.map((p, i) => <MenuRow key={p.id} icon="party" title={p.event_name} subtitle={p.state === "waiting" || p.state === "expired" ? STATE[p.state] : tr("{0}, còn {1}", STATE[p.state], formatVnd(p.left))} onPress={() => router.push({ pathname: "/party", params: { id: p.id } })} last={i === mine.length - 1} />)}
        </Section>
      ) : null}
      <Text style={type.body}>{tr("Trả trước một lần để khách của bạn về nhà an toàn.")}</Text>
      <Field label={tr("Tên tiệc")} value={f.event_name} onChangeText={(event_name) => set({ event_name })} maxLength={80} placeholder={tr("Ví dụ: Tất niên phòng kế toán")} />
      <View style={{ flexDirection: "row", gap: 10 }}>
        <View style={{ flex: 3 }}><Field label={tr("Ngày")} value={f.day} onChangeText={(v) => set({ day: typeDay(v) })} keyboardType="number-pad" placeholder={tr("ngày/tháng/năm")} /></View>
        <View style={{ flex: 2 }}><Field label={tr("Giờ bắt đầu")} value={f.time} onChangeText={(v) => set({ time: typeTime(v) })} keyboardType="number-pad" placeholder="18:00" /></View>
      </View>
      <Field label={tr("Số khách")} value={f.guests} onChangeText={(v) => set({ guests: digits(v).slice(0, 4) })} keyboardType="number-pad" placeholder="30" />
      <View style={{ gap: 6 }}>
        <Text style={{ fontFamily: font.medium, fontSize: 14, color: color.muted }}>{tr("Trả tối đa mỗi chuyến")}</Text>
        <View accessibilityRole="radiogroup" accessibilityLabel={tr("Trả tối đa mỗi chuyến")} style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
          {offer.caps.map((c) => {
            const on = c === cap;
            return (
              <Pressable key={c} accessibilityRole="radio" accessibilityState={{ checked: on }} onPress={() => { tap(); setCap(c); }}
                style={{ flexBasis: "46%", flexGrow: 1, height: 54, borderRadius: 16, borderWidth: 2, borderColor: on ? color.primary : color.line, backgroundColor: on ? color.primarySoft : color.paper, alignItems: "center", justifyContent: "center" }}>
                <Text style={[type.title, on && { color: color.primaryDeep }]}>{formatVnd(c)}</Text>
              </Pressable>
            );
          })}
        </View>
      </View>
      <Text style={type.caption}>{tr("Mỗi khách {0} chuyến. Mã dùng từ trước tiệc {1} giờ tới {2} ngày sau tiệc.", offer.trips_per_guest, offer.hours_before, offer.valid_days)}</Text>
      <Field label={tr("Ngân sách cả tiệc (đồng)")} value={budget.replace(/\B(?=(\d{3})+$)/g, ".")} onChangeText={(v) => setTyped(digits(v))} keyboardType="number-pad" />
      {offer.open ? null : (
        <>
          <Field label={tr("Tên của bạn")} value={f.name} onChangeText={(name) => set({ name })} maxLength={120} />
          <Field label={tr("Số điện thoại")} value={f.phone} onChangeText={(phone) => set({ phone })} keyboardType="phone-pad" />
          <Field label={tr("Công ty (nếu có)")} value={f.company} onChangeText={(company) => set({ company })} maxLength={160} />
        </>
      )}
    </Screen>
  );
}

function Detail({ id }: { id: string }) {
  const router = useRouter();
  const [p, setP] = useState<PartyDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const over = p?.state === "ended" || p?.state === "expired" || p?.state === "void";
  const waiting = p?.state === "waiting";
  useFocusEffect(useCallback(() => {
    if (over) return;
    const load = () => api.get<PartyDetail>(`/parties/${id}`).then((r) => { setP(r); setError(null); }).catch((e: Error) => setError(e.message));
    void load();
    const t = setInterval(load, waiting ? 5000 : 15000);
    return () => clearInterval(t);
  }, [id, over, waiting]));

  const back = () => (router.canGoBack() ? router.back() : router.replace("/party"));
  const share = () => Share.share({ message: tr("Mời bạn về nhà cùng GoAn sau {0}. Mã: {1}. {2}", p!.event_name, p!.code ?? "", p!.link ?? "") }).catch(() => undefined);
  if (!p) return <Screen back onBack={back} title={tr("Gói tiệc")}>{error ? <Note tone="danger">{error}</Note> : null}</Screen>;
  if (p.state === "expired") {
    return (
      <Screen back onBack={back} title={p.event_name}>
        <Empty illo="calendar" title={tr("Gói này hết hạn mà chưa trả tiền.")} />
      </Screen>
    );
  }
  const drop = () => Alert.alert(tr("Bỏ gói này?"), tr("Nếu bạn đã chuyển khoản thì đừng bỏ, tiền sẽ tự khớp sau ít phút."), [
    { text: tr("Đóng"), style: "cancel" },
    { text: tr("Bỏ gói"), style: "destructive", onPress: () => { api.post(`/parties/${id}/drop`).then(back).catch((e: Error) => setError(e.message)); } },
  ]);
  if (waiting) {
    return (
      <Screen back onBack={back} title={tr("Chuyển khoản để hoàn tất")} footer={<Button variant="secondary" title={tr("Bỏ gói")} onPress={drop} />}>
        {error ? <Note tone="danger">{error}</Note> : null}
        {p.transfer ? <BankTransfer o={{ ...p.transfer, amount: p.budget }} /> : <Note>{tr("Gói đang chờ GoAn xác nhận tiền.")}</Note>}
      </Screen>
    );
  }
  const share100 = (v: string) => `${Math.min(100, (Number(v) / Math.max(1, Number(p.budget))) * 100)}%` as const;
  const live = p.state === "active" || p.state === "upcoming";
  return (
    <Screen back onBack={back} title={p.event_name} footer={live ? <Button title={tr("Gửi mã cho khách")} onPress={share} /> : undefined}>
      {error ? <Note tone="danger">{error}</Note> : null}
      {live && p.qr ? (
        <Card style={{ alignItems: "center" }}>
          <Image accessibilityLabel={tr("Mã QR của tiệc")} source={{ uri: p.qr }} style={{ width: 200, height: 200, borderRadius: 12, backgroundColor: "#FFFFFF" }} />
          <Text selectable style={{ fontFamily: font.bold, fontSize: 25, letterSpacing: 2, color: color.text }}>{p.code}</Text>
          <Text style={[type.caption, { textAlign: "center" }]}>{tr("Dùng từ {0} {1} tới hết {2}", formatTime(p.starts_at), formatDate(p.starts_at), formatDate(p.ends_at))}</Text>
        </Card>
      ) : null}
      <Card>
        <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
          <Text style={type.caption}>{live ? tr("Còn lại") : STATE[p.state]}</Text>
          <Text style={type.caption}>{tr("{0} chuyến", p.trips)}</Text>
        </View>
        <Text style={{ fontFamily: font.bold, fontSize: 30, lineHeight: 40, color: color.text }}>{formatVnd(p.left)}</Text>
        <View accessibilityRole="progressbar" accessibilityValue={{ min: 0, max: Number(p.budget), now: Number(p.used) }} style={{ flexDirection: "row", height: 10, borderRadius: 5, overflow: "hidden", backgroundColor: color.field, marginVertical: 4 }}>
          <View style={{ width: share100(p.used), backgroundColor: color.accent }} />
          <View style={{ width: share100(p.held), backgroundColor: color.accent, opacity: 0.45 }} />
        </View>
        <KV k={tr("Ngân sách")} v={formatVnd(p.budget)} />
        <KV k={tr("Đã dùng")} v={formatVnd(p.used)} />
        {Number(p.held) > 0 ? <KV k={tr("Đang giữ cho chuyến đang đi")} v={formatVnd(p.held)} /> : null}
        <KV k={tr("Mỗi chuyến tới")} v={formatVnd(p.cap)} />
      </Card>
      {p.rides.length ? <Card>{p.rides.map((r, i) => <KV key={i} k={r.at ? `${formatTime(r.at)}, ${formatDate(r.at)}` : ""} v={formatVnd(r.amount)} />)}</Card> : null}
      {live && p.poster ? <Button variant="secondary" title={tr("Tờ in có mã QR")} onPress={() => { Linking.openURL(p.poster!).catch(() => undefined); }} /> : null}
    </Screen>
  );
}
