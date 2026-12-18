import * as Location from "expo-location";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Image, Pressable, ScrollView, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Appear, DEMO, DEMO_START, LOGO, Section, Pressy, Tile, color, font, formatTime, formatVnd, paidAmount, tap, type, type Promotion, type Trip, type User, tr, scheme, Icon, type IconName } from "@goan/mobile";
import { api } from "@/api";
import { useRider, type Place } from "@/store";

const LIVE: Trip["status"][] = ["requested", "matching", "matched", "driver_arriving", "qr_verified", "in_progress"];
const fallback = (): Place => ({ lat: 16.0544, lng: 108.2022, name: tr("Vị trí hiện tại"), address: tr("Hải Châu, Đà Nẵng") });

function greeting(): string {
  const h = new Date().getHours();
  return h < 11 ? tr("Chào buổi sáng") : h < 14 ? tr("Chào buổi trưa") : h < 18 ? tr("Chào buổi chiều") : tr("Chào buổi tối");
}
const short = (a: string | null) => (a ? a.split(",")[0]!.trim() : tr("Chuyến lái hộ"));
const isScheduled = (t: Trip) => t.status === "requested" && !!t.scheduled_at && new Date(t.scheduled_at).getTime() - Date.now() > 20 * 60000;

function PlaceRow({ icon, title, subtitle, right, onPress, last }: { icon: IconName; title: string; subtitle: string; right?: React.ReactNode; onPress: () => void; last?: boolean }) {
  return (
    <Pressable accessibilityRole="button" onPress={() => { tap(); onPress(); }} style={({ pressed }) => [{ flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, borderBottomWidth: last ? 0 : 1, borderBottomColor: color.line }, pressed && { opacity: 0.6 }]}>
      <View style={{ width: 34, height: 34, borderRadius: 17, backgroundColor: color.field, alignItems: "center", justifyContent: "center" }}><Icon name={icon} size={16} color={color.text} /></View>
      <View style={{ flex: 1, minWidth: 0 }}>
        <Text numberOfLines={1} style={type.bodyStrong}>{title}</Text>
        <Text numberOfLines={1} style={type.caption}>{subtitle}</Text>
      </View>
      {right}
    </Pressable>
  );
}

/** Thời gian còn lại của voucher, làm tròn kiểu người nói: "còn 3 giờ", "còn 25 phút". */
function timeLeft(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const m = Math.round((new Date(iso).getTime() - Date.now()) / 60000);
  if (m <= 0) return null;
  if (m < 60) return tr("Còn {0} phút", m);
  if (m < 48 * 60) return tr("Còn {0} giờ", Math.floor(m / 60));
  return tr("Còn {0} ngày", Math.floor(m / 1440));
}

/** Voucher dạng cuống vé: bên trái mức giảm, đường răng cưa, bên phải mã và nút Dùng. */
function TodayVoucher({ p, onUse }: { p: Promotion; onUse: () => void }) {
  const value = p.percent_off ? `${p.percent_off}%` : formatVnd(p.amount_off ?? 0).replace(/\.000đ$/, "K");
  const left = timeLeft(p.ends_at);
  const notch = { position: "absolute" as const, left: 92, width: 14, height: 14, borderRadius: 7, backgroundColor: color.paper };
  return (
    <Pressy accessibilityLabel={tr("Voucher {0}: {1}", p.code, p.title)} onPress={p.usable ? onUse : () => undefined}
      style={{ width: 268, height: 104, flexDirection: "row", borderRadius: 14, backgroundColor: p.usable ? color.greenSoft : color.field, overflow: "hidden" }}>
      <View style={{ width: 99, alignItems: "center", justifyContent: "center", gap: 2, paddingHorizontal: 6 }}>
        <Text style={{ fontFamily: font.regular, fontSize: 12, color: color.muted }}>{tr("Giảm")}</Text>
        <Text adjustsFontSizeToFit numberOfLines={1} style={{ fontFamily: font.bold, fontSize: 28, letterSpacing: -0.8, color: p.usable ? color.greenDeep : color.muted }}>{value}</Text>
        {p.max_discount && p.percent_off ? <Text style={{ fontFamily: font.regular, fontSize: 11.5, color: color.muted }}>{tr("tối đa {0}", formatVnd(p.max_discount))}</Text> : null}
      </View>
      <View style={[notch, { top: -7 }]} />
      <View style={[notch, { bottom: -7 }]} />
      <View style={{ width: 0, marginVertical: 12, borderLeftWidth: 1.5, borderStyle: "dashed", borderColor: p.usable ? color.green : color.border }} />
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
            ? <View style={{ height: 28, paddingHorizontal: 12, borderRadius: 14, backgroundColor: color.green, justifyContent: "center" }}><Text style={{ fontFamily: font.bold, fontSize: 13, color: color.onColor }}>{tr("Dùng")}</Text></View>
            : <Text numberOfLines={1} style={{ flexShrink: 1, marginLeft: 8, fontFamily: font.medium, fontSize: 11.5, color: color.muted }}>{p.reason}</Text>}
        </View>
      </View>
    </Pressy>
  );
}

