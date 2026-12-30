import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { AppState, FlatList, Pressable, ScrollView, Text, View, useWindowDimensions } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { HELLO, mine, IlloCard, isErrand, serviceName, tripPlace, WeatherCare, WeatherIcon, Appear, DEMO, DEMO_START, Section, Pressy, color, font, formatTime, formatVnd, paidAmount, tap, type, type Promotion, type Trip, type User, type DriversAround, type HotVenue, type VenuePhoto, formatKm, type FareEstimate, haversineKm, tr, Icon, type IconName, parseTs, BrandBanner, preciseFix, RoadScene, useSky, useWeather, useWeatherAt, weatherLine, ServiceTile, TAB_SPACE, elevation, promoHeadline, addressAt, API_BASE } from "@goan/mobile";
import { api } from "@/api";
import { AskCard } from "@/offers";
import { PhotoBanner, onPhoto } from "@/PhotoBanner";
import { useRider, type Place } from "@/store";

const LIVE: Trip["status"][] = ["requested", "matching", "matched", "driver_arriving", "qr_verified", "in_progress"];
const fallback = (): Place => ({ lat: 16.0544, lng: 108.2022, name: tr("Vị trí hiện tại"), address: tr("Hải Châu, Đà Nẵng") });

function greeting(dark: boolean): string {
  const h = new Date().getHours();
  return mine(HELLO[h >= 5 && h < 11 ? "morning" : h >= 11 && h < 14 ? "noon" : h >= 14 && h < 18 && !(dark && h >= 17) ? "afternoon" : "night"]);
}
const short = (a: string | null) => (a ? a.split(",")[0]!.trim() : tr("Chuyến lái hộ"));
const isScheduled = (t: Trip) => t.status === "requested" && !!t.scheduled_at && parseTs(t.scheduled_at).getTime() - Date.now() > 20 * 60000;

function PlaceRow({ icon, title, subtitle, right, onPress, last }: { icon: IconName; title: string; subtitle: string; right?: React.ReactNode; onPress: () => void; last?: boolean }) {
  return (
    <Pressable accessibilityRole="button" onPress={() => { tap(); onPress(); }} style={({ pressed }) => [{ flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, borderBottomWidth: last ? 0 : 1, borderBottomColor: color.line }, pressed && { opacity: 0.6 }]}>
      <Icon name={icon} size={24} style={{ marginHorizontal: 2 }} />
      <View style={{ flex: 1, minWidth: 0 }}>
        <Text numberOfLines={1} style={type.bodyStrong}>{title}</Text>
        <Text numberOfLines={1} style={type.caption}>{subtitle}</Text>
      </View>
      {right}
    </Pressable>
  );
}

function timeLeft(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const m = Math.round((new Date(iso).getTime() - Date.now()) / 60000);
  if (m <= 0) return null;
  if (m < 60) return tr("Còn {0} phút", m);
  if (m < 48 * 60) return tr("Còn {0} giờ", Math.floor(m / 60));
  return tr("Còn {0} ngày", Math.floor(m / 1440));
}

