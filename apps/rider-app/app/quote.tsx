import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable, ScrollView, Text, View, useWindowDimensions } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Button, DEMO, DEMO_START, FareBreakdownView, MapButton, RoutePreview, Note, P, TIME_BAND_LABEL, color, formatKm, formatTime, formatVnd, parsePolyline, tap, type, uuid, addressAt, type FareEstimate, type PromotionCheck, type TripCreateResponse, type VoucherLookup, tr, Icon, StopDot } from "@goan/mobile";
import { api } from "@/api";
import { AgainLine } from "@/again";
import { Choice, OtherSheet, TimeSheet, fullAddress, usePickTime, type Other } from "@/booking";
import { PayRow } from "@/pay";
import { useRider } from "@/store";

export default function Quote() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const { pickup: draftPickup, dropoff, partnerToken, promoCode, vehicle, scheduledAt, forOther, again, payWith, partyCode, save, resetDraft, setDraft } = useRider();
  const pickup = draftPickup ?? (DEMO ? DEMO_START : null);
  const [est, setEst] = useState<FareEstimate | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [booking, setBooking] = useState(false);
  const [idem] = useState(uuid);
  const [promo, setPromo] = useState<PromotionCheck | null>(null);
  const [promoError, setPromoError] = useState<string | null>(null);
  const [other, setOther] = useState<Other | null>(null);
  const [otherOpen, setOtherOpen] = useState(forOther);
  const time = usePickTime(scheduledAt);
  const [timeOpen, setTimeOpen] = useState(!!scheduledAt?.startsWith("pick"));
  const { when, later } = time;

  useEffect(() => { if (!promoCode && partyCode) setDraft({ promoCode: partyCode }); }, []);

  useEffect(() => {
    setPromo(null);
    setPromoError(null);
    setError(null);
    if (!promoCode || !est) return;
    let alive = true;
    api.post<PromotionCheck>("/promotions/check", { code: promoCode, fare: est.breakdown.final_fare, distance_km: est.distance_km, time_band: est.time_band })
      .then((r) => {
        if (!alive) return;
        setPromo(r);
        if (r.promotion.kind === "party") save({ partyCode: r.promotion.code }).catch(() => undefined);
      })
      .catch(async (e: Error) => {
        const saved = promoCode === partyCode ? await api.get<VoucherLookup>(`/vouchers/${encodeURIComponent(promoCode)}`).catch(() => null) : null;
        if (!alive) return;
        if (!saved || saved.usable) return setPromoError(e.message);
        setDraft({ promoCode: null });
        if (saved.status !== "upcoming") save({ partyCode: null }).catch(() => undefined);
      });
    return () => { alive = false; };
  }, [promoCode, est?.breakdown.final_fare]);

  useEffect(() => {
    if (!pickup || !dropoff) return;
    let alive = true;
    api.post<FareEstimate>("/pricing/estimate", {
      pickup: { lat: pickup.lat, lng: pickup.lng }, dropoff: { lat: dropoff.lat, lng: dropoff.lng },
      requested_at: when ? when.toISOString() : null,
    }).then((r) => { if (alive) { setEst(r); setError(null); } }).catch((e: Error) => { if (alive) setError(e.message); });
    return () => { alive = false; };
  }, [pickup, dropoff, when?.getTime()]);

  if (!pickup || !dropoff) {
    return (
      <View style={{ flex: 1, backgroundColor: color.paper, padding: 20, paddingTop: 80, gap: 16 }}>
        <P muted>{tr("Chưa có điểm đến. Chọn lại để xem giá.")}</P>
        <Button title={tr("Chọn điểm đến")} onPress={() => router.replace("/search")} />
      </View>
    );
  }

  async function book() {
    if (!vehicle) return router.push("/vehicle");
    setBooking(true);
    setError(null);
    try {
      let from = fullAddress(pickup!);
      if (!from || from === tr("Vị trí của bạn") || from === tr("Vị trí hiện tại")) {
        const found = await addressAt(api, pickup!.lat, pickup!.lng).catch(() => null);
        if (found) from = [found.name, found.address].filter(Boolean).join(", ");
      }
      const res = await api.post<TripCreateResponse>("/trips", {
        pickup: { lat: pickup!.lat, lng: pickup!.lng }, pickup_address: from,
        dropoff: { lat: dropoff!.lat, lng: dropoff!.lng }, dropoff_address: fullAddress(dropoff!),
        restaurant_partner_qr_token: partnerToken, rebook_trip_id: again?.tripId ?? null, idempotency_key: idem,
        promo_code: promo ? promo.promotion.code : null,
        vehicle: vehicle ? { model: vehicle.model, plate: vehicle.plate, gearbox: vehicle.gearbox } : null,
        passenger_name: other?.name || null, passenger_phone: other?.phone || null,
        scheduled_at: when ? when.toISOString() : null, pay_with: payWith,
      });
      tap("success");
      resetDraft();
      router.replace(when ? "/(tabs)/trips" : `/trip/${res.trip.id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBooking(false);
    }
  }

  const eta = est ? formatTime(new Date((when ? when.getTime() : Date.now() + 6 * 60000) + est.duration_minutes * 60000).toISOString()) : "";
  const price = est ? formatVnd(promo ? promo.fare_after : est.breakdown.final_fare) : "";
  const arrive = est ? (when ? tr("Đón lúc {0}", formatTime(when.toISOString())) : tr("Về tới khoảng {0}", eta)) : tr("Đang tính giá…");
  const party = promo?.promotion.kind === "party" ? promo : null;
  const free = !!promo && Number(promo.fare_after) <= 0;
  const dropCode = () => {
    setDraft({ promoCode: null });
    if (promoCode === partyCode) save({ partyCode: null }).catch(() => undefined);
  };
  const card = { backgroundColor: color.paper, borderRadius: 20, paddingHorizontal: 14 };

  return (
    <View style={{ flex: 1, backgroundColor: color.canvas }}>
      <RoutePreview pickup={pickup} dropoff={dropoff} points={est?.route_polyline ? parsePolyline(est.route_polyline) : null} style={{ height: "40%" }}
        badge={est ? tr("{0}, {1} phút", formatKm(est.distance_km), est.duration_minutes) : null} pad={{ top: insets.top + 66, right: 44, bottom: 44, left: 44 }}>
        <MapButton icon="arrow-left" label={tr("Quay lại")} onPress={() => router.back()} style={{ top: insets.top + 10, left: 16 }} />
      </RoutePreview>
      <View style={{ flex: 1, marginTop: -22, borderTopLeftRadius: 26, borderTopRightRadius: 26, backgroundColor: color.canvas, overflow: "hidden" }}>
        <ScrollView contentContainerStyle={{ padding: 16, gap: 12 }}>
          <View style={card}>
            <View style={{ position: "absolute", left: 20, top: 34, width: 2, height: 32, backgroundColor: color.border }} />
            <Stop kind="pickup" text={fullAddress(pickup)} label={tr("Chỉnh điểm đón trên bản đồ")} onPress={() => router.push({ pathname: "/pick-point", params: { k: "pickup", from: "quote" } })} />
            <Stop kind="dropoff" text={fullAddress(dropoff)} label={tr("Chỉnh điểm đến trên bản đồ")} onPress={() => router.push({ pathname: "/pick-point", params: { k: "dropoff", from: "quote" } })} last />
          </View>
          <AgainLine />
          <View style={card}>
            <Pressable accessibilityRole="button" accessibilityLabel={[tr("Lái hộ"), arrive, price, tr("Chi tiết giá")].join(". ")} accessibilityState={{ expanded: open }} onPress={() => { tap(); setOpen(!open); }} style={{ flexDirection: "row", alignItems: "center", gap: 12, minHeight: 72 }}>
              {width < 350 ? null : <Icon name="car" size={44} />}
              <View style={{ flex: 1 }}>
                <Text style={type.title}>{tr("Lái hộ")}</Text>
                <Text style={type.caption}>{arrive}</Text>
              </View>
              <View style={{ alignItems: "flex-end" }}>
                {promo && Number(promo.discount) > 0 ? <Text style={[type.caption, { textDecorationLine: "line-through" }]}>{formatVnd(est?.breakdown.final_fare)}</Text> : null}
                <Text style={type.money}>{price}</Text>
              </View>
              <Icon name={open ? "chevron-up" : "chevron-down"} size={18} color={color.muted} />
            </Pressable>
            {open && est ? <View style={{ paddingBottom: 14, paddingTop: 6, borderTopWidth: 1, borderTopColor: color.line }}><FareBreakdownView fare={est.breakdown} footnote={tr("{0}. Tài xế đón xa hơn 5 km cộng 20.000đ. Chờ quá 10 phút: 2.000đ/phút.", TIME_BAND_LABEL[est.time_band])} /></View> : null}
          </View>
          <View style={card}>
            <Choice icon="clock" title={tr("Giờ đón")} value={time.label} onPress={() => setTimeOpen(true)} />
            {free ? null : <PayRow />}
            <Choice icon="user" title={tr("Người đi")} value={other ? other.name || other.phone : tr("Tôi")} onPress={() => setOtherOpen(true)} />
            <Choice icon="ticket" title={party ? tr("Tiệc trả {0}", formatVnd(party.discount)) : promo && promoCode ? promoCode : tr("Ưu đãi")} sub={party ? tr("Bạn trả {0}", formatVnd(party.fare_after)) : undefined} value={party ? "" : promo ? `−${formatVnd(promo.discount)}` : promoError ? tr("Không dùng được") : tr("Thêm mã")} bad={!!promoError} onPress={() => router.push({ pathname: "/promotions", params: { pick: "1" } })} onClear={promoCode ? dropCode : undefined} last />
          </View>
        </ScrollView>
        <View style={{ backgroundColor: color.paper, paddingHorizontal: 16, paddingTop: 10, paddingBottom: Math.max(insets.bottom, 16), borderTopWidth: 1, borderTopColor: color.line, gap: 10 }}>
          {error ?? promoError ? <Note tone="danger">{error ?? promoError}</Note> : null}
          <Button title={!vehicle ? tr("Thêm xe để đặt") : when ? tr("Hẹn đón lúc {0}", formatTime(when.toISOString())) : tr("Đặt tài xế")} onPress={book} loading={booking} disabled={!est || (later && !when)} />
        </View>
      </View>
      <TimeSheet {...time} open={timeOpen} onClose={() => setTimeOpen(false)} title={tr("Giờ đón")} />
      <OtherSheet open={otherOpen} onClose={() => setOtherOpen(false)} value={other} onChange={setOther} />
    </View>
  );
}

function Stop({ kind, text, label, onPress, last }: { kind: "pickup" | "dropoff"; text: string; label: string; onPress: () => void; last?: boolean }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={`${label}. ${text}`} onPress={() => { tap(); onPress(); }} style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", gap: 14, opacity: pressed ? 0.6 : 1 })}>
      <StopDot kind={kind} />
      <View style={{ flex: 1, minHeight: 50, justifyContent: "center", borderBottomWidth: last ? 0 : 1, borderBottomColor: color.line }}><Text numberOfLines={1} style={last ? type.bodyStrong : type.body}>{text}</Text></View>
    </Pressable>
  );
}
