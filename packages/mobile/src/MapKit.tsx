/**
 * Mọi thứ vẽ TRÊN bản đồ của GoAn, dùng chung hai app: ghim đón/đến, xe chạy mượt và quay đầu theo
 * hướng đi, đường đi có viền, bản đồ xem trước, và màn kéo bản đồ để chỉnh điểm.
 */
import { useEffect, useMemo, useRef, useState, type ComponentType, type ReactNode } from "react";
import { AccessibilityInfo, ActivityIndicator, Animated, Easing, Pressable, Text, View, type StyleProp, type ViewStyle } from "react-native";
import MapView, { Circle, Marker as BaseMarker, Polyline } from "react-native-maps";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import Svg, { Ellipse, Path } from "react-native-svg";
import { Icon, type IconName } from "./Icon";
import { haversineKm } from "./format";
import { tr } from "./i18n";
import { preciseFix } from "./location";
import { MAP_PROVIDER, MAP_STYLE } from "./mapStyle";
import { addressAt, type FoundPlace } from "./places";
import { ART, House, Person, PinBody } from "./Scenery";
import { fetchRouteInfo, splitRoute, toCoords, type LL, type RouteInfo } from "./route";
import { color, elevation, font, scheme, type } from "./theme";
import { Button, tap } from "./ui";

export type Pt = { latitude: number; longitude: number };
interface Pad { top: number; right: number; bottom: number; left: number }

// Bộ chuyển bản đồ (maps.native / maps.web) có thêm vài thuộc tính so với thư viện gốc.
export const GoMap = MapView as unknown as ComponentType<{
  style?: StyleProp<ViewStyle>; children?: ReactNode; initialRegion?: object; provider?: unknown; customMapStyle?: unknown;
  showsUserLocation?: boolean; scrollEnabled?: boolean; zoomEnabled?: boolean; pointerEvents?: string;
  fitTo?: Pt[]; fitKey?: string; fitPad?: Pad; onUserPan?: () => void; onCenterChange?: (c: Pt) => void;
}>;
export const GoMarker = BaseMarker as unknown as ComponentType<{
  coordinate: Pt; title?: string; children?: ReactNode; anchor?: "center" | "bottom"; size?: { width: number; height: number }; live?: boolean; zIndex?: number;
}>;

// `dash` (px) là thuộc tính riêng của hai bộ chuyển.
const Lane = Polyline as unknown as ComponentType<{ coordinates: Pt[]; strokeColor: string; strokeWidth: number; dash: [number, number] }>;

export const pt = (p: LL): Pt => ({ latitude: p.lat, longitude: p.lng });
/** Hai góc của một ô vuông quanh điểm — đưa vào `fitTo` để đặt điểm đó giữa bản đồ. */
export const around = (p: LL, half = 0.004): Pt[] => [{ latitude: p.lat - half, longitude: p.lng - half }, { latitude: p.lat + half, longitude: p.lng + half }];

/* ---------- Ghim ---------- */

const PIN = { width: 48, height: 58 };

/**
 * Hai ghim khác nhau ở cả màu lẫn hình bên trong: điểm đón là ghim cổ vịt có bóng người, điểm đến là ghim
 * cam có ngôi nhà. Người mù màu hay nhìn lướt lúc lái vẫn phân biệt được.
 */
export type PinKind = "pickup" | "dropoff" | "work";

/** Cờ lê trong ghim "nơi làm việc" (gara, trạm đăng kiểm): để ngôi nhà ở đó là tưởng xe đã về nhà. */
function Wrench() {
  const d = "M24.5 35.5 L32.5 27.5 M37.6 20.6 a6 6 0 1 0 2.8 2.8";
  return (
    <>
      <Path d={d} fill="none" stroke={ART.line} strokeWidth={6.6} strokeLinecap="round" />
      <Path d={d} fill="none" stroke={ART.steel} strokeWidth={3} strokeLinecap="round" />
    </>
  );
}

