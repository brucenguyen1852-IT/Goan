/**
 * Mọi thứ vẽ TRÊN bản đồ của GoAn, dùng chung hai app: ghim đón/đến, xe chạy mượt và quay đầu theo
 * hướng đi, đường đi có viền, bản đồ xem trước, và màn kéo bản đồ để chỉnh điểm.
 */
import { useEffect, useMemo, useRef, useState, type ComponentType, type ReactNode } from "react";
import { AccessibilityInfo, ActivityIndicator, Animated, Easing, Pressable, Text, View, type StyleProp, type ViewStyle } from "react-native";
import MapView, { Marker as BaseMarker, Polyline } from "react-native-maps";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import Svg, { Circle as Dot, Ellipse, Path } from "react-native-svg";
import { Icon, type IconName } from "./Icon";
import { haversineKm } from "./format";
import { tr } from "./i18n";
import { preciseFix } from "./location";
import { MAP_PROVIDER, MAP_STYLE } from "./mapStyle";
import { addressAt, type FoundPlace } from "./places";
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

const PIN = { width: 44, height: 54 };

/**
 * Hai ghim khác nhau ngay ở dáng, không chỉ ở màu: điểm đón là ghim tròn navy có người đang vẫy xe,
 * điểm đến là ghim hình ngôi nhà xanh sáng cửa. Người mù màu hay nhìn lướt lúc lái vẫn phân biệt được.
 */
export function PinShape({ kind }: { kind: "pickup" | "dropoff" }) {
  return (
    <Svg width={PIN.width} height={PIN.height} viewBox="0 0 44 54">
      <Ellipse cx={22} cy={51} rx={7} ry={2.4} fill="#0A1018" opacity={0.22} />
      {kind === "pickup" ? (
        <>
          <Path d="M22 51 15.6 37.7a18 18 0 1 1 12.8 0z" fill="#13386B" stroke="#FFFFFF" strokeWidth={2.6} strokeLinejoin="round" />
          <Dot cx={20} cy={13.5} r={4} fill="#FFFFFF" />
          <Path d="M12.8 32v-4.5c0-4.6 2.8-7.5 7.200-7.5 2.300 0 4.200.8 5.5 2.300V32z" fill="#FFFFFF" />
          <Path d="M23.5 24.5 29.8 12.5" stroke="#FFFFFF" strokeWidth={3.4} strokeLinecap="round" />
          <Path d="M32.7 15.5l2.300.9M31.8 9l1.900-1.6" stroke="#FFB81C" strokeWidth={2} strokeLinecap="round" />
        </>
      ) : (
        <>
          <Path d="M22 3 40.5 17.5V35a3.5 3.5 0 0 1-3.5 3.5h-8.6L22 51l-6.4-12.5H7A3.5 3.5 0 0 1 3.5 35V17.5z" fill="#1C8A44" stroke="#FFFFFF" strokeWidth={2.6} strokeLinejoin="round" />
          <Path d="M10 19.6 22 10.2l12 9.4" fill="none" stroke="#FFFFFF" strokeWidth={3.2} strokeLinejoin="round" />
          <Path d="M13.5 21.5 22 15l8.5 6.5V33h-17z" fill="#FFFFFF" />
          <Path d="M19 23.5h6V33h-6z" fill="#FFB81C" />
        </>
      )}
    </Svg>
  );
}

