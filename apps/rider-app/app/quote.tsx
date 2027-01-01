import { useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { Modal, Pressable, ScrollView, Text, View, useWindowDimensions } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { BottomSheet, Button, DEMO, DEMO_START, FareBreakdownView, Field, H1, MapButton, RoutePreview, Note, P, TIME_BAND_LABEL, color, font, formatKm, formatTime, formatVnd, parsePolyline, tap, type, uuid, addressAt, type FareEstimate, type PromotionCheck, type TripCreateResponse, tr, Icon, type IconName, StopDot } from "@goan/mobile";
import { api } from "@/api";
import { AgainLine } from "@/again";
import { PayRow } from "@/pay";
import { useRider } from "@/store";

function fullAddress(p: { name?: string; address?: string }): string {
  const name = (p.name ?? "").trim();
  const addr = (p.address ?? "").trim();
  if (!name || name === tr("Vị trí hiện tại") || addr.startsWith(name)) return addr || name;
  return addr ? `${name}, ${addr}` : name;
}

function slotsFor(day: 0 | 1): Date[] {
  const base = new Date();
  base.setDate(base.getDate() + day);
  const out: Date[] = [];
  const earliest = Date.now() + 40 * 60000;
  for (let m = 6 * 60; m <= 23 * 60 + 30; m += 30) {
    const d = new Date(base);
    d.setHours(Math.floor(m / 60), m % 60, 0, 0);
    if (d.getTime() >= earliest) out.push(d);
  }
  return out;
}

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
  const [other, setOther] = useState<{ name: string; phone: string } | null>(null);
  const [otherOpen, setOtherOpen] = useState(forOther);
  const [draftName, setDraftName] = useState("");
  const [draftPhone, setDraftPhone] = useState("");
  const [later, setLater] = useState(!!scheduledAt);
  const [timeOpen, setTimeOpen] = useState(!!scheduledAt);
  const [day, setDay] = useState<0 | 1>(slotsFor(0).length ? 0 : 1);
  const slots = useMemo(() => slotsFor(day), [day]);
  const [slot, setSlot] = useState<Date | null>(null);
  const when = later ? slot ?? slots[0] ?? null : null;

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
      .catch((e: Error) => { if (alive) setPromoError(e.message); });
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
  const pickDay = (d: 0 | 1) => { setLater(true); setDay(d); setSlot(null); };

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
            <Choice icon="clock" title={tr("Giờ đón")} value={when ? `${day === 0 ? tr("Hôm nay") : tr("Ngày mai")}, ${formatTime(when.toISOString())}` : tr("Đi ngay")} onPress={() => setTimeOpen(true)} />
            {free ? null : <PayRow />}
            <Choice icon="user" title={tr("Người đi")} value={other ? other.name || other.phone : tr("Tôi")} onPress={() => { setDraftName(other?.name ?? ""); setDraftPhone(other?.phone ?? ""); setOtherOpen(true); }} />
            <Choice icon="ticket" title={party ? tr("Tiệc trả {0}", formatVnd(party.discount)) : promo && promoCode ? promoCode : tr("Ưu đãi")} sub={party ? tr("Bạn trả {0}", formatVnd(party.fare_after)) : undefined} value={party ? "" : promo ? `−${formatVnd(promo.discount)}` : promoError ? tr("Không dùng được") : tr("Thêm mã")} bad={!!promoError} onPress={() => router.push({ pathname: "/promotions", params: { pick: "1" } })} onClear={promoCode ? dropCode : undefined} last />
          </View>
        </ScrollView>
        <View style={{ backgroundColor: color.paper, paddingHorizontal: 16, paddingTop: 10, paddingBottom: Math.max(insets.bottom, 16), borderTopWidth: 1, borderTopColor: color.line, gap: 10 }}>
          {error ?? promoError ? <Note tone="danger">{error ?? promoError}</Note> : null}
          <Button title={!vehicle ? tr("Thêm xe để đặt") : when ? tr("Hẹn đón lúc {0}", formatTime(when.toISOString())) : tr("Đặt tài xế")} onPress={book} loading={booking} disabled={!est || (later && !when)} />
        </View>
      </View>
      <BottomSheet open={timeOpen} onClose={() => setTimeOpen(false)} title={tr("Giờ đón")}>
        <View style={{ flexDirection: "row", gap: 8 }}>
          {[{ on: !later, t: tr("Đi ngay"), run: () => setLater(false), show: true }, { on: later && day === 0, t: tr("Hôm nay"), run: () => pickDay(0), show: slotsFor(0).length > 0 }, { on: later && day === 1, t: tr("Ngày mai"), run: () => pickDay(1), show: true }].filter((o) => o.show).map((o) => (
            <Pressable key={o.t} accessibilityRole="button" accessibilityState={{ selected: o.on }} onPress={() => { tap(); o.run(); }} style={{ flex: 1, height: 46, borderRadius: 14, alignItems: "center", justifyContent: "center", backgroundColor: o.on ? color.ink : color.field }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 15, color: o.on ? color.onInk : color.text }}>{o.t}</Text>
            </Pressable>
          ))}
        </View>
        {later ? (
          <ScrollView style={{ maxHeight: 216 }}>
            <View style={{ flexDirection: "row", flexWrap: "wrap", marginHorizontal: -4 }}>
              {slots.map((d) => {
                const on = when?.getTime() === d.getTime();
                return (
                  <View key={d.getTime()} style={{ width: "25%", padding: 4 }}>
                    <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={() => { tap(); setSlot(d); }} style={{ height: 46, borderRadius: 14, alignItems: "center", justifyContent: "center", borderWidth: on ? 2 : 1, borderColor: on ? color.primary : color.border, backgroundColor: on ? color.primarySoft : color.paper }}>
                      <Text style={{ fontFamily: font.semibold, fontSize: 15, color: on ? color.primaryDeep : color.text }}>{formatTime(d.toISOString())}</Text>
                    </Pressable>
                  </View>
                );
              })}
            </View>
          </ScrollView>
        ) : null}
        <Button title={tr("Xong")} onPress={() => setTimeOpen(false)} />
      </BottomSheet>
      <Modal visible={otherOpen} transparent animationType="slide" onRequestClose={() => setOtherOpen(false)}>
        <Pressable style={{ flex: 1, backgroundColor: color.scrim }} onPress={() => setOtherOpen(false)} accessibilityLabel={tr("Đóng")} />
        <View style={{ backgroundColor: color.paper, borderTopLeftRadius: 26, borderTopRightRadius: 26, padding: 20, paddingBottom: 32, gap: 12 }}>
          <H1>{tr("Đặt cho người khác")}</H1>
          <P muted>{tr("Người đi nhận tin nhắn có mã 4 số để đọc cho tài xế.")}</P>
          <Field label={tr("Tên người đi")} value={draftName} onChangeText={setDraftName} placeholder={tr("Ví dụ: anh Minh")} />
          <Field label={tr("Số điện thoại người đi")} value={draftPhone} onChangeText={setDraftPhone} keyboardType="phone-pad" placeholder="09xx xxx xxx" />
          <Button title={tr("Lưu")} disabled={draftPhone.replace(/\D/g, "").length < 10} onPress={() => { setOther({ name: draftName.trim(), phone: draftPhone.trim() }); setOtherOpen(false); }} />
          {other ? <Button variant="secondary" title={tr("Tôi là người đi")} onPress={() => { setOther(null); setOtherOpen(false); }} /> : null}
        </View>
      </Modal>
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