export function PinShape({ kind }: { kind: PinKind }) {
  return (
    <Svg width={PIN.width} height={PIN.height} viewBox="0 0 48 58">
      <Ellipse cx={24} cy={54.5} rx={7} ry={2.4} fill="#0A1018" opacity={0.22} />
      <PinBody x={24} y={54} s={0.92} fill={kind === "pickup" ? ART.tealLight : ART.road}>
        {kind === "pickup" ? <Person x={32} y={27} s={0.95} /> : kind === "work" ? <Wrench /> : <House x={32} y={38.5} s={0.45} />}
      </PinBody>
    </Svg>
  );
}

export function PinMarker({ at, kind, title }: { at: Pt; kind: PinKind; title?: string }) {
  return (
    <GoMarker coordinate={at} title={title} anchor="bottom" size={PIN} zIndex={2}>
      <View style={PIN}><PinShape kind={kind} /></View>
    </GoMarker>
  );
}

/* ---------- Xe ---------- */

const CAR = 76;

/**
 * Xe nhìn từ trên xuống, đầu xe hướng lên (0 độ = hướng bắc). Chùm đèn pha cho biết xe đang quay về
 * đâu ngay cả khi bản đồ thu nhỏ; cùng màu thân, kính, đèn với xe trong bộ biểu tượng.
 */
function CarShape() {
  const body = "M38 14C45.5 14 49.500 17 50.300 22C51 26.500 51.300 33 51.300 39S51 51 50.300 55C49.500 60 45.500 62.500 38 62.500S26.500 60 25.700 55C25 51 24.700 45 24.700 39S25 26.500 25.700 22C26.500 17 30.500 14 38 14Z";
  const o = { stroke: ART.line, strokeWidth: 1.3, strokeLinejoin: "round" as const, strokeLinecap: "round" as const };
  return (
    <Svg width={CAR} height={CAR} viewBox="0 0 76 76">
      <Path d="M30 20 17 0h42L46 20z" fill={ART.sun} opacity={0.45} />
      <Path d={body} fill="#FFFFFF" stroke="#FFFFFF" strokeWidth={6} />
      <Path d="M25 29h-3.500a2 2 0 0 0-2 2v2.500a1.500 1.500 0 0 0 1.500 1.500h4zM51 29h3.500a2 2 0 0 1 2 2v2.500a1.500 1.500 0 0 1-1.500 1.500h-4z" fill={ART.body} {...o} />
      <Path d={body} fill={ART.body} {...o} />
      <Path d="M29.500 32c2.500-2.600 5.200-3.600 8.500-3.600s6 1 8.500 3.600l-1.800 6.500c-2-.8-4.200-1.200-6.700-1.200s-4.700.4-6.700 1.200z" fill={ART.glass} {...o} />
      <Path d="M31.300 38.500c2-.8 4.200-1.200 6.700-1.200s4.700.4 6.700 1.200v11c-2 .7-4.200 1-6.700 1s-4.700-.3-6.700-1z" fill={ART.roof} {...o} />
      <Path d="M31.300 49.500c2 .7 4.200 1 6.700 1s4.700-.3 6.700-1l1.300 4.700c-2.200 1.300-4.800 1.900-8 1.900s-5.800-.6-8-1.900z" fill={ART.glass} {...o} />
      <Path d="M29.500 20.800l3.600-2M46.500 20.800l-3.600-2" stroke={ART.glow} strokeWidth={3.2} strokeLinecap="round" />
      <Path d="M29.800 58.600l3 .9M46.200 58.600l-3 .9" stroke={ART.coral} strokeWidth={2.6} strokeLinecap="round" />
    </Svg>
  );
}

function bearing(a: LL, b: LL): number {
  const y = (b.lng - a.lng) * Math.cos((a.lat * Math.PI) / 180), x = b.lat - a.lat;
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
}

/**
 * Trượt đều từ vị trí cũ sang vị trí mới thay vì nhảy. GPS tới 1–3 giây một lần: nhảy từng nấc thì
 * khách không biết xe đang chạy hay app đang đơ. Quay đầu xe theo góc ngắn nhất.
 */