export function PinMarker({ at, kind, title }: { at: Pt; kind: "pickup" | "dropoff"; title?: string }) {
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
 * đâu ngay cả khi bản đồ thu nhỏ; sọc xanh trên nóc là dấu nhận xe GoAn.
 */
function CarShape() {
  return (
    <Svg width={CAR} height={CAR} viewBox="0 0 76 76">
      <Path d="M31 22 19 2h38L45 22z" fill="#FFB81C" opacity={0.3} /><Path d="M32.5 22 26 8h24l-6.5 14z" fill="#FFB81C" opacity={0.38} />
      <Ellipse cx={38} cy={40} rx={13.5} ry={22} fill="#0A1018" opacity={0.18} />
      <Path d="M23.5 31h4v5h-4a1.5 1.5 0 0 1-1.5-1.5v-2a1.5 1.5 0 0 1 1.5-1.5zM52.5 31h-4v5h4a1.5 1.5 0 0 0 1.5-1.5v-2a1.5 1.5 0 0 0-1.5-1.5z" fill="#13386B" stroke="#FFFFFF" strokeWidth={1.2} />
      <Path d="M38 17c6.5 0 10 2.3 10.8 7 .5 3.6.7 8.6.7 14s-.2 10.8-.7 14.4C48 57 44.5 59 38 59s-10-2-10.8-6.6c-.5-3.6-.7-9-.7-14.4s.2-10.4.7-14C28 19.3 31.5 17 38 17z" fill="#13386B" stroke="#FFFFFF" strokeWidth={2.2} />
      <Path d="M29.8 32.5c2.2-2.5 4.9-3.5 8.2-3.5s6 1 8.2 3.5L44.5 38c-1.9-.8-4-1.2-6.5-1.2s-4.6.4-6.5 1.2z" fill="#D9E8F8" />
      <Path d="M32 48.8c1.7.6 3.7.9 6 .9s4.3-.3 6-.9l1.4 4.2c-1.9 1.3-4.3 1.9-7.4 1.9s-5.5-.6-7.4-1.9z" fill="#A9C3E2" />
      <Path d="M35.4 37.8h5.2v10.5h-5.2z" fill="#3DB168" />
      <Path d="M29.5 22.2l4-2.2M46.5 22.2l-4-2.2" stroke="#FFD675" strokeWidth={2.6} /><Path d="M30 56.2l3 1M46 56.2l-3 1" stroke="#FF6B57" strokeWidth={2} />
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

/** Tài xế đang rảnh: vô lăng, không phải chấm tròn vô danh. Xanh khi đang nhận chuyến, xám khi nghỉ. */
export function MeMarker({ at, active }: { at: LL; active: boolean }) {
  const fill = active ? "#1C8A44" : "#5E6875";
  return (
    <GoMarker coordinate={pt(at)} title={tr("Bạn")} zIndex={3}>
      <View style={{ width: 60, height: 60 }}>
        <Svg width={60} height={60} viewBox="0 0 60 60">
          <Dot cx={30} cy={30} r={29} fill={fill} opacity={0.16} />
          <Dot cx={30} cy={30} r={19.5} fill={fill} stroke="#FFFFFF" strokeWidth={3} />
          <Dot cx={30} cy={30} r={10.5} fill="none" stroke="#FFFFFF" strokeWidth={3.2} />
          <Path d="M19.8 28.8c6.6-2 13.8-2 20.4 0M30 32v8.5" fill="none" stroke="#FFFFFF" strokeWidth={3} />
          <Dot cx={30} cy={30.5} r={3.2} fill="#FFFFFF" />
        </Svg>
      </View>
    </GoMarker>
  );
}

/** Nhãn khu đông khách trên bản đồ ca làm. */
export function ZoneMarker({ at, name, note }: { at: Pt; name: string; note: string }) {
  return (
    <GoMarker coordinate={at} title={name}>
      <View style={{ maxWidth: 190, flexDirection: "row", alignItems: "center", gap: 7, backgroundColor: color.paper, borderRadius: 10, paddingLeft: 6, paddingRight: 10, paddingVertical: 5, borderWidth: 1, borderColor: color.border }}>
        <View style={{ width: 26, height: 26, borderRadius: 7, backgroundColor: "#1C8A44", alignItems: "center", justifyContent: "center" }}><Icon name="demand" size={16} color="#FFFFFF" /></View>
        <View style={{ flexShrink: 1 }}>
          <Text allowFontScaling={false} numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 12.5, color: color.text }}>{name}</Text>
          <Text allowFontScaling={false} numberOfLines={1} style={{ fontFamily: font.medium, fontSize: 11.5, color: color.greenDeep }}>{note}</Text>
        </View>
      </View>
    </GoMarker>
  );
}

/* ---------- Đường đi ---------- */

/** Đường có viền, tuyến chính có vạch kẻ trắng như con đường trong logo. */
export function RouteLine({ points, tone = "main" }: { points: Pt[]; tone?: "main" | "approach" | "done" | "next" }) {
  if (points.length < 2) return null;
  const dark = scheme() === "dark";
  const fill = tone === "main" ? (dark ? "#3E9C63" : "#1C8A44") : tone === "approach" ? (dark ? "#7E9CC8" : "#13386B") : tone === "done" ? (dark ? "#4A525C" : "#B4BDC4") : dark ? "#2F5A41" : "#9CCBAC";
  return (
    <>
      <Polyline coordinates={points} strokeColor={dark ? "#0C0E11" : "#FFFFFF"} strokeWidth={tone === "main" ? 10 : 9} />
      <Polyline coordinates={points} strokeColor={fill} strokeWidth={tone === "done" ? 4.5 : tone === "main" ? 7 : 5.5} />
      {tone === "main" ? <Lane coordinates={points} strokeColor="rgba(255,255,255,0.9)" strokeWidth={1.6} dash={[7, 8]} /> : null}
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
export function RoutePreview({ pickup, dropoff, points, car, badge, style, still, pad, children }: { pickup: LL; dropoff: LL | null; points?: LL[] | null; car?: LL | null; badge?: string | null; style?: StyleProp<ViewStyle>; still?: boolean; pad?: Pad; children?: ReactNode }) {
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
        {dropoff ? <PinMarker at={pt(dropoff)} kind="dropoff" title={tr("Điểm đến")} /> : null}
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
export function PointPicker({ start, kind, title, confirm, onPick, onBack }: { start: LL; kind: "pickup" | "dropoff"; title: string; confirm: string; onPick: (p: FoundPlace) => void | Promise<void>; onBack: () => void }) {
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
          {looking ? <View style={{ flexDirection: "row", gap: 10, alignItems: "center" }}><ActivityIndicator color={color.green} /><Text style={type.caption}>{tr("Đang lấy địa chỉ…")}</Text></View> : (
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
