import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { Button, DEMO, DEMO_START, Field, Note, P, Screen, Section, addressAt, color, formatTime, formatVnd, hoursName, tap, tr, type, uuid, type HourlyPackages, type PromotionCheck, type TripCreateResponse } from "@goan/mobile";
import { AgainLine } from "@/again";
import { api } from "@/api";
import { Choice, OtherSheet, PlaceLine, TimeSheet, fullAddress, usePickTime, type Other } from "@/booking";
import { PayRow } from "@/pay";
import { useRider } from "@/store";

const ask = (at: Date | null) => api.get<HourlyPackages>(`/pricing/hourly${at ? `?at=${encodeURIComponent(at.toISOString())}` : ""}`);

export default function Hourly() {
  const router = useRouter();
  const { hours, at } = useLocalSearchParams<{ hours?: string; at?: string }>();
  const { pickup: draft, hireEnd, hireMinutes, partnerToken, promoCode, vehicle, again, payWith, setDraft, resetDraft } = useRider();
  const pickup = draft ?? (DEMO ? DEMO_START : null);
  const [offer, setOffer] = useState<HourlyPackages | null>(null);
  const [promo, setPromo] = useState<PromotionCheck | null>(null);
  const [promoError, setPromoError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [other, setOther] = useState<Other | null>(null);
  const [otherOpen, setOtherOpen] = useState(false);
  const [timeOpen, setTimeOpen] = useState(!!at?.startsWith("pick"));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [idem] = useState(uuid);
  const time = usePickTime(at);
  const { when } = time;
  const chosen = offer?.packages.find((p) => p.minutes === hireMinutes) ?? null;

  useEffect(() => {
    let alive = true;
    ask(when).then((r) => { if (alive) { setOffer(r); setError(null); } }).catch((e: Error) => { if (alive) setError(e.message); });
    return () => { alive = false; };
  }, [when?.getTime()]);

  const sizes = offer?.packages.map((p) => p.minutes);
  useEffect(() => {
    const want = Number(hours) * 60;
    if (!want || !sizes?.length) return;
    setDraft({ hireMinutes: sizes.find((m) => m >= want) ?? sizes[sizes.length - 1]! });
  }, [hours, !!sizes]);

  useEffect(() => {
    setPromo(null);
    setPromoError(null);
    if (!promoCode || !chosen || !offer) return;
    let alive = true;
    api.post<PromotionCheck>("/promotions/check", { code: promoCode, fare: chosen.price, time_band: offer.time_band, hourly: true })
      .then((r) => { if (alive) setPromo(r); })
      .catch((e: Error) => { if (alive) setPromoError(e.message); });
    return () => { alive = false; };
  }, [promoCode, chosen?.price]);

  async function book() {
    if (!vehicle) return router.push("/vehicle");
    if (!pickup || !chosen) return;
    setBusy(true);
    setError(null);
    try {
      const fresh = await ask(when);
      if (fresh.packages.find((p) => p.minutes === chosen.minutes)?.price !== chosen.price) {
        setOffer(fresh);
        throw new Error(tr("Giá vừa đổi theo khung giờ. Xem lại rồi đặt."));
      }
      let from = fullAddress(pickup);
      if (!from || from === tr("Vị trí của bạn") || from === tr("Vị trí hiện tại")) {
        const found = await addressAt(api, pickup.lat, pickup.lng).catch(() => null);
        if (found) from = [found.name, found.address].filter(Boolean).join(", ");
      }
      const end = hireEnd ?? pickup;
      const res = await api.post<TripCreateResponse>("/trips", {
        pickup: { lat: pickup.lat, lng: pickup.lng }, pickup_address: from,
        dropoff: { lat: end.lat, lng: end.lng }, dropoff_address: hireEnd ? fullAddress(hireEnd) : from,
        hourly: { minutes: chosen.minutes, note: note.trim() || null },
        restaurant_partner_qr_token: partnerToken, rebook_trip_id: again?.tripId ?? null, idempotency_key: idem,
        promo_code: promo ? promo.promotion.code : null,
        vehicle: { model: vehicle.model, plate: vehicle.plate, gearbox: vehicle.gearbox },
        passenger_name: other?.name || null, passenger_phone: other?.phone || null,
        scheduled_at: when ? when.toISOString() : null, pay_with: payWith,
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

  const total = chosen ? formatVnd(promo ? promo.fare_after : chosen.price) : "";
  return (
    <Screen back title={tr("Thuê tài xế theo giờ")} footer={
      <>
        {error ?? promoError ? <Note tone="danger">{error ?? promoError}</Note> : null}
        <Button loading={busy} disabled={!!pickup && !!vehicle && (!chosen || (time.later && !when))} onPress={() => (pickup ? book() : router.push({ pathname: "/search", params: { k: "pickup" } }))}
          title={!pickup ? tr("Chọn điểm đón") : !vehicle ? tr("Thêm xe để đặt") : !chosen ? tr("Đang tính giá…") : when ? tr("Hẹn {0}, {1}", formatTime(when.toISOString()), total) : tr("Đặt {0}, {1}", hoursName(chosen.minutes), total)} />
      </>
    }>
      <View accessibilityRole="radiogroup" accessibilityLabel={tr("Số giờ thuê")} style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
        {(offer?.packages ?? [120, 240, 360, 600].map((minutes) => ({ minutes, price: "" }))).map((p) => {
          const on = p.minutes === hireMinutes;
          return (
            <Pressable key={p.minutes} accessibilityRole="radio" accessibilityState={{ checked: on }} accessibilityLabel={`${hoursName(p.minutes)}, ${p.price ? formatVnd(p.price) : tr("Đang tính giá…")}`} onPress={() => { tap(); setDraft({ hireMinutes: p.minutes }); }}
              style={({ pressed }) => ({ flexBasis: "47%", flexGrow: 1, minHeight: 92, borderRadius: 20, padding: 14, justifyContent: "space-between", backgroundColor: on ? color.primarySoft : color.paper, borderWidth: 2, borderColor: on ? color.primary : color.paper, opacity: pressed ? 0.75 : 1 })}>
              <Text style={[type.display, on && { color: color.primaryDeep }]}>{hoursName(p.minutes)}</Text>
              <Text style={[type.title, { fontVariant: ["tabular-nums"] }]}>{p.price ? formatVnd(p.price) : " "}</Text>
            </Pressable>
          );
        })}
      </View>
      {offer ? <P muted>{tr("Quá giờ tính {0} mỗi phút, tối đa {1}.", formatVnd(offer.overtime_per_minute), hoursName(offer.overtime_max_minutes))} {tr("Để tài xế chờ quá {0} phút thì thêm {1} mỗi phút.", offer.wait_free_minutes, formatVnd(offer.wait_fee_per_minute))}</P> : null}

      <Section>
        <PlaceLine kind="pickup" label={tr("Đón tại")} value={pickup ? fullAddress(pickup) : null} empty={tr("Chọn điểm đón")} onPress={() => router.push({ pathname: "/search", params: { k: "pickup" } })} />
        <PlaceLine kind="dropoff" label={tr("Kết thúc tại")} value={hireEnd ? fullAddress(hireEnd) : tr("Về lại chỗ đón")} empty="" onPress={() => router.push({ pathname: "/search", params: { k: "end" } })}
          onClear={hireEnd ? { label: tr("Về lại chỗ đón"), run: () => setDraft({ hireEnd: null }) } : undefined} last />
      </Section>
      <AgainLine />
      <Section>
        <Choice icon="clock" title={tr("Giờ bắt đầu")} value={when ? time.label : tr("Ngay bây giờ")} onPress={() => setTimeOpen(true)} />
        <PayRow when={tr("Trả tài xế khi hết giờ")} />
        <Choice icon="user" title={tr("Người đi")} value={other ? other.name || other.phone : tr("Tôi")} onPress={() => setOtherOpen(true)} />
        <Choice icon="ticket" title={promo && promoCode ? promoCode : tr("Ưu đãi")} value={promo ? `−${formatVnd(promo.discount)}` : promoError ? tr("Không dùng được") : tr("Thêm mã")} bad={!!promoError} onPress={() => router.push({ pathname: "/promotions", params: { pick: "1" } })} onClear={promoCode ? () => setDraft({ promoCode: null }) : undefined} last />
      </Section>
      <Field label={tr("Dặn tài xế")} value={note} onChangeText={setNote} maxLength={300} placeholder={tr("Đưa ba mẹ đi khám")} />
      <TimeSheet {...time} open={timeOpen} onClose={() => setTimeOpen(false)} title={tr("Giờ bắt đầu")} />
      <OtherSheet open={otherOpen} onClose={() => setOtherOpen(false)} value={other} onChange={setOther} />
    </Screen>
  );
}