function useGlide(target: LL): LL & { heading: number } {
  const [now, setNow] = useState({ ...target, heading: 0 });
  const cur = useRef(now);
  const calm = useRef(false);
  useEffect(() => { AccessibilityInfo.isReduceMotionEnabled().then((v) => { calm.current = v; }).catch(() => undefined); }, []);
  useEffect(() => {
    const from = cur.current;
    const m = haversineKm(from, target) * 1000;
    if (m < 1) return;
    // Dưới 5 m là GPS rung: dời xe nhưng giữ nguyên hướng, không để xe quay tại chỗ.
    const to = m < 5 ? from.heading : bearing(from, target);
    const turn = ((to - from.heading + 540) % 360) - 180;
    const put = (k: number) => {
      const t = Math.min(1, k * 2.2);
      cur.current = { lat: from.lat + (target.lat - from.lat) * k, lng: from.lng + (target.lng - from.lng) * k, heading: from.heading + turn * t };
      setNow(cur.current);
    };
    if (calm.current || m > 1500) return put(1);
    const start = Date.now(), span = 1100;
    const timer = setInterval(() => {
      const k = Math.min(1, (Date.now() - start) / span);
      put(k);
      if (k >= 1) clearInterval(timer);
    }, 50);
    return () => clearInterval(timer);
  }, [target.lat, target.lng]);
  return now;
}

export function CarMarker({ at, title }: { at: LL; title?: string }) {
  const p = useGlide(at);
  return (
    <GoMarker coordinate={pt(p)} title={title} live zIndex={3}>
      <View style={{ width: CAR, height: CAR, transform: [{ rotate: `${p.heading}deg` }] }}><CarShape /></View>
    </GoMarker>
  );
}

/** Tài xế đang rảnh: vô lăng của bộ biểu tượng. Đậm khi đang nhận chuyến, xám khi nghỉ. */
export function MeMarker({ at, active }: { at: LL; active: boolean }) {
  return (
    <GoMarker coordinate={pt(at)} title={tr("Bạn")} zIndex={3}>
      <View style={{ width: 64, height: 64, borderRadius: 32, alignItems: "center", justifyContent: "center", backgroundColor: active ? "rgba(13,79,79,0.24)" : "rgba(110,133,142,0.24)" }}>
        <View style={{ width: 46, height: 46, borderRadius: 23, backgroundColor: "#FFFFFF", alignItems: "center", justifyContent: "center" }}><Icon name="steering" size={34} solid={active} /></View>
      </View>
    </GoMarker>
  );
}

/** Bản đồ "Tài xế quanh đây" của khách: vòng tròn phạm vi, điểm đón và các tài xế đang rảnh. */
export function DriversMap({ center, radiusKm, spots, bottom, nonce }: { center: LL; radiusKm: number; spots: LL[]; bottom: number; nonce: number }) {
  const insets = useSafeAreaInsets();
  return (
    <GoMap provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ flex: 1 }}
      fitTo={around(center, radiusKm / 111)} fitKey={`${center.lat.toFixed(4)},${center.lng.toFixed(4)},${nonce}`} fitPad={{ top: insets.top + 20, right: 8, bottom, left: 8 }}
      initialRegion={{ ...pt(center), latitudeDelta: 0.07, longitudeDelta: 0.07 }}>
      <Circle center={pt(center)} radius={radiusKm * 1000} fillColor="rgba(13,79,79,0.08)" strokeColor="rgba(13,79,79,0.45)" />
      <PinMarker at={pt(center)} kind="pickup" title={tr("Điểm đón")} />
      {/* Khoá theo toạ độ: máy chủ cố ý không cho biết ghim nào là của ai. */}
      {spots.map((p) => (
        <GoMarker key={`${p.lat},${p.lng}`} coordinate={pt(p)} title={tr("Tài xế đang rảnh")} zIndex={3}>
          <View style={[{ width: 40, height: 40, borderRadius: 20, backgroundColor: "#FFFFFF", borderWidth: 2, borderColor: "#0D4F4F", alignItems: "center", justifyContent: "center" }]}><Icon name="steering" size={26} /></View>
        </GoMarker>
      ))}
    </GoMap>
  );
}