function TodayVoucher({ p, onUse }: { p: Promotion; onUse: () => void }) {
  const priced = p.a_price != null || p.b_price_per_km != null;
  const value = priced ? formatVnd(p.b_price_per_km ?? p.a_price ?? 0).replace(/\.000đ$/, "K") : p.percent_off ? `${p.percent_off}%` : formatVnd(p.amount_off ?? 0).replace(/\.000đ$/, "K");
  const left = timeLeft(p.ends_at);
  const notch = { position: "absolute" as const, left: 92, width: 16, height: 16, borderRadius: 8, backgroundColor: color.canvas };
  return (
    <Pressy accessibilityLabel={tr("Voucher {0}: {1}", p.code, p.title)} onPress={p.usable ? onUse : () => undefined}
      style={{ width: 272, height: 108, flexDirection: "row", borderRadius: 20, backgroundColor: color.paper, overflow: "hidden" }}>
      <View style={{ width: 99, alignItems: "center", justifyContent: "center", gap: 2, paddingHorizontal: 6 }}>
        <Text style={{ fontFamily: font.regular, fontSize: 12, color: color.muted }}>{priced ? (p.b_price_per_km != null ? tr("Km sau") : tr("Km đầu")) : tr("Giảm")}</Text>
        <Text adjustsFontSizeToFit numberOfLines={1} style={{ fontFamily: font.bold, fontSize: 28, letterSpacing: -0.8, color: p.usable ? color.primaryDeep : color.muted }}>{value}</Text>
        {p.max_discount && p.percent_off ? <Text style={{ fontFamily: font.regular, fontSize: 11.5, color: color.muted }}>{tr("tối đa {0}", formatVnd(p.max_discount))}</Text> : null}
      </View>
      <View style={[notch, { top: -8 }]} />
      <View style={[notch, { bottom: -8 }]} />
      <View style={{ width: 0, marginVertical: 12, borderLeftWidth: 1.5, borderStyle: "dashed", borderColor: p.usable ? color.primary : color.border }} />
      <View style={{ flex: 1, padding: 12, justifyContent: "space-between" }}>
        <View style={{ gap: 2 }}>
          <Text numberOfLines={2} style={{ fontFamily: font.semibold, fontSize: 14, lineHeight: 18, color: color.text }}>{p.title}</Text>
          <Text numberOfLines={1} style={{ fontFamily: font.regular, fontSize: 12, color: color.muted }}>
            {[left, p.remaining != null ? tr("{0} lượt", p.remaining) : null].filter(Boolean).join(" · ")}
          </Text>
        </View>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 12.5, letterSpacing: 0.6, color: color.text }}>{p.code}</Text>
          {p.usable
            ? <View style={{ height: 28, paddingHorizontal: 12, borderRadius: 14, backgroundColor: color.primary, justifyContent: "center" }}><Text style={{ fontFamily: font.bold, fontSize: 13, color: color.onPrimary }}>{tr("Dùng")}</Text></View>
            : <Text numberOfLines={1} style={{ flexShrink: 1, marginLeft: 8, fontFamily: font.medium, fontSize: 11.5, color: color.muted }}>{p.reason}</Text>}
        </View>
      </View>
    </Pressy>
  );
}

const DA_NANG = require("../../assets/da-nang-dem.jpg");
const PHOTOS = new Map<string, VenuePhoto>();

function VenueCard({ v, km, width, onPress }: { v: HotVenue; km: string | null; width: number; onPress: () => void }) {
  const [photo, setPhoto] = useState<VenuePhoto | null>(null);
  useEffect(() => {
    if (v.photo_url || !v.google) return setPhoto(v.photo_url ? { url: v.photo_url, credit: "" } : null);
    const source = `${v.id}:${v.google_photo}`;
    const seen = PHOTOS.get(source);
    if (seen) return setPhoto(seen);
    setPhoto(null);
    let gone = false;
    api.get<VenuePhoto>(`/places/hot/${v.id}/photo`).then((p) => { PHOTOS.set(source, p); if (!gone) setPhoto(p); }).catch(() => undefined);
    return () => { gone = true; };
  }, [v]);
  return (
    <PhotoBanner width={width} onPress={onPress} source={photo ? { uri: photo.url } : null} onError={() => { PHOTOS.delete(`${v.id}:${v.google_photo}`); setPhoto(null); }}
      credit={photo?.credit ? tr("Ảnh: {0}, Google Maps", photo.credit) : undefined} badge={v.sponsored ? tr("Quảng cáo") : undefined}
      label={[v.sponsored ? tr("Quảng cáo") : null, v.name, v.dishes, v.address, km, tr("Đón tại quán")].filter(Boolean).join(". ")}>
      <Text numberOfLines={1} style={onPhoto.title}>{v.name}</Text>
      {v.dishes ? <Text numberOfLines={1} style={onPhoto.body}>{v.dishes}</Text> : null}
      <View style={onPhoto.row}>
        <Text numberOfLines={1} style={[onPhoto.body, { flex: 1 }]}>{km ? tr("Cách bạn {0}", km) : v.address}</Text>
        <Text style={onPhoto.action}>{tr("Đón tại quán")}</Text>
      </View>
    </PhotoBanner>
  );
}

