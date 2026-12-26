/**
 * Mọi thứ vẽ TRÊN bản đồ của GoAn, dùng chung hai app: ghim đón/đến, xe chạy mượt và quay đầu theo
 * hướng đi, đường đi có viền, bản đồ xem trước, và màn kéo bản đồ để chỉnh điểm.
 */
import { useEffect, useMemo, useRef, useState, type ComponentType, type ReactNode } from "react";
import { AccessibilityInfo, ActivityIndicator, Animated, Easing, Pressable, Text, View, type StyleProp, type ViewStyle } from "react-native";
import MapView, { Marker as BaseMarker, Polyline } from "react-native-maps";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import Svg, { Circle as Dot, Ellipse, Path, Rect } from "react-native-svg";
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

export const pt = (p: LL): Pt => ({ latitude: p.lat, longitude: p.lng });
/** Hai góc của một ô vuông quanh điểm — đưa vào `fitTo` để đặt điểm đó giữa bản đồ. */
export const around = (p: LL, half = 0.004): Pt[] => [{ latitude: p.lat - half, longitude: p.lng - half }, { latitude: p.lat + half, longitude: p.lng + half }];

/* ---------- Ghim ---------- */

const PIN = { width: 38, height: 48 };

/** Điểm đón: ghim navy có hình người. Điểm đến: ghim xanh lá có mái nhà — phân biệt được cả khi không nhận màu. */
export function PinShape({ kind }: { kind: "pickup" | "dropoff" }) {
  const fill = kind === "pickup" ? "#13386B" : "#1C8A44";
  return (
    <Svg width={PIN.width} height={PIN.height} viewBox="0 0 38 48">
      <Ellipse cx={19} cy={45.4} rx={6.5} ry={2.2} fill="#0A1018" opacity={0.2} />
      <Path d="M19 45.5C16.6 41.2 4 31.6 4 18.6 4 10 10.7 3 19 3s15 7 15 15.6c0 13-12.6 22.6-15 26.9z" fill={fill} stroke="#FFFFFF" strokeWidth={2.4} strokeLinejoin="round" />
      {kind === "pickup"
        ? <><Dot cx={19} cy={14} r={4} fill="#FFFFFF" /><Path d="M11.6 25.6c.5-4.2 3.5-6.4 7.4-6.4s6.9 2.2 7.4 6.4c-2 1.9-4.6 2.9-7.4 2.9s-5.4-1-7.4-2.9z" fill="#FFFFFF" /></>
        : <Path d="M19 9.6l8.6 7.4h-2.3v8.2c0 .6-.4 1-1 1h-3.2v-5.4h-4.2v5.4h-3.2c-.6 0-1-.4-1-1V17h-2.3z" fill="#FFFFFF" stroke="#FFFFFF" strokeWidth={0.8} strokeLinejoin="round" />}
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

const CAR = 46;

/** Xe nhìn từ trên xuống, đầu xe hướng lên (0 độ = hướng bắc). */
function CarShape() {
  return (
    <Svg width={CAR} height={CAR} viewBox="0 0 46 46">
      <Ellipse cx={23} cy={24.6} rx={10.6} ry={19} fill="#0A1018" opacity={0.18} />
      <Rect x={11.2} y={14.6} width={3.4} height={4.4} rx={1.6} fill="#0E2A52" />
      <Rect x={31.4} y={14.6} width={3.4} height={4.4} rx={1.6} fill="#0E2A52" />
      <Path d="M23 3.6c5.6 0 8.6 1.9 9.3 6.2.5 3.6.7 8.2.7 13.2s-.2 10-.7 13.4c-.6 3.9-3.6 5.6-9.3 5.6s-8.7-1.7-9.3-5.6c-.5-3.4-.7-8.4-.7-13.4s.2-9.6.7-13.2C14.4 5.5 17.4 3.6 23 3.6z" fill="#13386B" stroke="#FFFFFF" strokeWidth={2} />
      <Path d="M15.9 17.2c1.8-2.2 4.2-3.1 7.1-3.1s5.3.9 7.1 3.1l-1.7 5.2c-1.5-.8-3.3-1.2-5.4-1.2s-3.9.4-5.4 1.2z" fill="#CFE0F2" />
      <Path d="M17.6 32.4c1.5.6 3.3.9 5.4.9s3.9-.3 5.4-.9l1.3 3.6c-1.7 1.3-3.9 1.9-6.7 1.9s-5-.6-6.7-1.9z" fill="#A9C1DC" />
      <Rect x={17.4} y={22.8} width={11.2} height={8.8} rx={2.6} fill="#1D4A88" />
      <Path d="M16.2 7.6l3-1.2M29.8 7.6l-3-1.2" stroke="#FFF3C9" strokeWidth={1.9} strokeLinecap="round" />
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

/** Tài xế đang rảnh trên bản đồ ca làm. */
export function MeMarker({ at, active }: { at: LL; active: boolean }) {
  return (
    <GoMarker coordinate={pt(at)} title={tr("Bạn")} zIndex={3}>
      <View style={{ width: 44, height: 44, borderRadius: 22, backgroundColor: active ? "rgba(28,138,68,0.18)" : "rgba(94,104,117,0.18)", alignItems: "center", justifyContent: "center" }}>
        <View style={{ width: 22, height: 22, borderRadius: 11, backgroundColor: active ? "#1C8A44" : "#5E6875", borderWidth: 3.5, borderColor: "#FFFFFF" }} />
      </View>
    </GoMarker>
  );
}

/* ---------- Đường đi ---------- */

/** Đường có viền: nổi trên cả nền sáng lẫn đường phố trắng. */
export function RouteLine({ points, tone = "main" }: { points: Pt[]; tone?: "main" | "approach" | "done" | "next" }) {
  if (points.length < 2) return null;
  const dark = scheme() === "dark";
  const fill = tone === "main" ? (dark ? "#3E9C63" : "#1C8A44") : tone === "approach" ? (dark ? "#7E9CC8" : "#13386B") : tone === "done" ? (dark ? "#4A525C" : "#B4BDC4") : dark ? "#2F5A41" : "#9CCBAC";
  return (
    <>
      <Polyline coordinates={points} strokeColor={dark ? "#0C0E11" : "#FFFFFF"} strokeWidth={9} />
      <Polyline coordinates={points} strokeColor={fill} strokeWidth={tone === "done" ? 4.5 : 5.5} />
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
              <Text allowFontScaling={false} style={{ fontFamily: font.semibold, fontSize: 13, color: color.text }}>{badge}</Text>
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
          <Animated.View style={{ position: "absolute", marginTop: 0, transform: [{ translateY: lift.interpolate({ inputRange: [0, 1], outputRange: [-PIN.height / 2 + 2, -PIN.height / 2 - 10] }) }] }}>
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