/** Nhãn khu đông khách trên bản đồ ca làm. */
export function ZoneMarker({ at, name, note }: { at: Pt; name: string; note: string }) {
  return (
    <GoMarker coordinate={at} title={name}>
      <View style={{ maxWidth: 190, flexDirection: "row", alignItems: "center", gap: 7, backgroundColor: color.paper, borderRadius: 10, paddingLeft: 6, paddingRight: 10, paddingVertical: 5, borderWidth: 1, borderColor: color.border }}>
        <Icon name="demand" size={23} />
        <View style={{ flexShrink: 1 }}>
          <Text allowFontScaling={false} numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 12.5, color: color.text }}>{name}</Text>
          <Text allowFontScaling={false} numberOfLines={1} style={{ fontFamily: font.medium, fontSize: 11.5, color: color.primaryDeep }}>{note}</Text>
        </View>
      </View>
    </GoMarker>
  );
}

/* ---------- Đường đi ---------- */

/** Con đường cam vạch kẻ trắng của logo, viền đậm như nét của bộ biểu tượng. */
export function RouteLine({ points, tone = "main" }: { points: Pt[]; tone?: "main" | "approach" | "done" | "next" }) {
  if (points.length < 2) return null;
  const dark = scheme() === "dark";
  const loud = tone === "main" || tone === "approach";
  const fill = tone === "main" ? ART.road : tone === "approach" ? ART.tealLight : tone === "done" ? (dark ? "#4A525C" : "#B4BDC4") : dark ? "#7A4A26" : "#FDBA84";
  return (
    <>
      <Polyline coordinates={points} strokeColor={loud ? (dark ? "#06171A" : ART.line) : dark ? "#0A1F21" : "#FFFFFF"} strokeWidth={tone === "main" ? 11 : 9} />
      <Polyline coordinates={points} strokeColor={fill} strokeWidth={tone === "done" ? 4.5 : tone === "main" ? 7 : 5.5} />
      {tone === "main" ? <Lane coordinates={points} strokeColor="rgba(255,255,255,0.95)" strokeWidth={1.8} dash={[7, 8]} /> : null}
    </>
  );
}

export interface LiveRoute { done: Pt[]; left: Pt[]; km: number; min: number; road: boolean }

/**
 * Đường từ xe tới đích, cập nhật khi xe chạy. Chỉ hỏi lại máy chủ bản đồ khi xe rời khỏi đường hơn
 * 120 m (đi đường khác), không hỏi theo từng lần GPS.
 */
export function useLiveRoute(from: LL | null, to: LL | null, initial?: RouteInfo | null): LiveRoute | null {
  const key = to ? `${to.lat},${to.lng}` : "";
  const [info, setInfo] = useState<{ key: string; r: RouteInfo } | null>(null);
  const asked = useRef({ key: "", at: 0 });
  const base = info?.key === key ? info.r : initial ?? null;
  const cut = useMemo(() => (base && from ? splitRoute(base.points, from) : null), [base, from?.lat, from?.lng]);
  const lost = !!from && !!to && (!base || !cut || cut.offM > 120);
  useEffect(() => {
    if (!lost || !from || !to) return;
    if (asked.current.key === key && Date.now() - asked.current.at < 20_000) return;
    asked.current = { key, at: Date.now() };
    fetchRouteInfo(from, to).then((r) => setInfo({ key, r }));
    // Xét lại theo vị trí xe; bộ chặn 20 giây ở trên giữ cho không hỏi dồn.
  }, [lost, key, from?.lat, from?.lng]); // eslint-disable-line react-hooks/exhaustive-deps
  return useMemo(() => {
    if (!base || !cut) return null;
    const whole = splitRoute(base.points, base.points[0]!).leftKm || 1;
    const share = Math.min(1, cut.leftKm / whole);
    return { done: toCoords(cut.done), left: toCoords(cut.left), km: base.km * share, min: Math.max(1, Math.round(base.min * share)), road: base.road };
  }, [base, cut]);
}