function InspectionCard({ due, onBook, onUpdate }: { due: string; onBook: () => void; onUpdate: () => void }) {
  const left = Math.round((Date.parse(due) - Date.parse(new Date(Date.now() + 7 * 3600_000).toISOString().slice(0, 10))) / 86400_000);
  if (!(left <= 30)) return null;
  const day = due.split("-").reverse().join("/");
  return left < 0
    ? <IlloCard title={tr("Xe đã quá hạn đăng kiểm")} subtitle={tr("Hạn cũ là {0}. Đăng kiểm rồi thì cập nhật ngày mới.", day)} illo="calendar" onPress={onUpdate} />
    : <IlloCard title={left === 0 ? tr("Hôm nay hết hạn đăng kiểm") : tr("Còn {0} ngày là hết hạn đăng kiểm", left)} subtitle={tr("Hạn {0}. Đặt tài xế đưa xe đi rồi trả về tận chỗ.", day)} illo="calendar" onPress={onBook} />;
}

const AT_HOME_KM = 0.3;

function TakeMeHome({ home, atHome, fare, onPress }: { home: Place | null; atHome: boolean; fare: string | null; onPress: () => void }) {
  const title = atHome ? tr("Gọi tài xế lái hộ") : tr("Đưa tôi về nhà");
  const sub = atHome ? tr("Bạn đang ở nhà. Chọn nơi muốn đến.") : home ? home.address || home.name : tr("Nhập địa chỉ nhà một lần, lần sau chỉ một chạm");
  const price = !atHome && fare ? formatVnd(fare) : null;
  return (
    <Pressy accessibilityLabel={[title, sub, price].filter(Boolean).join(". ")} onPress={onPress}
      style={{ minHeight: 84, borderRadius: 14, backgroundColor: color.primary, flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 16, paddingVertical: 14 }}>
      <Icon name={atHome ? "steering" : "home"} size={30} color={color.onPrimary} />
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={{ fontFamily: font.bold, fontSize: 21, lineHeight: 27, letterSpacing: -0.4, color: color.onPrimary }}>{title}</Text>
        <Text numberOfLines={2} style={{ fontFamily: font.regular, fontSize: 13.5, lineHeight: 18, color: color.onPrimary, opacity: 0.85 }}>{sub}</Text>
      </View>
      {price ? <Text style={{ fontFamily: font.bold, fontSize: 17, color: color.onPrimary }}>{price}</Text> : <Icon name="chevron-right" size={20} color={color.onPrimary} />}
    </Pressy>
  );
}

