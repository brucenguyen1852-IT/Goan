import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import { Appear, Button, DEMO, DEMO_START, ERRAND_NAME, Field, KV, Note, P, Screen, Section, color, font, formatDate, formatKm, formatTime, formatVnd, addressAt, RoundingLine, tap, tr, type, uuid, type ErrandEstimate, type ErrandType, type TripCreateResponse } from "@goan/mobile";
import { api } from "@/api";
import { PayRow } from "@/pay";
import { AgainLine } from "@/again";
import { OVERNIGHT, PlaceLine, isNight } from "@/booking";
import { aheadDays, askedTime, dayOffset, useRider, type Place } from "@/store";

const TYPES: ErrandType[] = ["inspection", "maintenance", "wash", "charging"];
const DAYTIME = { open: 7, close: 17 };

function dayOf(at: Date, open: number, close: number): number | null {
  const hour = at.getHours();
  const early = close <= open && hour < close;
  return early || (hour >= open && (close <= open || hour < close)) ? dayOffset(at) - (early ? 1 : 0) : null;
}

function slotsFor(day: number, open: number, close: number, asked?: Date | null): Date[] {
  const out: Date[] = [];
  for (let m = open * 60; m < (close > open ? close : close + 24) * 60; m += 30) {
    const d = new Date();
    d.setDate(d.getDate() + day);
    d.setHours(Math.floor(m / 60), m % 60, 0, 0);
    if (d.getTime() >= Date.now() + 40 * 60000) out.push(d);
  }
  if (!asked || dayOf(asked, open, close) !== day) return out;
  return [asked, ...out.filter((d) => d.getTime() !== asked.getTime())];
}

const line = (p: Place) => (p.name && p.address && !p.address.startsWith(p.name) && p.name !== tr("Vị trí hiện tại") ? `${p.name}, ${p.address}` : p.address || p.name);

