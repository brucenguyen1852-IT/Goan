import { useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import { Appear, Button, DEMO, DEMO_START, ERRAND_NAME, Field, H1, Icon, KV, Note, P, Screen, Section, StopDot, color, font, formatKm, formatTime, formatVnd, reversePlace, RoundingLine, tap, tr, type, uuid, type ErrandEstimate, type ErrandType, type TripCreateResponse } from "@goan/mobile";
import { api } from "@/api";
import { AgainLine } from "@/again";
import { useRider, type Place } from "@/store";

const TYPES: ErrandType[] = ["inspection", "maintenance", "wash", "charging"];
const OPEN = 7, CLOSE = 17;

/** Mốc hẹn 30 phút một trong giờ gara mở cửa, sớm nhất sau 40 phút. */
function slotsFor(day: 0 | 1, open: number, close: number): Date[] {
  const out: Date[] = [];
  for (let m = open * 60; m < close * 60; m += 30) {
    const d = new Date();
    d.setDate(d.getDate() + day);
    d.setHours(Math.floor(m / 60), m % 60, 0, 0);
    if (d.getTime() >= Date.now() + 40 * 60000) out.push(d);
  }
  return out;
}

const line = (p: Place) => (p.name && p.address && !p.address.startsWith(p.name) && p.name !== tr("Vị trí hiện tại") ? `${p.name}, ${p.address}` : p.address || p.name);

/** Đưa xe đi việc: chọn việc, chọn nơi, chọn giờ, thấy giá trọn gói rồi mới đặt. */
export default function Errand() {
  const router = useRouter();
  const { pickup: draft, errandStop, errandType, garageToken, vehicle, again, setDraft, resetDraft } = useRider();
  const pickup = draft ?? (DEMO ? DEMO_START : null);
  const [note, setNote] = useState("");
  const [est, setEst] = useState<ErrandEstimate | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [idem] = useState(uuid);
  const open = est?.open_hour ?? OPEN, close = est?.close_hour ?? CLOSE;
  const hour = new Date().getHours();
  const canNow = hour >= open && hour < close;
  const [later, setLater] = useState(!canNow);
  const [day, setDay] = useState<0 | 1>(slotsFor(0, OPEN, CLOSE).length ? 0 : 1);
  const slots = useMemo(() => slotsFor(day, open, close), [day, open, close]);
  const [slot, setSlot] = useState<Date | null>(null);
  const when = later ? slot ?? slots[0] ?? null : null;

  useEffect(() => {
    setEst(null);
    if (!pickup || !errandStop) return;
    let alive = true;
    setError(null);
    api.post<ErrandEstimate>("/pricing/errand-estimate", { pickup: { lat: pickup.lat, lng: pickup.lng }, stop: { lat: errandStop.lat, lng: errandStop.lng } })
      .then((e) => { if (alive) setEst(e); }).catch((e: Error) => { if (alive) setError(e.message); });
    return () => { alive = false; };
  }, [pickup?.lat, pickup?.lng, errandStop?.lat, errandStop?.lng]);

  async function book() {
    if (!vehicle) return router.push("/vehicle");
    if (!pickup || !errandStop) return;
    setBusy(true);
    setError(null);
    try {
      let from = line(pickup);
      if (!from || from === tr("Vị trí của bạn") || from === tr("Vị trí hiện tại")) {
        const found = await reversePlace(pickup.lat, pickup.lng).catch(() => null);
        if (found) from = [found.name, found.address].filter(Boolean).join(", ");
      }
      const at = { lat: pickup.lat, lng: pickup.lng };
      const res = await api.post<TripCreateResponse>("/trips", {
        pickup: at, pickup_address: from, dropoff: at, dropoff_address: from, restaurant_partner_qr_token: garageToken, rebook_trip_id: again?.tripId ?? null, idempotency_key: idem,
        vehicle: { model: vehicle.model, plate: vehicle.plate, gearbox: vehicle.gearbox },
        scheduled_at: when ? when.toISOString() : null,
        errand: { type: errandType, stop: { lat: errandStop.lat, lng: errandStop.lng }, stop_address: line(errandStop).slice(0, 255), note: note.trim() || null },
      });
      tap("success");
      resetDraft();
      router.replace(when ? "/(tabs)/trips" : `/trip/${res.trip.id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const chip = (on: boolean) => ({ minHeight: 42, paddingHorizontal: 16, borderRadius: 21, justifyContent: "center" as const, alignItems: "center" as const, backgroundColor: on ? color.ink : color.paper, borderWidth: 1, borderColor: on ? color.ink : color.border });
  const chipText = (on: boolean) => ({ fontFamily: font.semibold, fontSize: 15, color: on ? color.paper : color.text });
  const over = est ? Math.max(0, Number(est.distance_km) - Number(est.included_km)) : 0;
  const ready = !!est && !!errandStop && (later ? !!when : canNow);

  return (
    <Screen back footer={
      <>
        <P muted>{tr("Trả tài xế khi nhận lại xe. Phí của gara, trạm bạn chuyển thẳng cho họ.")}</P>
        <Button title={!errandStop ? tr("Chọn nơi làm việc") : !vehicle ? tr("Thêm xe của bạn") : est ? tr("Đặt với giá {0}", formatVnd(est.breakdown.final_fare)) : tr("Đang tính giá…")}
          disabled={!!errandStop && !!vehicle && !ready} loading={busy} onPress={() => (!errandStop ? router.push({ pathname: "/search", params: { k: "errand" } }) : book())} />
      </>
    }>
      <View style={{ gap: 4 }}>
        <H1>{tr("Đưa xe đi việc")}</H1>
        <P muted>{tr("Tài xế tới lấy xe, đưa đi làm rồi trả về tận chỗ. Bạn khỏi phải nghỉ làm.")}</P>
      </View>

      <View accessibilityRole="radiogroup" style={{ flexDirection: "row", gap: 7 }}>
        {TYPES.map((k) => {
          const on = errandType === k;
          return (
            <Pressable key={k} accessibilityRole="radio" accessibilityState={{ checked: on }} onPress={() => { tap(); setDraft({ errandType: k }); }} style={[chip(on), { flex: 1, paddingHorizontal: 0 }]}>
              <Text numberOfLines={1} style={[chipText(on), { fontSize: 14 }]}>{ERRAND_NAME[k]}</Text>
            </Pressable>
          );
        })}
      </View>

      <Section>
        <PlaceLine kind="pickup" label={tr("Lấy và trả xe tại")} value={pickup ? line(pickup) : null} empty={tr("Chọn chỗ lấy xe")} onPress={() => router.push({ pathname: "/search", params: { k: "pickup" } })} />
        <PlaceLine kind="dropoff" label={tr("Nơi làm việc")} value={errandStop ? line(errandStop) : null} empty={tr("Chọn gara, trạm đăng kiểm")} onPress={() => router.push({ pathname: "/search", params: { k: "errand" } })} last />
      </Section>

      <View style={{ flexDirection: "row", gap: 8 }}>
        <Pressable accessibilityRole="button" accessibilityState={{ selected: !later, disabled: !canNow }} disabled={!canNow} onPress={() => { tap(); setLater(false); }} style={[chip(!later), !canNow && { opacity: 0.45 }]}><Text style={chipText(!later)}>{tr("Đi ngay")}</Text></Pressable>
        {slotsFor(0, open, close).length ? <Pressable accessibilityRole="button" accessibilityState={{ selected: later && day === 0 }} onPress={() => { tap(); setLater(true); setDay(0); setSlot(null); }} style={chip(later && day === 0)}><Text style={chipText(later && day === 0)}>{tr("Hôm nay")}</Text></Pressable> : null}
        <Pressable accessibilityRole="button" accessibilityState={{ selected: later && day === 1 }} onPress={() => { tap(); setLater(true); setDay(1); setSlot(null); }} style={chip(later && day === 1)}><Text style={chipText(later && day === 1)}>{tr("Ngày mai")}</Text></Pressable>
      </View>
      {later ? (
        <Appear>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
            {slots.map((d) => {
              const on = when?.getTime() === d.getTime();
              return <Pressable key={d.getTime()} accessibilityRole="button" accessibilityState={{ selected: on }} onPress={() => { tap(); setSlot(d); }} style={chip(on)}><Text style={chipText(on)}>{formatTime(d.toISOString())}</Text></Pressable>;
            })}
          </ScrollView>
        </Appear>
      ) : null}
      {!canNow ? <P muted>{tr("Nhận việc từ {0} giờ đến {1} giờ, theo giờ mở cửa của gara và trạm.", open, close)}</P> : null}

      <Field label={tr("Dặn tài xế (không bắt buộc)")} value={note} onChangeText={setNote} maxLength={300} placeholder={tr("Ví dụ: giấy tờ xe ở hộc ghế phụ, đã hẹn 9 giờ")} />

      {est ? (
        <Section title={tr("Giá trọn gói")}>
          <KV k={tr("Cả đi và về trong {0}, chờ {1} phút", formatKm(est.included_km), est.free_wait_minutes)} v={formatVnd(est.breakdown.base_fee)} />
          {over > 0 ? <KV k={tr("Thêm {0}", formatKm(over))} v={formatVnd(est.breakdown.distance_fee)} /> : null}
          <RoundingLine amount={Number(est.breakdown.rounding ?? 0)} />
          <KV k={tr("Tổng cho {0}", formatKm(est.distance_km))} v={formatVnd(est.breakdown.final_fare)} total />
          <P muted>{tr("Chờ quá {0} phút: {1}/phút, tối đa {2} phút. Tài xế đón xa hơn 5 km cộng 20.000đ.", est.free_wait_minutes, formatVnd(est.wait_fee_per_minute), est.max_wait_minutes)}</P>
        </Section>
      ) : null}
      <AgainLine />
      {!vehicle ? <Note tone="warning">{tr("Thêm xe của bạn trước khi đặt để tài xế tìm đúng xe.")}</Note> : null}
      {error ? <Note tone="danger">{error}</Note> : null}
    </Screen>
  );
}

function PlaceLine({ kind, label, value, empty, onPress, last }: { kind: "pickup" | "dropoff"; label: string; value: string | null; empty: string; onPress: () => void; last?: boolean }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={`${label}: ${value ?? empty}`} onPress={onPress} style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", gap: 12, minHeight: 62, paddingVertical: 10, borderBottomWidth: last ? 0 : 1, borderBottomColor: color.line, opacity: pressed ? 0.6 : 1 })}>
      <StopDot kind={kind} />
      <View style={{ flex: 1 }}>
        <Text style={type.caption}>{label}</Text>
        <Text numberOfLines={1} style={[type.bodyStrong, !value && { color: color.primaryDeep }]}>{value ?? empty}</Text>
      </View>
      <Icon name="chevron-right" size={18} color={color.muted} />
    </Pressable>
  );
}