export default function Home() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const { pickup, home, work, favorites, inspectionDue, setDraft, syncPlaces } = useRider();
  const [name, setName] = useState<string | null>(null);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [tripsKnown, setTripsKnown] = useState(false);
  const [promos, setPromos] = useState<Promotion[]>([]);
  const [around, setAround] = useState<DriversAround | null>(null);
  const [venues, setVenues] = useState<HotVenue[]>([]);
  const [today, setToday] = useState<Promotion[]>([]);
  const [notice, setNotice] = useState<{ title: string; body: string | null } | null>(null);

  useEffect(() => {
    syncPlaces().catch(() => undefined);
    useRider.getState().syncProfile().catch(() => undefined);
    api.get<User>("/users/me").then((u) => setName(u.full_name)).catch(() => undefined);
  }, []);

  const [offBy, setOffBy] = useState(0);
  const locatedAt = useRef(0);
  const locate = useCallback(async () => {
    const auto = () => { const p = useRider.getState().pickup; return !p || p.name === tr("Vị trí hiện tại") || p.address === tr("Vị trí của bạn"); };
    if (!auto() || Date.now() - locatedAt.current < 60_000) return;
    locatedAt.current = Date.now();
    if (DEMO) return setDraft({ pickup: useRider.getState().pickup ?? DEMO_START });
    const put = (f: { lat: number; lng: number }, address?: string) => {
      const old = useRider.getState().pickup;
      if (auto()) setDraft({ pickup: { lat: f.lat, lng: f.lng, name: tr("Vị trí hiện tại"), address: address ?? (old && haversineKm(old, f) < 0.03 ? old.address : tr("Vị trí của bạn")) } });
    };
    const fix = await preciseFix({ onUpdate: put }).catch(() => null);
    if (!fix) { setOffBy(-1); if (!useRider.getState().pickup) setDraft({ pickup: fallback() }); return; }
    setOffBy(Math.round(fix.accuracy ?? 0));
    const found = await addressAt(api, fix.lat, fix.lng).catch(() => null);
    put(fix, found ? [found.name, found.address].filter(Boolean).join(", ") : tr("Vị trí của bạn"));
  }, []);
  useFocusEffect(useCallback(() => {
    locate();
    const sub = AppState.addEventListener("change", (s) => { if (s === "active") locate(); });
    return () => sub.remove();
  }, [locate]));

  useFocusEffect(useCallback(() => {
    api.get<Trip[]>("/trips").then((t) => { setTrips(t); setTripsKnown(true); }).catch(() => undefined);
    api.get<HotVenue[]>("/places/hot").then(setVenues).catch(() => undefined);
    fetch(`${API_BASE}/api/v1/public/site/notice?place=app`).then((r) => (r.ok ? r.json() : null)).then(setNotice).catch(() => undefined);
    api.get<Promotion[]>("/promotions/today").then(setToday).catch(() => undefined);
    api.get<Promotion[]>("/promotions").then((p) => setPromos(p.filter((x) => x.usable && !x.featured).slice(0, 2))).catch(() => undefined);
  }, []));

  const here = pickup ?? fallback();
  useFocusEffect(useCallback(() => {
    if (pickup) api.get<DriversAround>(`/matching/around?lat=${pickup.lat}&lng=${pickup.lng}`).then(setAround).catch(() => setAround(null));
  }, [pickup?.lat, pickup?.lng]));
  const atHome = !!(home && pickup && haversineKm(pickup, home) < AT_HOME_KM);
  const [homeFare, setHomeFare] = useState<string | null>(null);
  useEffect(() => {
    setHomeFare(null);
    if (!pickup || !home || atHome) return;
    let gone = false;
    api.post<FareEstimate>("/pricing/estimate", { pickup: { lat: pickup.lat, lng: pickup.lng }, dropoff: { lat: home.lat, lng: home.lng }, requested_at: null })
      .then((e) => { if (!gone) setHomeFare(e.breakdown.final_fare); }).catch(() => undefined);
    return () => { gone = true; };
  }, [pickup?.lat, pickup?.lng, home?.lat, home?.lng, atHome]);
  const sky = useSky();
  const weather = useWeather((s) => s.weather);
  useWeatherAt(api, here);
  const active = trips.find((t) => LIVE.includes(t.status) && !isScheduled(t));
  const unrated = trips.find((t) => t.status === "completed");
  const upcoming = trips.filter(isScheduled).sort((a, b) => a.scheduled_at!.localeCompare(b.scheduled_at!))[0];
  const again = trips
    .filter((t) => (t.status === "completed" || t.status === "rated") && !isErrand(t) && t.dropoff_lat != null)
    .filter((t, i, a) => a.findIndex((x) => x.dropoff_address === t.dropoff_address) === i)
    .slice(0, 2);

  function go(p: Place) {
    setDraft({ dropoff: p, scheduledAt: null, forOther: false, again: null });
    router.push("/quote");
  }
  function startSearch(opts: { later?: boolean; forOther?: boolean } = {}) {
    setDraft({ scheduledAt: opts.later ? "pick" : null, forOther: !!opts.forOther, again: null });
    router.push("/search");
  }
  function rebook(t: Trip) {
    setDraft({
      pickup: { lat: t.pickup_lat, lng: t.pickup_lng, name: short(t.pickup_address), address: t.pickup_address ?? "" },
      dropoff: { lat: t.dropoff_lat!, lng: t.dropoff_lng!, name: short(t.dropoff_address), address: t.dropoff_address ?? "" },
      scheduledAt: null, forOther: false, again: null,
    });
    router.push("/quote");
  }

  const party = upcoming ? null : (
    <View style={[{ borderRadius: 20 }, elevation()]}>
      <PhotoBanner width={width - 32} source={DA_NANG} credit={tr("Ảnh: {0}", "kizamaya, CC BY 2.0")} label={[tr("Tiệc tối nay?"), tr("Hẹn trước, tài xế tới đúng giờ bạn chọn")].join(" ")} onPress={() => startSearch({ later: true })}>
        <View style={onPhoto.row}>
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text numberOfLines={1} style={onPhoto.title}>{tr("Tiệc tối nay?")}</Text>
            <Text numberOfLines={2} style={onPhoto.body}>{tr("Hẹn trước, tài xế tới đúng giờ bạn chọn")}</Text>
          </View>
          <Text style={onPhoto.action}>{tr("Hẹn giờ")}</Text>
        </View>
      </PhotoBanner>
    </View>
  );
  const card = venues.length > 1 ? width - 64 : width - 32;
  const hot = (
    <View>
      <Text accessibilityRole="header" style={[type.title, { paddingHorizontal: 2 }]}>{tr("Quán nhậu hot tháng này")}</Text>
      <FlatList horizontal data={venues} keyExtractor={(v) => v.id} initialNumToRender={2} maxToRenderPerBatch={2} windowSize={3} showsHorizontalScrollIndicator={false} snapToInterval={card + 10} decelerationRate="fast"
        contentContainerStyle={{ gap: 10, paddingHorizontal: 16, paddingTop: 8, paddingBottom: 6 }} style={{ marginHorizontal: -16 }}
        renderItem={({ item: v }) => (
          <View style={[{ borderRadius: 20 }, elevation()]}>
            <VenueCard v={v} width={card} km={pickup ? formatKm(haversineKm(pickup, v)) : null}
              onPress={() => router.push({ pathname: "/pick-point", params: { k: "pickup", go: "1", lat: String(v.lat), lng: String(v.lng), name: v.name, address: v.address, level: "near" } })} />
          </View>
        )} />
    </View>
  );

  return (
    <View style={{ flex: 1, backgroundColor: color.canvas }}>
      <ScrollView contentContainerStyle={{ paddingBottom: TAB_SPACE }}>
      <View style={{ position: "absolute", top: -600, left: 0, right: 0, height: 640, backgroundColor: sky.bg }} />
      <View style={{ backgroundColor: sky.bg, paddingTop: insets.top + 10 }}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 16, zIndex: 1 }}>
          <View style={{ flex: 1 }}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
              <Text numberOfLines={1} style={{ fontFamily: font.regular, fontSize: 14, color: sky.ink, opacity: 0.85, flexShrink: 1 }}>{[greeting(sky.part === "night"), weatherLine(weather, sky.part)].filter(Boolean).join(". ")}</Text>
              <WeatherIcon sky={sky} />
            </View>
            <Text numberOfLines={1} style={{ fontFamily: font.bold, fontSize: 21, lineHeight: 27, letterSpacing: -0.4, color: sky.ink }}>{name ?? tr("Bạn")}</Text>
          </View>
          <Pressable accessibilityRole="button" accessibilityLabel={tr("Tài khoản")} onPress={() => router.push("/(tabs)/account")} style={{ width: 44, height: 44, borderRadius: 22, backgroundColor: sky.deep ? "rgba(255,255,255,0.14)" : "rgba(255,255,255,0.7)", alignItems: "center", justifyContent: "center" }}>
            <Icon name="user" size={26} />
          </Pressable>
        </View>
        <View style={{ paddingHorizontal: 16, paddingTop: 8, zIndex: 1 }}><WeatherCare sky={sky} /></View>
        <RoadScene width={width} sky={sky} />
      </View>
      <View style={{ paddingHorizontal: 16, gap: 12, marginTop: upcoming && !active && !venues.length ? -16 : 12 }}>
        {active ? (
          <Appear>
            <BrandBanner road={false} onPress={() => router.push(`/trip/${active.id}`)} style={{ minHeight: 0, paddingVertical: 14 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
                <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: "#FB8A45" }} />
                <Text style={{ flex: 1, fontFamily: font.semibold, fontSize: 15, color: "#FFFFFF" }}>{tr("Chuyến đang diễn ra, chạm để mở")}</Text>
                <Icon name="chevron-right" size={18} color="#FFFFFF" />
              </View>
            </BrandBanner>
          </Appear>
        ) : venues.length ? hot : party}
        <View style={{ backgroundColor: color.paper, borderRadius: 20, padding: 8, ...elevation() }}>
          <TakeMeHome home={home} atHome={atHome} fare={homeFare} onPress={() => (atHome ? startSearch() : home ? go(home) : router.push({ pathname: "/search", params: { k: "home", go: "1" } }))} />
          <Pressy accessibilityRole="search" accessibilityLabel={tr("Đi nơi khác")} onPress={() => startSearch()}
            style={{ marginTop: 8, height: 52, borderRadius: 14, backgroundColor: color.field, flexDirection: "row", alignItems: "center", gap: 10, paddingLeft: 14, paddingRight: 8 }}>
            <Icon name="search" size={23} />
            <Text numberOfLines={1} style={{ flex: 1, fontFamily: font.semibold, fontSize: 17, color: color.text }}>{tr("Đi nơi khác")}</Text>
            <Pressable accessibilityRole="button" accessibilityLabel={tr("Hẹn giờ")} onPress={() => { tap(); startSearch({ later: true }); }} style={{ height: 40, paddingHorizontal: 12, borderRadius: 11, backgroundColor: color.paper, flexDirection: "row", alignItems: "center", gap: 6 }}>
              <Icon name="clock" size={17} />
              <Text style={{ fontFamily: font.semibold, fontSize: 13.5, color: color.text }}>{tr("Bây giờ")}</Text>
            </Pressable>
          </Pressy>
          <Pressable accessibilityRole="button" onPress={() => router.push({ pathname: "/search", params: { k: "pickup" } })} hitSlop={6} style={{ flexDirection: "row", alignItems: "center", gap: 10, paddingHorizontal: 14, paddingTop: 12, paddingBottom: 8 }}>
            <Icon name="map-pin" size={19} />
            <Text numberOfLines={1} style={[type.caption, { flex: 1, fontSize: 14 }]}>{tr("Đón tại")} <Text style={{ fontFamily: font.semibold, color: color.text }}>{here.name === tr("Vị trí hiện tại") ? here.address : here.name}</Text></Text>
            <Text style={{ fontFamily: font.semibold, fontSize: 14, color: color.primaryDeep }}>{tr("Đổi")}</Text>
          </Pressable>
          {(offBy > 60 && here.name === tr("Vị trí hiện tại")) || (offBy < 0 && here.address === fallback().address) ? (
            <Text style={[type.caption, { color: color.danger, paddingHorizontal: 14, paddingBottom: 8 }]}>
              {offBy < 0 ? tr("Chưa lấy được vị trí của bạn. Chạm Đổi để chọn chỗ đón.") : offBy > 800 ? tr("Điện thoại chỉ cho GoAn vị trí ước chừng. Bật Vị trí chính xác cho app trong Cài đặt.") : tr("Vị trí có thể lệch khoảng {0} m. Chạm Đổi để ghim đúng chỗ đón.", offBy)}
            </Text>
          ) : null}
        </View>

        {unrated && !active ? (
          <Appear>
            <Pressable accessibilityRole="button" onPress={() => router.push(`/trip/${unrated.id}`)} style={{ backgroundColor: color.paper, borderRadius: 20, padding: 16, ...elevation(), flexDirection: "row", alignItems: "center", gap: 12 }}>
              <Icon name="star-solid" size={20} color="#E9A23B" />
              <Text style={{ flex: 1, ...type.bodyStrong }}>{tr("Đánh giá chuyến vừa rồi")}</Text>
              <Icon name="chevron-right" size={18} color={color.muted} />
            </Pressable>
          </Appear>
        ) : null}

        {tripsKnown && !active ? <AskCard /> : null}

        {inspectionDue && !active ? <InspectionCard due={inspectionDue} onBook={() => { tap(); setDraft({ errandType: "inspection" }); router.push("/errand"); }} onUpdate={() => { tap(); router.push("/vehicle"); }} /> : null}

        {notice ? (
          <View accessible style={{ backgroundColor: color.paper, borderRadius: 20, padding: 16, ...elevation(), flexDirection: "row", alignItems: "center", gap: 12 }}>
            <Icon name="ticket" size={24} />
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={type.bodyStrong}>{notice.title}</Text>
              {notice.body ? <Text style={type.caption}>{notice.body}</Text> : null}
            </View>
          </View>
        ) : null}

        <View style={{ flexDirection: "row", gap: 8 }}>
          <ServiceTile title={tr("Hẹn giờ")} illo="calendar" onPress={() => startSearch({ later: true })} />
          <ServiceTile title={tr("Đặt hộ")} illo="people" onPress={() => startSearch({ forOther: true })} />
          <ServiceTile title={tr("Ưu đãi")} illo="ticket" onPress={() => router.push("/promotions")} />
        </View>

        <IlloCard title={tr("Tài xế quanh đây")} subtitle={around?.count ? tr("{0} tài xế đang online trong {1} km", around.count, around.radius_km) : tr("Xem trên bản đồ ai đang nhận chuyến gần bạn")} illo="steering" onPress={() => { tap(); router.push("/nearby"); }} />

        <IlloCard title={tr("Đưa xe đi việc")} subtitle={tr("Đăng kiểm, bảo dưỡng, rửa, sạc. Tài xế lấy xe và trả tận nơi.")} illo="car" onPress={() => { tap(); router.push("/errand"); }} />

        {active ? null : venues.length ? party : null}

        {today.length ? (
          <View style={{ gap: 8 }}>
            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: 2 }}>
              <Text accessibilityRole="header" style={type.title}>{tr("Voucher hôm nay")}</Text>
              <Pressable hitSlop={8} accessibilityRole="button" onPress={() => router.push("/promotions")}><Text style={{ fontFamily: font.semibold, fontSize: 13.5, color: color.primaryDeep }}>{tr("Xem tất cả")}</Text></Pressable>
            </View>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 12, paddingHorizontal: 16, paddingVertical: 10 }} style={{ marginHorizontal: -16, marginVertical: -6 }}>
              {today.map((p) => <View key={p.code} style={[{ borderRadius: 20 }, elevation()]}><TodayVoucher p={p} onUse={() => { tap(); setDraft({ promoCode: p.code }); startSearch(); }} /></View>)}
            </ScrollView>
          </View>
        ) : null}

        <Section title={tr("Địa chỉ quen")} action={<Pressable accessibilityRole="button" hitSlop={8} onPress={() => router.push({ pathname: "/search", params: { k: "other" } })}><Text style={{ fontFamily: font.semibold, fontSize: 13.5, color: color.primaryDeep }}>{tr("Thêm")}</Text></Pressable>}>
          {home ? <PlaceRow icon={home.icon ?? "home"} title={tr("Nhà")} subtitle={home.address} onPress={() => go(home)} /> : <PlaceRow icon="home" title={tr("Thêm địa chỉ nhà")} subtitle={tr("Về nhà chỉ một chạm")} onPress={() => router.push({ pathname: "/search", params: { k: "home" } })} />}
          {work ? <PlaceRow icon={work.icon ?? "briefcase"} title={tr("Công ty")} subtitle={work.address} onPress={() => go(work)} last={!favorites.length} /> : <PlaceRow icon="briefcase" title={tr("Thêm địa chỉ công ty")} subtitle={tr("Hoặc nơi bạn hay tới")} onPress={() => router.push({ pathname: "/search", params: { k: "work" } })} last={!favorites.length} />}
          {favorites.slice(0, 3).map((f, i, a) => <PlaceRow key={f.id ?? f.address} icon={f.icon ?? "map-pin"} title={f.name} subtitle={f.address} onPress={() => go(f)} last={i === a.length - 1} />)}
        </Section>

        {again.length ? (
          <Section title={tr("Đi lại chuyến cũ")}>
            {again.map((t, i) => (
              <PlaceRow key={t.id} icon="rotate-ccw" title={`${short(t.pickup_address)} → ${short(t.dropoff_address)}`} subtitle={`${formatTime(t.completed_at ?? t.requested_at)} · ${formatVnd(paidAmount(t))}`} onPress={() => rebook(t)} last={i === again.length - 1}
                right={<View style={{ height: 32, paddingHorizontal: 12, borderRadius: 16, borderWidth: 1, borderColor: color.border, justifyContent: "center" }}><Text style={{ fontFamily: font.semibold, fontSize: 13, color: color.text }}>{tr("Đặt lại")}</Text></View>} />
            ))}
          </Section>
        ) : null}

        {upcoming ? (
          <Pressable accessibilityRole="button" onPress={() => router.push("/(tabs)/trips")} style={{ backgroundColor: color.paper, borderRadius: 22, padding: 16, ...elevation(), flexDirection: "row", alignItems: "center", gap: 14 }}>
            <View style={{ alignItems: "center", width: 56 }}>
              <Text style={type.caption}>{tr("Đã hẹn")}</Text>
              <Text style={{ fontFamily: font.bold, fontSize: 22, color: color.ink }}>{formatTime(upcoming.scheduled_at)}</Text>
            </View>
            <View style={{ flex: 1 }}><Text numberOfLines={1} style={type.bodyStrong}>{isErrand(upcoming) ? serviceName(upcoming) : short(upcoming.pickup_address)} → {short(tripPlace(upcoming))}</Text><Text style={type.caption}>{tr("GoAn tìm tài xế 20 phút trước giờ hẹn")}</Text></View>
            <Icon name="chevron-right" size={18} color={color.muted} />
          </Pressable>
        ) : null}

        {promos.length ? (
          <Section title={tr("Mã ưu đãi của bạn")} action={<Pressable hitSlop={8} accessibilityRole="button" onPress={() => router.push("/promotions")}><Text style={{ fontFamily: font.semibold, fontSize: 13.5, color: color.primaryDeep }}>{tr("Xem tất cả")}</Text></Pressable>} style={{ backgroundColor: "transparent", paddingHorizontal: 0, flexDirection: "row", gap: 10 }}>
            {promos.map((p) => (
              <Pressable key={p.code} accessibilityRole="button" onPress={() => { setDraft({ promoCode: p.code }); startSearch(); }} style={{ flex: 1, backgroundColor: color.paper, borderRadius: 18, padding: 14, gap: 2, ...elevation() }}>
                <Text style={{ fontFamily: font.bold, fontSize: 15, color: color.primaryDeep }}>{promoHeadline(p)}</Text>
                <Text numberOfLines={2} style={type.caption}>{p.title}</Text>
              </Pressable>
            ))}
          </Section>
        ) : null}
      </View>
      </ScrollView>
    </View>
  );
}
