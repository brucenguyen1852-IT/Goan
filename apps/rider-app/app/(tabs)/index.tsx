import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { AppState, FlatList, Image, Pressable, ScrollView, Text, View, useWindowDimensions } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { HELLO, mine, isErrand, isHourly, serviceName, tripPlace, WeatherCare, WeatherIcon, Appear, DEMO, DEMO_START, Pressy, color, font, formatDate, formatTime, formatVnd, tap, type, type Promotion, type Trip, type User, type HomeBanner, type HotVenue, formatKm, type FareEstimate, haversineKm, tr, Icon, type IconName, parseTs, preciseFix, RoadScene, useSky, useWeather, useWeatherAt, weatherLine, StopDot, TAB_SPACE, elevation, addressAt } from "@goan/mobile";
import { api } from "@/api";
import { Bell } from "@/Bell";
import { HomeBanners } from "@/HomeBanners";
import { AskCard } from "@/offers";
import { SayButton } from "@/Say";
import { useRider, type Place } from "@/store";
import { syncCard } from "@/tripCard";
import { useVenuePhoto } from "@/venues";

const LIVE: Trip["status"][] = ["requested", "matching", "matched", "driver_arriving", "qr_verified", "in_progress"];
const running = (t: Trip) => LIVE.includes(t.status) && !isScheduled(t);
const fallback = (): Place => ({ lat: 16.0544, lng: 108.2022, name: tr("Vị trí hiện tại"), address: tr("Hải Châu, Đà Nẵng") });

function greeting(dark: boolean): string {
  const h = new Date().getHours();
  return mine(HELLO[h >= 5 && h < 11 ? "morning" : h >= 11 && h < 14 ? "noon" : h >= 14 && h < 18 && !(dark && h >= 17) ? "afternoon" : "night"]);
}
const short = (a: string | null) => (a ? a.split(",")[0]!.trim() : tr("Chuyến lái hộ"));
const isScheduled = (t: Trip) => t.status === "requested" && !!t.scheduled_at && parseTs(t.scheduled_at).getTime() - Date.now() > 20 * 60000;

const link = () => ({ fontFamily: font.semibold, fontSize: 14, color: color.primaryDeep });

function Heading({ title, onAll }: { title: string; onAll?: () => void }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingBottom: 10 }}>
      <Text accessibilityRole="header" style={[type.title, { fontSize: 20, lineHeight: 26, fontFamily: font.bold }]}>{title}</Text>
      {onAll ? <Pressable hitSlop={12} accessibilityRole="button" onPress={onAll}><Text style={link()}>{tr("Xem tất cả")}</Text></Pressable> : null}
    </View>
  );
}

function Slim({ icon, title, sub, onPress }: { icon: IconName; title: string; sub?: string | null; onPress?: () => void }) {
  return (
    <Pressable accessibilityRole={onPress ? "button" : undefined} disabled={!onPress} onPress={() => { tap(); onPress?.(); }} style={({ pressed }) => [{ backgroundColor: color.paper, borderRadius: 16, paddingHorizontal: 14, paddingVertical: 12, minHeight: 56, flexDirection: "row", alignItems: "center", gap: 12, opacity: pressed ? 0.75 : 1 }, elevation()]}>
      <Icon name={icon} size={24} />
      <View style={{ flex: 1 }}>
        <Text style={type.bodyStrong}>{title}</Text>
        {sub ? <Text style={type.caption}>{sub}</Text> : null}
      </View>
      {onPress ? <Icon name="chevron-right" size={18} color={color.muted} /> : null}
    </Pressable>
  );
}

function Service({ icon, title, onPress }: { icon: IconName; title: string; onPress: () => void }) {
  return (
    <View style={{ width: "33.33%", paddingHorizontal: 4 }}>
      <Pressy accessibilityLabel={title} onPress={onPress} style={{ alignItems: "center", gap: 4 }}>
        <View style={{ width: 68, height: 62, alignItems: "center", justifyContent: "center" }}><Icon name={icon} size={56} /></View>
        <Text numberOfLines={2} style={{ fontFamily: font.semibold, fontSize: 13, lineHeight: 17, textAlign: "center", color: color.text }}>{title}</Text>
      </Pressy>
    </View>
  );
}