/** Bản đồ xem trước một tuyến: trang báo giá, chi tiết chuyến, lời mời chuyến. */
export function RoutePreview({ pickup, dropoff, points, car, badge, style, still, pad, work, children }: { work?: boolean; pickup: LL; dropoff: LL | null; points?: LL[] | null; car?: LL | null; badge?: string | null; style?: StyleProp<ViewStyle>; still?: boolean; pad?: Pad; children?: ReactNode }) {
  const line = points && points.length > 1 ? toCoords(points) : dropoff ? [pt(pickup), pt(dropoff)] : [];
  const mid = line.length > 2 ? line[Math.floor(line.length / 2)]! : null;
  const all = [pt(pickup), ...(dropoff ? [pt(dropoff)] : []), ...line, ...(car ? [pt(car)] : [])];
  return (
    <View style={[{ overflow: "hidden", backgroundColor: color.map }, style]}>
      <GoMap provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ flex: 1 }} scrollEnabled={!still} zoomEnabled={!still} pointerEvents={still ? "none" : "auto"}
        fitTo={all} fitKey={`${pickup.lat},${pickup.lng},${dropoff?.lat},${line.length},${!!car}`} fitPad={pad ?? { top: 58, right: 40, bottom: 24, left: 40 }}
        initialRegion={{ ...pt(pickup), latitudeDelta: 0.03, longitudeDelta: 0.03 }}>
        <RouteLine points={line} />
        <PinMarker at={pt(pickup)} kind="pickup" title={tr("Điểm đón")} />
        {dropoff ? <PinMarker at={pt(dropoff)} kind={work ? "work" : "dropoff"} title={work ? tr("Nơi làm việc") : tr("Điểm đến")} /> : null}
        {car ? <MeMarker at={car} active /> : null}
        {badge && mid ? (
          <GoMarker key={badge} coordinate={mid} zIndex={4}>
            <View style={[{ backgroundColor: color.paper, borderRadius: 14, paddingHorizontal: 11, paddingVertical: 6 }, elevation()]}>
              <Text numberOfLines={1} allowFontScaling={false} style={{ fontFamily: font.semibold, fontSize: 13, color: color.text }}>{badge}</Text>
            </View>
          </GoMarker>
        ) : null}
      </GoMap>
      {children}
    </View>
  );
}

export function MapButton({ icon, label, text, onPress, style }: { icon: IconName; label: string; text?: string; onPress: () => void; style?: object }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={() => { tap(); onPress(); }}
      style={({ pressed }) => [{ position: "absolute", minWidth: 44, height: 44, borderRadius: 22, paddingHorizontal: text ? 14 : 0, flexDirection: "row", gap: 7, backgroundColor: color.paper, alignItems: "center", justifyContent: "center" }, elevation(), pressed && { opacity: 0.8 }, style]}>
      <Icon name={icon} size={20} color={color.text} />
      {text ? <Text style={{ fontFamily: font.semibold, fontSize: 14, color: color.text }}>{text}</Text> : null}
    </Pressable>
  );
}

/* ---------- Chỉnh điểm trên bản đồ ---------- */

/**
 * Ghim đứng yên giữa khung, người dùng kéo bản đồ bên dưới. Dễ hơn kéo ghim: ngón tay không che
 * mất đúng chỗ đang cần nhìn. Đón đúng cổng là việc GPS không tự làm được.
 */