function Choice({ icon, title, sub, value, bad, onPress, onClear, last }: { icon: IconName; title: string; sub?: string; value: string; bad?: boolean; onPress: () => void; onClear?: () => void; last?: boolean }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", borderBottomWidth: last ? 0 : 1, borderBottomColor: color.line }}>
      <Pressable accessibilityRole="button" accessibilityLabel={`${title}: ${sub ?? value}`} onPress={() => { tap(); onPress(); }} style={({ pressed }) => ({ flex: 1, flexDirection: "row", alignItems: "center", gap: 12, minHeight: 54, opacity: pressed ? 0.6 : 1 })}>
        <Icon name={icon} size={22} />
        <View style={{ flex: 1, minWidth: 0, paddingVertical: sub ? 8 : 0 }}>
          <Text numberOfLines={1} style={sub ? type.bodyStrong : type.body}>{title}</Text>
          {sub ? <Text style={type.caption}>{sub}</Text> : null}
        </View>
        <Text numberOfLines={1} style={[type.bodyStrong, { flexShrink: 0, maxWidth: "56%" }, bad && { color: color.danger }]}>{value}</Text>
        {onClear ? null : <Icon name="chevron-right" size={18} color={color.muted} />}
      </Pressable>
      {onClear ? <Pressable accessibilityRole="button" accessibilityLabel={tr("Bỏ mã")} onPress={onClear} style={{ width: 44, height: 54, alignItems: "flex-end", justifyContent: "center" }}><Icon name="x" size={18} color={color.muted} /></Pressable> : null}
    </View>
  );
}