export default function Home() {
  const router = useRouter();
  const { pickup, home, work, favorites, setDraft, syncPlaces } = useRider();
  const [name, setName] = useState<string | null>(null);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [promos, setPromos] = useState<Promotion[]>([]);
  const [today, setToday] = useState<Promotion[]>([]);

  useEffect(() => {
    syncPlaces().catch(() => undefined);
    api.get<User>("/users/me").then((u) => setName(u.full_name)).catch(() => undefined);
    (async () => {
      if (DEMO) return setDraft({ pickup: pickup ?? DEMO_START });
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.status !== "granted") return setDraft({ pickup: pickup ?? fallback() });
      const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
      const [addr] = await Location.reverseGeocodeAsync(pos.coords).catch(() => []);
      setDraft({
        pickup: {
          lat: pos.coords.latitude, lng: pos.coords.longitude, name: tr("Vị trí hiện tại"),
          address: addr ? [addr.streetNumber, addr.street, addr.district].filter(Boolean).join(" ") : tr("Vị trí của bạn"),
        },
      });
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useFocusEffect(useCallback(() => {
    api.get<Trip[]>("/trips").then(setTrips).catch(() => undefined);
    api.get<Promotion[]>("/promotions/today").then(setToday).catch(() => undefined);
    api.get<Promotion[]>("/promotions").then((p) => setPromos(p.filter((x) => x.usable && !x.featured).slice(0, 2))).catch(() => undefined);
  }, []));

  const here = pickup ?? fallback();
  const active = trips.find((t) => LIVE.includes(t.status) && !isScheduled(t));
  const unrated = trips.find((t) => t.status === "completed");
  const upcoming = trips.filter(isScheduled).sort((a, b) => a.scheduled_at!.localeCompare(b.scheduled_at!))[0];
  const again = trips
    .filter((t) => (t.status === "completed" || t.status === "rated") && t.dropoff_lat != null)
    .filter((t, i, a) => a.findIndex((x) => x.dropoff_address === t.dropoff_address) === i)
    .slice(0, 2);

  function go(p: Place) {
    setDraft({ dropoff: p, scheduledAt: null, forOther: false });
    router.push("/quote");
  }
  function startSearch(opts: { later?: boolean; forOther?: boolean } = {}) {
    setDraft({ scheduledAt: opts.later ? "pick" : null, forOther: !!opts.forOther });
    router.push("/search");
  }
  function rebook(t: Trip) {
    setDraft({
      pickup: { lat: t.pickup_lat, lng: t.pickup_lng, name: short(t.pickup_address), address: t.pickup_address ?? "" },
      dropoff: { lat: t.dropoff_lat!, lng: t.dropoff_lng!, name: short(t.dropoff_address), address: t.dropoff_address ?? "" },
      scheduledAt: null, forOther: false,
    });
    router.push("/quote");
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.canvas }} edges={["top"]}>
      <View style={{ backgroundColor: color.paper, paddingHorizontal: 16, paddingTop: 8, paddingBottom: 14, gap: 14 }}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
          <Image source={LOGO.mark} accessibilityIgnoresInvertColors style={[{ width: 30, height: 30 }, scheme() === "dark" && { backgroundColor: "#FFFFFF", borderRadius: 15 }]} resizeMode="contain" />
          <View style={{ flex: 1 }}>
            <Text style={type.caption}>{greeting()}</Text>
            <Text numberOfLines={1} style={{ fontFamily: font.bold, fontSize: 16, color: color.text }}>{name ?? tr("Bạn")}</Text>
          </View>
          <Pressable accessibilityRole="button" accessibilityLabel={tr("Tài khoản")} onPress={() => router.push("/(tabs)/account")} style={{ width: 40, height: 40, borderRadius: 20, backgroundColor: color.field, alignItems: "center", justifyContent: "center" }}>
            <Icon name="user" size={19} color={color.text} />
          </Pressable>
        </View>
        <Pressy accessibilityRole="search" accessibilityLabel={tr("Bạn muốn về đâu?")} onPress={() => startSearch()}
            style={{ height: 50, borderRadius: 12, backgroundColor: color.field, flexDirection: "row", alignItems: "center", gap: 10, paddingLeft: 14, paddingRight: 8 }}>
            <Icon name="search" size={19} color={color.green} />
            <Text style={{ flex: 1, fontFamily: font.medium, fontSize: 16, color: color.muted }}>{tr("Bạn muốn về đâu?")}</Text>
            <Pressable accessibilityRole="button" accessibilityLabel={tr("Hẹn giờ")} onPress={() => { tap(); startSearch({ later: true }); }} style={{ height: 32, paddingHorizontal: 10, borderRadius: 16, backgroundColor: color.paper, flexDirection: "row", alignItems: "center", gap: 4 }}>
              <Icon name="clock" size={13} color={color.text} />
              <Text style={{ fontFamily: font.semibold, fontSize: 13, color: color.text }}>{tr("Bây giờ")}</Text>
            </Pressable>
        </Pressy>
        <Pressable accessibilityRole="button" onPress={() => router.push({ pathname: "/search", params: { k: "pickup" } })} hitSlop={6}>
          <Text numberOfLines={1} style={type.caption}>{tr("Đón tại")} <Text style={{ fontFamily: font.semibold, color: color.text }}>{here.name === tr("Vị trí hiện tại") ? here.address : here.name}</Text> {tr("· đổi")}</Text>
        </Pressable>
      </View>

      <ScrollView contentContainerStyle={{ padding: 16, gap: 16, paddingBottom: 32 }}>
        {active ? (
          <Appear>
            <Pressable accessibilityRole="button" onPress={() => router.push(`/trip/${active.id}`)} style={{ backgroundColor: color.brand, borderRadius: 14, padding: 14, flexDirection: "row", alignItems: "center", gap: 12 }}>
              <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: color.green }} />
              <Text style={{ flex: 1, fontFamily: font.semibold, fontSize: 15, color: color.onColor }}>{tr("Chuyến đang diễn ra · chạm để mở")}</Text>
              <Icon name="chevron-right" size={18} color={color.onColor} mono />
            </Pressable>
          </Appear>
        ) : unrated ? (
          <Appear>
            <Pressable accessibilityRole="button" onPress={() => router.push(`/trip/${unrated.id}`)} style={{ backgroundColor: color.paper, borderRadius: 14, padding: 14, flexDirection: "row", alignItems: "center", gap: 12 }}>
              <Icon name="star" size={18} color="#E9A23B" />
              <Text style={{ flex: 1, ...type.bodyStrong }}>{tr("Chuyến vừa rồi thế nào? Đánh giá tài xế")}</Text>
              <Icon name="chevron-right" size={18} color={color.muted} />
            </Pressable>
          </Appear>
        ) : null}

        <View style={{ backgroundColor: color.paper, borderRadius: 14, paddingVertical: 14, paddingHorizontal: 8, flexDirection: "row" }}>
          <Tile label={tr("Lái hộ")} tint={color.greenSoft} icon={<Icon name="navigation" size={24} color={color.greenDeep} />} onPress={() => startSearch()} />
          <Tile label={tr("Hẹn giờ")} tint={color.navySoft} icon={<Icon name="calendar" size={24} color={color.ink} />} onPress={() => startSearch({ later: true })} />
          <Tile label={tr("Đặt hộ")} tint={color.amberSoft} icon={<Icon name="user-plus" size={24} color={color.warning} />} onPress={() => startSearch({ forOther: true })} />
          <Tile label={tr("Ưu đãi")} tint={color.roseSoft} icon={<Icon name="tag" size={24} color="#B4233F" />} onPress={() => router.push("/promotions")} />
        </View>

        {today.length ? (
          <Section title={tr("Voucher hôm nay")} action={<Pressable hitSlop={8} accessibilityRole="button" onPress={() => router.push("/promotions")}><Text style={{ fontFamily: font.semibold, fontSize: 13.5, color: color.greenDeep }}>{tr("Xem tất cả")}</Text></Pressable>}>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 10, paddingVertical: 6 }} style={{ marginHorizontal: -16 }}>
              <View style={{ width: 6 }} />
              {today.map((p) => <TodayVoucher key={p.code} p={p} onUse={() => { tap(); setDraft({ promoCode: p.code }); startSearch(); }} />)}
              <View style={{ width: 6 }} />
            </ScrollView>
          </Section>
        ) : null}

        <Section title={tr("Địa chỉ quen")} action={<Pressable accessibilityRole="button" hitSlop={8} onPress={() => router.push({ pathname: "/search", params: { k: "other" } })}><Text style={{ fontFamily: font.semibold, fontSize: 13.5, color: color.greenDeep }}>{tr("Thêm")}</Text></Pressable>}>
          {home ? <PlaceRow icon="home" title={tr("Nhà")} subtitle={home.address} onPress={() => go(home)} /> : <PlaceRow icon="home" title={tr("Thêm địa chỉ nhà")} subtitle={tr("Về nhà chỉ một chạm")} onPress={() => router.push({ pathname: "/search", params: { k: "home" } })} />}
          {work ? <PlaceRow icon="briefcase" title={tr("Công ty")} subtitle={work.address} onPress={() => go(work)} last={!favorites.length} /> : <PlaceRow icon="briefcase" title={tr("Thêm địa chỉ công ty")} subtitle={tr("Hoặc nơi bạn hay tới")} onPress={() => router.push({ pathname: "/search", params: { k: "work" } })} last={!favorites.length} />}
          {favorites.slice(0, 3).map((f, i, a) => <PlaceRow key={f.address} icon="heart" title={f.name} subtitle={f.address} onPress={() => go(f)} last={i === a.length - 1} />)}
        </Section>

        {again.length ? (
          <Section title={tr("Đi lại chuyến cũ")}>
            {again.map((t, i) => (
              <PlaceRow key={t.id} icon="rotate-ccw" title={`${short(t.pickup_address)} → ${short(t.dropoff_address)}`} subtitle={`${formatTime(t.completed_at ?? t.requested_at)} · ${formatVnd(paidAmount(t))}`} onPress={() => rebook(t)} last={i === again.length - 1}
                right={<View style={{ height: 32, paddingHorizontal: 12, borderRadius: 16, borderWidth: 1, borderColor: color.border, justifyContent: "center" }}><Text style={{ fontFamily: font.semibold, fontSize: 13 }}>{tr("Đặt lại")}</Text></View>} />
            ))}
          </Section>
        ) : null}

        {upcoming ? (
          <Pressable accessibilityRole="button" onPress={() => router.push("/(tabs)/trips")} style={{ backgroundColor: color.paper, borderRadius: 14, padding: 16, flexDirection: "row", alignItems: "center", gap: 14 }}>
            <View style={{ alignItems: "center", width: 56 }}>
              <Text style={type.caption}>{tr("Đã hẹn")}</Text>
              <Text style={{ fontFamily: font.bold, fontSize: 22, color: color.ink }}>{formatTime(upcoming.scheduled_at)}</Text>
            </View>
            <View style={{ flex: 1 }}><Text numberOfLines={1} style={type.bodyStrong}>{short(upcoming.pickup_address)} → {short(upcoming.dropoff_address)}</Text><Text style={type.caption}>{tr("GoAn tìm tài xế 20 phút trước giờ hẹn")}</Text></View>
            <Icon name="chevron-right" size={18} color={color.muted} />
          </Pressable>
        ) : (
          <Pressable accessibilityRole="button" onPress={() => startSearch({ later: true })} style={{ backgroundColor: color.brand, borderRadius: 14, padding: 16, flexDirection: "row", alignItems: "center", gap: 14 }}>
            <View style={{ flex: 1, gap: 6 }}>
              <Text style={{ fontFamily: font.bold, fontSize: 17, lineHeight: 22, color: color.onColor }}>{tr("Tiệc tối nay? Hẹn tài xế từ bây giờ")}</Text>
              <Text style={{ fontFamily: font.regular, fontSize: 13, lineHeight: 18, color: "#C9D6E6" }}>{tr("Tài xế tới đúng giờ bạn chọn. Huỷ miễn phí trước 30 phút.")}</Text>
              <View style={{ alignSelf: "flex-start", marginTop: 4, height: 32, paddingHorizontal: 14, borderRadius: 16, backgroundColor: color.green, justifyContent: "center" }}><Text style={{ fontFamily: font.bold, fontSize: 13.5, color: color.onColor }}>{tr("Hẹn ngay")}</Text></View>
            </View>
            <Image source={LOGO.mark} style={{ width: 72, height: 72, opacity: 0.95 }} resizeMode="contain" />
          </Pressable>
        )}

        {promos.length ? (
          <Section title={tr("Mã ưu đãi của bạn")} action={<Pressable hitSlop={8} accessibilityRole="button" onPress={() => router.push("/promotions")}><Text style={{ fontFamily: font.semibold, fontSize: 13.5, color: color.greenDeep }}>{tr("Xem tất cả")}</Text></Pressable>} style={{ backgroundColor: "transparent", paddingHorizontal: 0, flexDirection: "row", gap: 10 }}>
            {promos.map((p) => (
              <Pressable key={p.code} accessibilityRole="button" onPress={() => { setDraft({ promoCode: p.code }); startSearch(); }} style={{ flex: 1, backgroundColor: color.paper, borderRadius: 12, padding: 12, borderWidth: 1, borderColor: color.line, gap: 2 }}>
                <Text style={{ fontFamily: font.bold, fontSize: 15, color: color.greenDeep }}>{p.percent_off ? tr("Giảm {0}%", p.percent_off) : tr("Giảm {0}", formatVnd(p.amount_off ?? 0))}</Text>
                <Text numberOfLines={2} style={type.caption}>{p.title}</Text>
              </Pressable>
            ))}
          </Section>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}