export function PointPicker({ start, kind, title, confirm, onPick, onBack }: { start: LL; kind: PinKind; title: string; confirm: string; onPick: (p: FoundPlace) => void | Promise<void>; onBack: () => void }) {
  const insets = useSafeAreaInsets();
  const [focus, setFocus] = useState({ p: start, n: 0 });
  const [at, setAt] = useState(start);
  const [place, setPlace] = useState<FoundPlace | null>(null);
  const [looking, setLooking] = useState(true);
  const [finding, setFinding] = useState(false);
  const [saving, setSaving] = useState(false);
  const lift = useRef(new Animated.Value(0)).current;
  const move = (up: boolean) => Animated.timing(lift, { toValue: up ? 1 : 0, duration: up ? 120 : 180, easing: Easing.out(Easing.quad), useNativeDriver: true }).start();

  useEffect(() => {
    setLooking(true);
    let alive = true;
    const t = setTimeout(() => {
      addressAt(at.lat, at.lng).catch(() => null).then((p) => { if (alive) { setPlace(p); setLooking(false); } });
    }, 450);
    return () => { alive = false; clearTimeout(t); };
  }, [at.lat, at.lng]);

  async function mine() {
    setFinding(true);
    const f = await preciseFix().catch(() => null);
    setFinding(false);
    if (f) { setFocus((x) => ({ p: { lat: f.lat, lng: f.lng }, n: x.n + 1 })); setAt({ lat: f.lat, lng: f.lng }); }
  }

  return (
    <View style={{ flex: 1, backgroundColor: color.canvas }}>
      <View style={{ flex: 1 }}>
        <GoMap provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ flex: 1 }} showsUserLocation
          fitTo={around(focus.p, 0.0016)} fitKey={String(focus.n)} fitPad={{ top: 0, right: 0, bottom: 0, left: 0 }}
          initialRegion={{ ...pt(start), latitudeDelta: 0.004, longitudeDelta: 0.004 }}
          onUserPan={() => move(true)}
          onCenterChange={(c) => { move(false); if (haversineKm({ lat: c.latitude, lng: c.longitude }, at) > 0.003) setAt({ lat: c.latitude, lng: c.longitude }); }} />
        <View pointerEvents="none" style={{ position: "absolute", top: 0, right: 0, bottom: 0, left: 0, alignItems: "center", justifyContent: "center" }}>
          <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: "rgba(10,16,24,0.28)" }} />
          <Animated.View style={{ position: "absolute", marginTop: 0, transform: [{ translateY: lift.interpolate({ inputRange: [0, 1], outputRange: [-PIN.height / 2 + 3, -PIN.height / 2 - 9] }) }] }}>
            <PinShape kind={kind} />
          </Animated.View>
        </View>
        <MapButton icon="arrow-left" label={tr("Quay lại")} onPress={onBack} style={{ top: insets.top + 10, left: 16 }} />
        <MapButton icon="crosshair" label={tr("Về vị trí của tôi")} text={finding ? tr("Đang định vị…") : undefined} onPress={mine} style={{ right: 16, bottom: 38 }} />
      </View>
      <View style={{ marginTop: -22, borderTopLeftRadius: 26, borderTopRightRadius: 26, backgroundColor: color.paper, padding: 20, paddingBottom: Math.max(insets.bottom, 20), gap: 14 }}>
        <Text accessibilityRole="header" style={type.title}>{title}</Text>
        <View accessibilityLiveRegion="polite" style={{ minHeight: 46, justifyContent: "center" }}>
          {looking ? <View style={{ flexDirection: "row", gap: 10, alignItems: "center" }}><ActivityIndicator color={color.primary} /><Text style={type.caption}>{tr("Đang lấy địa chỉ…")}</Text></View> : (
            <>
              <Text numberOfLines={1} style={type.bodyStrong}>{place?.name ?? tr("Điểm bạn chọn trên bản đồ")}</Text>
              <Text numberOfLines={2} style={type.caption}>{place?.address || tr("Kéo bản đồ để đặt mũi ghim đúng chỗ")}</Text>
            </>
          )}
        </View>
        <Button title={confirm} loading={saving} disabled={looking} onPress={async () => {
          setSaving(true);
          const spot = `${at.lat.toFixed(5)}, ${at.lng.toFixed(5)}`;
          try { await onPick({ lat: at.lat, lng: at.lng, name: place?.name ?? tr("Điểm bạn chọn trên bản đồ"), address: place?.address || place?.name || spot }); }
          finally { setSaving(false); }
        }} />
      </View>
    </View>
  );
}