export default function Errand() {
  const router = useRouter();
  const { at } = useLocalSearchParams<{ at?: string }>();
  const [asked] = useState(() => askedTime(at));
  const ahead = aheadDays(at);
  const { pickup: draft, errandStop, errandType, errandOvernight, garageToken, vehicle, again, setDraft, payWith, resetDraft } = useRider();
  const pickup = draft ?? (DEMO ? DEMO_START : null);
  const [note, setNote] = useState("");
  const [est, setEst] = useState<ErrandEstimate | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [idem] = useState(uuid);
  const night = errandType === "charging" && errandOvernight;
  const [keySpot, setKeySpot] = useState("");
  const usual = night ? OVERNIGHT : DAYTIME;
  const open = est?.open_hour ?? usual.open, close = est?.close_hour ?? usual.close;
  const hour = new Date().getHours();
  const canNow = night ? isNight(hour) : hour >= open && hour < close;
  const askedDay = asked ? dayOf(asked, open, close) : null;
  const shut = !!asked && askedDay === null;
  const startDay = () => askedDay ?? (slotsFor(0, usual.open, usual.close).length ? 0 : 1);
  const [later, setLater] = useState(!canNow || !!at);
  const [day, setDay] = useState(startDay);
  const slots = useMemo(() => slotsFor(day, open, close, asked), [day, open, close, asked]);
  const [slot, setSlot] = useState(asked);
  const when = later ? slots.find((d) => d.getTime() === slot?.getTime()) ?? slots[0] ?? null : null;

  useEffect(() => {
    setLater(!canNow || !!at);
    setDay(startDay());
    setSlot(asked);
  }, [night]);

  useEffect(() => {
    setEst(null);
    if (!pickup || !errandStop) return;
    let alive = true;
    setError(null);
    api.post<ErrandEstimate>("/pricing/errand-estimate", { pickup: { lat: pickup.lat, lng: pickup.lng }, stop: { lat: errandStop.lat, lng: errandStop.lng }, overnight: night })
      .then((e) => { if (alive) setEst(e); }).catch((e: Error) => { if (alive) setError(e.message); });
    return () => { alive = false; };
  }, [pickup?.lat, pickup?.lng, errandStop?.lat, errandStop?.lng, night]);

  async function book() {
    if (!vehicle) return router.push("/vehicle");
    if (!pickup || !errandStop) return;
    setBusy(true);
    setError(null);
    try {
      let from = line(pickup);
      if (!from || from === tr("Vị trí của bạn") || from === tr("Vị trí hiện tại")) {
        const found = await addressAt(api, pickup.lat, pickup.lng).catch(() => null);
        if (found) from = [found.name, found.address].filter(Boolean).join(", ");
      }
      const at = { lat: pickup.lat, lng: pickup.lng };
      const res = await api.post<TripCreateResponse>("/trips", {
        pickup: at, pickup_address: from, dropoff: at, dropoff_address: from, restaurant_partner_qr_token: garageToken, rebook_trip_id: again?.tripId ?? null, idempotency_key: idem,
        vehicle: { model: vehicle.model, plate: vehicle.plate, gearbox: vehicle.gearbox },
        scheduled_at: when ? when.toISOString() : null, pay_with: payWith,
        errand: { type: errandType, stop: { lat: errandStop.lat, lng: errandStop.lng }, stop_address: line(errandStop).slice(0, 255), note: note.trim() || null, overnight: night, key_spot: night ? keySpot.trim() : null },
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
  const keyed = !night || keySpot.trim().length >= 3;
  const ready = !!est && !!errandStop && keyed && (later ? !!when : canNow);

  return (
    <Screen back title={tr("Đưa xe đi việc")} footer={
      <>
        {error ? <Note tone="danger">{error}</Note> : null}
        <Button title={!errandStop ? (errandType === "charging" ? tr("Chọn trạm sạc") : tr("Chọn nơi làm việc")) : !vehicle ? tr("Thêm xe của bạn") : est && !keyed ? tr("Ghi chỗ để chìa khoá") : est ? tr("Đặt với giá {0}", formatVnd(est.breakdown.final_fare)) : tr("Đang tính giá…")}
          disabled={!!errandStop && !!vehicle && !ready} loading={busy} onPress={() => (!errandStop ? router.push({ pathname: "/search", params: { k: "errand" } }) : book())} />
      </>
    }>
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

      {errandType === "charging" ? (
        <View accessibilityRole="radiogroup" style={{ flexDirection: "row", gap: 8 }}>
          {[false, true].map((k) => (
            <Pressable key={String(k)} accessibilityRole="radio" accessibilityState={{ checked: night === k }} onPress={() => { tap(); setDraft({ errandOvernight: k }); }} style={[chip(night === k), { flex: 1 }]}>
              <Text style={chipText(night === k)}>{k ? tr("Qua đêm") : tr("Ban ngày")}</Text>
            </Pressable>
          ))}
        </View>
      ) : null}

      <Section>
        <PlaceLine kind="pickup" label={tr("Lấy và trả xe tại")} value={pickup ? line(pickup) : null} empty={tr("Chọn chỗ lấy xe")} onPress={() => router.push({ pathname: "/search", params: { k: "pickup" } })} />
        <PlaceLine kind="dropoff" label={errandType === "charging" ? tr("Trạm sạc") : tr("Nơi làm việc")} value={errandStop ? line(errandStop) : null} empty={errandType === "charging" ? tr("Chọn trạm sạc") : tr("Chọn gara, trạm đăng kiểm")} onPress={() => router.push({ pathname: "/search", params: { k: "errand" } })} last />
      </Section>

      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
        <Pressable accessibilityRole="button" accessibilityState={{ selected: !later, disabled: !canNow }} disabled={!canNow} onPress={() => { tap(); setLater(false); }} style={[chip(!later), !canNow && { opacity: 0.45 }]}><Text style={chipText(!later)}>{tr("Đi ngay")}</Text></Pressable>
        {slotsFor(0, open, close, asked).length ? <Pressable accessibilityRole="button" accessibilityState={{ selected: later && day === 0 }} onPress={() => { tap(); setLater(true); setDay(0); setSlot(null); }} style={chip(later && day === 0)}><Text style={chipText(later && day === 0)}>{night ? tr("Tối nay") : tr("Hôm nay")}</Text></Pressable> : null}
        <Pressable accessibilityRole="button" accessibilityState={{ selected: later && day === 1 }} onPress={() => { tap(); setLater(true); setDay(1); setSlot(null); }} style={chip(later && day === 1)}><Text style={chipText(later && day === 1)}>{night ? tr("Tối mai") : tr("Ngày mai")}</Text></Pressable>
        {asked && askedDay && askedDay > 1 ? <Pressable accessibilityRole="button" accessibilityState={{ selected: later && day === askedDay }} onPress={() => { tap(); setLater(true); setDay(askedDay); setSlot(asked); }} style={chip(later && day === askedDay)}><Text style={chipText(later && day === askedDay)}>{formatDate(asked.toISOString())}</Text></Pressable> : null}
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
      {ahead ? <P muted>{tr("Chỉ hẹn trước được {0} ngày.", ahead)}</P> : null}
      {!canNow || shut ? <P muted>{tr("Nhận việc từ {0} giờ đến {1} giờ.", open, close)}</P> : null}

      {night ? <Field label={tr("Chỗ để chìa khoá khi trả xe")} value={keySpot} onChangeText={setKeySpot} maxLength={200} placeholder={tr("Hộp thư cạnh cổng")} /> : null}
      <Field label={tr("Dặn tài xế")} value={note} onChangeText={setNote} maxLength={300} placeholder={tr("Giấy tờ xe ở hộc ghế phụ")} />

      {est ? (
        <Section title={tr("Giá trọn gói")}>
          <KV k={tr("Cả đi và về trong {0}, chờ {1} phút", formatKm(est.included_km), est.free_wait_minutes)} v={formatVnd(est.breakdown.base_fee)} />
          {over > 0 ? <KV k={tr("Thêm {0}", formatKm(over))} v={formatVnd(est.breakdown.distance_fee)} /> : null}
          <RoundingLine amount={Number(est.breakdown.rounding ?? 0)} />
          <KV k={tr("Tổng cho {0}", formatKm(est.distance_km))} v={formatVnd(est.breakdown.final_fare)} total />
          <P muted>{night ? tr("Gồm {0} phút chờ sạc, chưa gồm tiền điện. Bạn trả tài xế lúc giao xe.", est.free_wait_minutes) : tr("Chưa gồm phí của gara, trạm. Chờ quá {0} phút: {1}/phút, tối đa {2} phút. Tài xế đón xa hơn 5 km cộng 20.000đ.", est.free_wait_minutes, formatVnd(est.wait_fee_per_minute), est.max_wait_minutes)}</P>
        </Section>
      ) : null}
      <Section><PayRow when={night ? tr("Trả tài xế lúc giao xe") : undefined} last /></Section>
      <AgainLine />
      {!vehicle ? <Note tone="warning">{tr("Thêm xe của bạn trước khi đặt để tài xế tìm đúng xe.")}</Note> : null}
    </Screen>
  );
}
