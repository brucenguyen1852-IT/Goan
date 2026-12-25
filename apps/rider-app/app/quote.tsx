import { useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { Modal, Pressable, ScrollView, Text, View } from "react-native";
import MapView, { Marker, Polyline } from "react-native-maps";
import { Appear, Button, DEMO, DEMO_START, FareBreakdownView, Field, H1, MAP_PROVIDER, MAP_STYLE, Note, P, TIME_BAND_LABEL, color, font, formatKm, formatTime, formatVnd, parsePolyline, tap, toCoords, type, uuid, reversePlace, type FareEstimate, type PromotionCheck, type TripCreateResponse, tr, Icon } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

/** "Chợ Hàn" + "Bạch Đằng, Hải Châu…" → "Chợ Hàn, Bạch Đằng, Hải Châu…": tài xế cần cả tên chỗ lẫn đường. */
function fullAddress(p: { name?: string; address?: string }): string {
  const name = (p.name ?? "").trim();
  const addr = (p.address ?? "").trim();
  if (!name || name === tr("Vị trí hiện tại") || addr.startsWith(name)) return addr || name;
  return addr ? `${name}, ${addr}` : name;
}

/** Các mốc hẹn 30 phút một, sớm nhất sau 40 phút (máy chủ đòi ít nhất 30). */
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
  const { pickup: draftPickup, dropoff, partnerToken, promoCode, vehicle, scheduledAt, forOther, resetDraft, setDraft } = useRider();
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
  const [day, setDay] = useState<0 | 1>(slotsFor(0).length ? 0 : 1);
  const slots = useMemo(() => slotsFor(day), [day]);
  const [slot, setSlot] = useState<Date | null>(null);
  const when = later ? slot ?? slots[0] ?? null : null;

  useEffect(() => {
    setPromo(null);
    setPromoError(null);
    if (!promoCode || !est) return;
    api.post<PromotionCheck>("/promotions/check", { code: promoCode, fare: est.breakdown.final_fare, distance_km: est.distance_km, time_band: est.time_band })
      .then(setPromo)
      .catch((e: Error) => setPromoError(e.message));
  }, [promoCode, est?.breakdown.final_fare]);

  useEffect(() => {
    if (!pickup || !dropoff) return;
    api.post<FareEstimate>("/pricing/estimate", {
      pickup: { lat: pickup.lat, lng: pickup.lng }, dropoff: { lat: dropoff.lat, lng: dropoff.lng },
      requested_at: when ? when.toISOString() : null,
    }).then(setEst).catch((e: Error) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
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
        const found = await reversePlace(pickup!.lat, pickup!.lng).catch(() => null);
        if (found) from = [found.name, found.address].filter(Boolean).join(", ");
      }
      const res = await api.post<TripCreateResponse>("/trips", {
        pickup: { lat: pickup!.lat, lng: pickup!.lng }, pickup_address: from,
        dropoff: { lat: dropoff!.lat, lng: dropoff!.lng }, dropoff_address: fullAddress(dropoff!),
        restaurant_partner_qr_token: partnerToken, idempotency_key: idem,
        promo_code: promo ? promo.promotion.code : null,
        vehicle: vehicle ? { model: vehicle.model, plate: vehicle.plate, gearbox: vehicle.gearbox } : null,
        passenger_name: other?.name || null, passenger_phone: other?.phone || null,
        scheduled_at: when ? when.toISOString() : null,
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
  const chip = (on: boolean) => ({ height: 36, paddingHorizontal: 14, borderRadius: 18, justifyContent: "center" as const, backgroundColor: on ? color.ink : color.paper, borderWidth: on ? 0 : 1, borderColor: color.border });
  const chipText = (on: boolean) => ({ fontFamily: font.semibold, fontSize: 14, color: on ? color.paper : color.text });

  return (
    <View style={{ flex: 1, backgroundColor: color.canvas }}>
      <MapView provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ height: "32%" }}
        initialRegion={{ latitude: (pickup.lat + dropoff.lat) / 2, longitude: (pickup.lng + dropoff.lng) / 2, latitudeDelta: Math.abs(pickup.lat - dropoff.lat) * 1.8 + 0.01, longitudeDelta: Math.abs(pickup.lng - dropoff.lng) * 1.8 + 0.01 }}>
        <Marker coordinate={{ latitude: pickup.lat, longitude: pickup.lng }} pinColor={color.ink} title={tr("Điểm đón")} />
        <Marker coordinate={{ latitude: dropoff.lat, longitude: dropoff.lng }} pinColor={color.green} title={tr("Điểm đến")} />
        <Polyline coordinates={est?.route_polyline ? toCoords(parsePolyline(est.route_polyline)) : [{ latitude: pickup.lat, longitude: pickup.lng }, { latitude: dropoff.lat, longitude: dropoff.lng }]} strokeColor={color.green} strokeWidth={5} />
      </MapView>
      <Pressable accessibilityRole="button" accessibilityLabel={tr("Quay lại")} onPress={() => router.back()} style={{ position: "absolute", top: 56, left: 16, width: 44, height: 44, borderRadius: 22, backgroundColor: color.paper, alignItems: "center", justifyContent: "center", elevation: 3, shadowColor: "#000", shadowOpacity: 0.12, shadowRadius: 6, shadowOffset: { width: 0, height: 2 } }}>
        <Icon name="arrow-left" size={22} />
      </Pressable>
      <View style={{ flex: 1, marginTop: -18, borderTopLeftRadius: 26, borderTopRightRadius: 26, backgroundColor: color.canvas, overflow: "hidden" }}>
        <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 12 }}>
          <View style={{ backgroundColor: color.paper, borderRadius: 20, padding: 14, gap: 8 }}>
            <View style={{ flexDirection: "row", gap: 10, alignItems: "center" }}><View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: color.ink }} /><Text numberOfLines={1} style={[type.body, { flex: 1 }]}>{fullAddress(pickup)}</Text></View>
            <View style={{ flexDirection: "row", gap: 10, alignItems: "center" }}><View style={{ width: 10, height: 10, borderRadius: 3, backgroundColor: color.green }} /><Text numberOfLines={1} style={[type.bodyStrong, { flex: 1 }]}>{fullAddress(dropoff)}</Text></View>
          </View>

          <View style={{ flexDirection: "row", backgroundColor: color.border, borderRadius: 16, padding: 4 }}>
            {[{ k: false, t: tr("Đi ngay") }, { k: true, t: tr("Hẹn giờ") }].map((o) => (
              <Pressable key={o.t} accessibilityRole="button" accessibilityState={{ selected: later === o.k }} onPress={() => { tap(); setLater(o.k); }}
                style={{ flex: 1, height: 42, borderRadius: 13, alignItems: "center", justifyContent: "center", backgroundColor: later === o.k ? color.paper : "transparent" }}>
                <Text style={{ fontFamily: font.semibold, fontSize: 15, color: later === o.k ? color.text : color.muted }}>{o.t}</Text>
              </Pressable>
            ))}
          </View>
          {later ? (
            <Appear style={{ gap: 10 }}>
              <View style={{ flexDirection: "row", gap: 8 }}>
                {slotsFor(0).length ? <Pressable accessibilityRole="button" onPress={() => { setDay(0); setSlot(null); }} style={chip(day === 0)}><Text style={chipText(day === 0)}>{tr("Hôm nay")}</Text></Pressable> : null}
                <Pressable accessibilityRole="button" onPress={() => { setDay(1); setSlot(null); }} style={chip(day === 1)}><Text style={chipText(day === 1)}>{tr("Ngày mai")}</Text></Pressable>
              </View>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
                {slots.map((d) => {
                  const on = when?.getTime() === d.getTime();
                  return (
                    <Pressable key={d.getTime()} accessibilityRole="button" accessibilityState={{ selected: on }} onPress={() => { tap(); setSlot(d); }}
                      style={{ width: 72, height: 44, borderRadius: 14, alignItems: "center", justifyContent: "center", backgroundColor: on ? color.ink : color.paper, borderWidth: on ? 0 : 1, borderColor: color.border }}>
                      <Text style={{ fontFamily: font.semibold, fontSize: 15, color: on ? color.paper : color.text }}>{formatTime(d.toISOString())}</Text>
                    </Pressable>
                  );
                })}
              </ScrollView>
            </Appear>
          ) : null}

          <View style={{ backgroundColor: color.paper, borderRadius: 20, borderWidth: 1.5, borderColor: color.green, padding: 14, flexDirection: "row", alignItems: "center", gap: 12 }}>
            <View style={{ width: 42, height: 42, borderRadius: 21, backgroundColor: color.brand, alignItems: "center", justifyContent: "center" }}><Icon name="navigation" size={19} color="#FFFFFF" mono /></View>
            <View style={{ flex: 1 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                <Text style={{ fontFamily: font.bold, fontSize: 16.5, color: color.text }}>{tr("GoAn Lái hộ")}</Text>
                {est?.fare_kind === "promo" ? <View style={{ backgroundColor: color.greenSoft, borderRadius: 8, paddingHorizontal: 7, paddingVertical: 2 }}><Text style={{ fontFamily: font.semibold, fontSize: 12, color: color.greenDeep }}>{tr("Giá ưu đãi")}</Text></View> : null}
              </View>
              <Text style={type.caption}>{est ? (when ? tr("Đón lúc {0} · {1}", formatTime(when.toISOString()), formatKm(est.distance_km)) : tr("{0} · về tới khoảng {1}", formatKm(est.distance_km), eta)) : tr("Đang tính giá…")}</Text>
            </View>
            <View style={{ alignItems: "flex-end" }}>
              {promo && Number(promo.discount) > 0 ? <Text style={[type.caption, { textDecorationLine: "line-through" }]}>{formatVnd(est?.breakdown.final_fare)}</Text> : null}
              <Text style={type.money}>{price}</Text>
            </View>
          </View>

          <View style={{ backgroundColor: color.paper, borderRadius: 20, paddingHorizontal: 14 }}>
            <Pressable accessibilityRole="button" onPress={() => { setDraftName(other?.name ?? ""); setDraftPhone(other?.phone ?? ""); setOtherOpen(true); }} style={{ flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: color.line }}>
              <Icon name="user" size={18} color={other ? color.greenDeep : color.text} />
              <View style={{ flex: 1 }}><Text style={type.bodyStrong}>{other ? tr("Đặt hộ {0}", other.name || other.phone) : tr("Người đi: tôi")}</Text><Text style={type.caption}>{other ? tr("{0} nhận mã nhận xe qua tin nhắn", other.phone) : tr("Đặt cho bạn bè, người nhà")}</Text></View>
              <Icon name="chevron-right" size={18} color={color.muted} />
            </Pressable>
            <Pressable accessibilityRole="button" onPress={() => router.push({ pathname: "/promotions", params: { pick: "1" } })} style={{ flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: color.line }}>
              <Icon name="tag" size={18} color={promo ? color.greenDeep : color.text} />
              <View style={{ flex: 1 }}><Text style={type.bodyStrong}>{promo ? promo.promotion.title : tr("Ưu đãi")}</Text><Text style={[type.caption, promoError ? { color: color.danger } : null]}>{promoError ?? (promo ? tr("Mã {0}, giảm {1}", promo.promotion.code, formatVnd(promo.discount)) : tr("Chọn hoặc nhập mã"))}</Text></View>
              {promoCode ? <Pressable accessibilityRole="button" accessibilityLabel={tr("Bỏ mã")} hitSlop={10} onPress={() => setDraft({ promoCode: null })}><Icon name="x" size={18} color={color.muted} /></Pressable> : <Icon name="chevron-right" size={18} color={color.muted} />}
            </Pressable>
            <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }} onPress={() => setOpen(!open)} style={{ flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12 }}>
              <Icon name="file-text" size={18} />
              <Text style={[type.bodyStrong, { flex: 1 }]}>{tr("Chi tiết giá")}</Text>
              <Icon name={open ? "chevron-up" : "chevron-down"} size={18} color={color.muted} />
            </Pressable>
            {open && est ? <View style={{ paddingBottom: 12 }}><FareBreakdownView fare={est.breakdown} footnote={tr("{0}. Tài xế đón xa hơn 5 km cộng 20.000đ. Chờ quá 10 phút: 2.000đ/phút.", TIME_BAND_LABEL[est.time_band])} /></View> : null}
          </View>
          {!vehicle ? <Note tone="warning">{tr("Thêm xe của bạn trước khi đặt để tài xế tìm đúng xe.")}</Note> : null}
          {error ? <Note tone="danger">{error}</Note> : null}
        </ScrollView>
        <View style={{ backgroundColor: color.paper, paddingHorizontal: 16, paddingTop: 10, paddingBottom: 28, gap: 6, borderTopWidth: 1, borderTopColor: color.line }}>
          <Text style={type.caption}>{tr("Trả tài xế tiền mặt hoặc chuyển khoản khi tới nơi.")}</Text>
          <Button title={!vehicle ? tr("Thêm xe của bạn") : when ? tr("Hẹn đón lúc {0}", formatTime(when.toISOString())) : tr("Đặt GoAn Lái hộ")} onPress={book} loading={booking} disabled={!est || (later && !when)} />
        </View>
      </View>
      <Modal visible={otherOpen} transparent animationType="slide" onRequestClose={() => setOtherOpen(false)}>
        <Pressable style={{ flex: 1, backgroundColor: color.scrim }} onPress={() => setOtherOpen(false)} accessibilityLabel={tr("Đóng")} />
        <View style={{ backgroundColor: color.paper, borderTopLeftRadius: 26, borderTopRightRadius: 26, padding: 20, paddingBottom: 32, gap: 12 }}>
          <H1>{tr("Đặt cho người khác")}</H1>
          <P muted>{tr("Người đi nhận tin nhắn có mã 4 số và link theo dõi. Gặp tài xế, họ đọc mã là bắt đầu chuyến, không cần cài app.")}</P>
          <Field label={tr("Tên người đi")} value={draftName} onChangeText={setDraftName} placeholder={tr("Ví dụ: anh Minh")} />
          <Field label={tr("Số điện thoại người đi")} value={draftPhone} onChangeText={setDraftPhone} keyboardType="phone-pad" placeholder="09xx xxx xxx" />
          <Button title={tr("Lưu")} disabled={draftPhone.replace(/\D/g, "").length < 10} onPress={() => { setOther({ name: draftName.trim(), phone: draftPhone.trim() }); setOtherOpen(false); }} />
          {other ? <Button variant="secondary" title={tr("Tôi là người đi")} onPress={() => { setOther(null); setOtherOpen(false); }} /> : null}
        </View>
      </Modal>
    </View>
  );
}