function Chip({ icon, title, onPress, label }: { icon?: IconName; title: string; label?: string; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} hitSlop={4} onPress={() => { tap(); onPress(); }} style={({ pressed }) => ({ height: 40, maxWidth: 190, paddingHorizontal: 12, borderRadius: 20, backgroundColor: color.field, flexDirection: "row", alignItems: "center", gap: 7, opacity: pressed ? 0.7 : 1 })}>
      {icon ? <Icon name={icon} size={18} mono /> : null}
      <Text numberOfLines={1} style={{ flexShrink: 1, fontFamily: font.semibold, fontSize: 14, color: color.text }}>{title}</Text>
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
        <Text adjustsFontSizeToFit numberOfLines={1} style={{ fontFamily: font.bold, fontSize: 30, letterSpacing: -0.8, color: p.usable ? color.primaryDeep : color.muted }}>{value}</Text>
        {p.max_discount && p.percent_off ? <Text style={{ fontFamily: font.regular, fontSize: 12, color: color.muted }}>{tr("tối đa {0}", formatVnd(p.max_discount))}</Text> : null}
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
          <Text style={{ fontFamily: font.semibold, fontSize: 12, letterSpacing: 0.6, color: color.text }}>{p.code}</Text>
          {p.usable
            ? <View style={{ height: 28, paddingHorizontal: 12, borderRadius: 14, backgroundColor: color.primary, justifyContent: "center" }}><Text style={{ fontFamily: font.bold, fontSize: 13, color: color.onPrimary }}>{tr("Dùng")}</Text></View>
            : <Text numberOfLines={1} style={{ flexShrink: 1, marginLeft: 8, fontFamily: font.medium, fontSize: 12, color: color.muted }}>{p.reason}</Text>}
        </View>
      </View>
    </Pressy>
  );
}

const VENUE_W = 168;

function VenueCard({ v, km, onPress }: { v: HotVenue; km: string | null; onPress: () => void }) {
  const { photo, broken } = useVenuePhoto(v);
  return (
    <Pressy accessibilityLabel={[v.sponsored ? tr("Quảng cáo") : null, v.name, v.dishes, v.address, km].filter(Boolean).join(". ")} onPress={onPress} style={{ width: VENUE_W, gap: 8 }}>
      <View style={{ width: VENUE_W, height: 126, borderRadius: 16, overflow: "hidden", backgroundColor: color.field, alignItems: "center", justifyContent: "center" }}>
        {photo ? <Image source={{ uri: photo.url }} onError={broken} resizeMode="cover" style={{ width: VENUE_W, height: 126 }} /> : <Icon name="food" size={44} color={color.muted} />}
      </View>
      <View>
        <Text numberOfLines={1} style={type.bodyStrong}>{v.name}</Text>
        <Text numberOfLines={1} style={type.caption}>{[v.sponsored ? tr("Quảng cáo") : null, km ?? v.address].filter(Boolean).join(", ")}</Text>
      </View>
    </Pressy>
  );
}

function InspectionCard({ due, onBook, onUpdate }: { due: string; onBook: () => void; onUpdate: () => void }) {
  const left = Math.round((Date.parse(due) - Date.parse(new Date(Date.now() + 7 * 3600_000).toISOString().slice(0, 10))) / 86400_000);
  if (!(left <= 30)) return null;
  const day = due.split("-").reverse().join("/");
  return left < 0
    ? <Slim icon="calendar" title={tr("Xe đã quá hạn đăng kiểm")} sub={day} onPress={onUpdate} />
    : <Slim icon="calendar" title={left === 0 ? tr("Hôm nay hết hạn đăng kiểm") : tr("Còn {0} ngày là hết hạn đăng kiểm", left)} sub={tr("Đặt tài xế đưa xe đi")} onPress={onBook} />;
}

const AT_HOME_KM = 0.3;

function TakeMeHome({ home, atHome, fare, onPress }: { home: Place | null; atHome: boolean; fare: string | null; onPress: () => void }) {
  const title = atHome ? tr("Gọi tài xế lái hộ") : tr("Đưa tôi về nhà");
  const price = !atHome && fare ? formatVnd(fare) : null;
  return (
    <Pressy accessibilityLabel={[title, atHome ? null : home?.address, price].filter(Boolean).join(". ")} onPress={onPress}
      style={{ minHeight: 60, borderRadius: 16, backgroundColor: color.primary, flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 18, paddingVertical: 14 }}>
      <Icon name={atHome ? "steering" : "home"} size={44} style={{ marginLeft: -11, marginRight: -7, marginVertical: -12 }} />
      <Text style={{ flex: 1, fontFamily: font.bold, fontSize: 20, lineHeight: 27, letterSpacing: -0.4, color: color.onPrimary }}>{title}</Text>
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
  const [vouchers, setVouchers] = useState<Promotion[]>([]);
  const [venues, setVenues] = useState<HotVenue[]>([]);
  const [banners, setBanners] = useState<HomeBanner[]>([]);

  useEffect(() => {
    syncPlaces().catch(() => undefined);
    useRider.getState().syncProfile().catch(() => undefined);
    api.get<User>("/users/me").then((u) => setName(u.full_name)).catch(() => undefined);
  }, []);

  const [offBy, setOffBy] = useState(0);
  const locatedAt = useRef(0);
  const locate = useCallback(async () => {
    const auto = () => { const p = useRider.getState().pickup; return !p || p.name === tr("Vị trí hiện tại") || p.address === tr("Vị trí của bạn"); };
    if (!auto() || (useRider.getState().pickup && Date.now() - locatedAt.current < 60_000)) return;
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

  const load = useCallback(() => {
    api.get<Trip[]>("/trips").then((t) => { setTrips(t); setTripsKnown(true); syncCard(t.find(running)?.id); }).catch(() => undefined);
  }, []);

  useFocusEffect(useCallback(() => {
    load();
    const sub = AppState.addEventListener("change", (s) => { if (s === "active") load(); });
    api.get<HotVenue[]>("/places/hot").then(setVenues).catch(() => undefined);
    api.get<HomeBanner[]>("/offers/banners").then(setBanners).catch(() => undefined);
    const list = (path: string) => api.get<Promotion[]>(path).catch(() => null);
    Promise.all([list("/promotions/today"), list("/promotions")]).then(([today, all]) => {
      if (today || all) setVouchers([...(today ?? []), ...(all ?? []).filter((x) => x.usable && !today?.some((t) => t.code === x.code) && (!today || !x.featured)).slice(0, 2)]);
    });
    return () => sub.remove();
  }, [load]));

  const here = pickup ?? fallback();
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
  const active = trips.find(running);
  useFocusEffect(useCallback(() => {
    if (!active?.id) return;
    const timer = setInterval(() => { if (AppState.currentState === "active") load(); }, 20000);
    return () => clearInterval(timer);
  }, [active?.id, load]));
  const unrated = trips.find((t) => t.status === "completed");
  const upcoming = trips.filter(isScheduled).sort((a, b) => a.scheduled_at!.localeCompare(b.scheduled_at!))[0];
  function go(p: Place) {
    setDraft({ dropoff: p, scheduledAt: null, forOther: false, again: null });
    router.push("/quote");
  }
  function startSearch(opts: { later?: boolean; forOther?: boolean } = {}) {
    setDraft({ scheduledAt: opts.later ? "pick" : null, forOther: !!opts.forOther, again: null });
    router.push("/search");
  }
  const where = here.name === tr("Vị trí hiện tại") ? here.address : here.name;
  const lost = (offBy > 60 && here.name === tr("Vị trí hiện tại")) || (offBy < 0 && here.address === fallback().address);
  const strip = { marginHorizontal: -16 };
  const stripIn = { paddingHorizontal: 16, gap: 12 };

  return (
    <View style={{ flex: 1, backgroundColor: color.canvas }}>
      <ScrollView contentContainerStyle={{ paddingBottom: TAB_SPACE + 12 }}>
      <View style={{ position: "absolute", top: -600, left: 0, right: 0, height: 640, backgroundColor: sky.bg }} />
      <View style={{ backgroundColor: sky.bg, paddingTop: insets.top + 12 }}>
        <View style={{ flexDirection: "row", alignItems: "flex-start", gap: 12, paddingHorizontal: 16, zIndex: 1 }}>
          <View style={{ flex: 1, gap: 2 }}>
            <Text numberOfLines={1} style={{ fontFamily: font.medium, fontSize: 15, lineHeight: 20, color: sky.ink }}>{name ?? tr("Bạn")}</Text>
            <Text accessibilityRole="header" style={{ fontFamily: font.bold, fontSize: 25, lineHeight: 32, letterSpacing: -0.6, color: sky.ink }}>{greeting(sky.part === "night")}</Text>
            <WeatherCare sky={sky} />
          </View>
          <View style={{ alignItems: "flex-end", marginTop: -10 }}>
            <View style={{ marginRight: -10 }}><Bell color={sky.ink} /></View>
            {weather?.temp_c != null ? (
              <View accessible accessibilityLabel={weatherLine(weather, sky.part) ?? undefined} style={{ flexDirection: "row", alignItems: "center", gap: 5 }}>
                <WeatherIcon sky={sky} size={20} color={sky.ink} />
                <Text style={{ fontFamily: font.bold, fontSize: 15, color: sky.ink }}>{Math.round(weather.temp_c)}°</Text>
              </View>
            ) : null}
          </View>
        </View>
        <RoadScene width={width} sky={sky} />
      </View>

      <View style={{ paddingHorizontal: 16, gap: 12, marginTop: -14 }}>
        {active ? <Appear><Slim icon="steering" title={tr("Chuyến đang diễn ra")} onPress={() => router.push(`/trip/${active.id}`)} /></Appear> : null}
        <View style={{ backgroundColor: color.paper, borderRadius: 24, padding: 12, ...elevation() }}>
          <Pressable accessibilityRole="button" accessibilityLabel={`${tr("Đón tại")} ${where}`} onPress={() => { tap(); router.push({ pathname: "/search", params: { k: "pickup" } }); }} style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", gap: 14, minHeight: 46, paddingHorizontal: 8, opacity: pressed ? 0.6 : 1 })}>
            <StopDot kind="pickup" />
            <Text numberOfLines={1} style={[type.body, { flex: 1 }]}><Text style={{ color: color.muted }}>{tr("Đón tại")} </Text>{where}</Text>
          </Pressable>
          <View style={{ flexDirection: "row", alignItems: "center", minHeight: 58, marginTop: 4, paddingRight: 5, borderRadius: 16, borderWidth: 1.5, borderColor: color.primary, backgroundColor: color.canvas }}>
            <Pressable accessibilityRole="search" onPress={() => { tap(); startSearch(); }} style={({ pressed }) => ({ flex: 1, flexDirection: "row", alignItems: "center", gap: 12, minHeight: 55, paddingLeft: 14, opacity: pressed ? 0.6 : 1 })}>
              <Icon name="search" size={22} color={color.primary} />
              <Text numberOfLines={1} style={{ flex: 1, fontFamily: font.medium, fontSize: 17, lineHeight: 24, color: color.hint }}>{tr("GoAn đưa bạn đến đâu?")}</Text>
            </Pressable>
            <SayButton />
          </View>
          {lost ? (
            <Text style={[type.caption, { color: color.danger, paddingHorizontal: 8, paddingBottom: 4 }]}>
              {offBy < 0 ? tr("Chưa lấy được vị trí của bạn. Chạm địa chỉ trên cùng để chọn chỗ đón.") : offBy > 800 ? tr("Điện thoại chỉ cho GoAn vị trí ước chừng. Bật Vị trí chính xác cho app trong Cài đặt.") : tr("Vị trí có thể lệch khoảng {0} m. Chạm địa chỉ trên cùng để ghim lại.", offBy)}
            </Text>
          ) : null}
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginHorizontal: -12 }} contentContainerStyle={{ paddingHorizontal: 16, paddingVertical: 8, gap: 8 }}>
            {!home ? <Chip icon="home" title={tr("Thêm nhà")} onPress={() => router.push({ pathname: "/search", params: { k: "home" } })} /> : null}
            {work ? <Chip icon={work.icon ?? "briefcase"} title={tr("Công ty")} label={`${tr("Công ty")}. ${work.address}`} onPress={() => go(work)} /> : null}
            {favorites.map((f) => <Chip key={f.id ?? f.address} icon={f.icon ?? "map-pin"} title={f.name} label={`${f.name}. ${f.address}`} onPress={() => go(f)} />)}
            <Chip title={tr("Thêm")} label={tr("Thêm địa chỉ quen")} onPress={() => router.push({ pathname: "/search", params: { k: "other" } })} />
          </ScrollView>
          <TakeMeHome home={home} atHome={atHome} fare={homeFare} onPress={() => (atHome ? startSearch() : home ? go(home) : router.push({ pathname: "/search", params: { k: "home", go: "1" } }))} />
        </View>

        {upcoming ? <Slim icon="calendar" title={tr("Đã hẹn {0}", `${formatTime(upcoming.scheduled_at)}, ${formatDate(upcoming.scheduled_at)}`)} sub={`${isErrand(upcoming) || isHourly(upcoming) ? serviceName(upcoming) : short(upcoming.pickup_address)} → ${short(tripPlace(upcoming))}`} onPress={() => router.push("/(tabs)/trips")} /> : null}
        {unrated && !active ? <Slim icon="star-solid" title={tr("Đánh giá chuyến vừa rồi")} onPress={() => router.push(`/trip/${unrated.id}`)} /> : null}
        {inspectionDue && !active ? <InspectionCard due={inspectionDue} onBook={() => { setDraft({ errandType: "inspection" }); router.push("/errand"); }} onUpdate={() => router.push("/vehicle")} /> : null}

        <View style={{ flexDirection: "row", flexWrap: "wrap", rowGap: 10, paddingVertical: 0 }}>
          <Service icon="calendar" title={tr("Hẹn giờ")} onPress={() => startSearch({ later: true })} />
          <Service icon="pickup" title={tr("Đặt hộ")} onPress={() => startSearch({ forOther: true })} />
          <Service icon="clock" title={tr("Thuê theo giờ")} onPress={() => router.push("/hourly")} />
          <Service icon="car" title={tr("Đưa xe đi việc")} onPress={() => router.push("/errand")} />
          <Service icon="party" title={tr("Gói tiệc")} onPress={() => router.push("/party")} />
          <Service icon="steering" title={tr("Tài xế quanh đây")} onPress={() => router.push("/nearby")} />
        </View>

        {banners.length && !active ? <HomeBanners items={banners} screenWidth={width} /> : null}

        {venues.length && !active ? (
          <View style={{ paddingTop: 4 }}>
            <Heading title={tr("Quán nhậu hot tháng này")} />
            <FlatList horizontal data={venues} keyExtractor={(v) => v.id} initialNumToRender={3} maxToRenderPerBatch={2} windowSize={3} showsHorizontalScrollIndicator={false} snapToInterval={VENUE_W + 12} decelerationRate="fast"
              contentContainerStyle={stripIn} style={strip}
              renderItem={({ item: v }) => <VenueCard v={v} km={pickup ? formatKm(haversineKm(pickup, v)) : null} onPress={() => router.push(`/venue/${v.id}`)} />} />
          </View>
        ) : null}

        {vouchers.length ? (
          <View style={{ paddingTop: 12 }}>
            <Heading title={tr("Ưu đãi")} onAll={() => router.push("/promotions")} />
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={[stripIn, { paddingBottom: 12 }]} style={[strip, { marginBottom: -12 }]}>
              {vouchers.map((p) => <View key={p.code} style={[{ borderRadius: 20 }, elevation()]}><TodayVoucher p={p} onUse={() => { setDraft({ promoCode: p.code }); startSearch(); }} /></View>)}
            </ScrollView>
          </View>
        ) : null}

        {tripsKnown && !active ? <AskCard /> : null}
      </View>
      </ScrollView>
    </View>
  );
}
