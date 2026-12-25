/**
 * Khối dùng chung cho màn chuyến của hai app: bản đồ phía trên, tấm thông tin cuộn được phía
 * dưới, nút hành động chính luôn dính đáy. Nút chính nằm trong phần cuộn thì máy nhỏ hoặc cỡ
 * chữ lớn là bị cắt mất đúng lúc cần bấm nhất.
 */
import { useEffect, useMemo, useRef, useState, type ComponentType, type ReactNode } from "react";
import { AccessibilityInfo, Animated, Easing, KeyboardAvoidingView, Linking, Modal, Platform, Pressable, ScrollView, Text, View } from "react-native";
import MapView, { Marker, Polyline } from "react-native-maps";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Icon, type IconName } from "./Icon";
import { formatVnd } from "./format";
import { tr } from "./i18n";
import { MAP_PROVIDER, MAP_STYLE } from "./mapStyle";
import { parsePolyline, toCoords } from "./route";
import { color, elevation, font, type } from "./theme";
import type { Trip, TripContact } from "./types";
import { Button, H1, P, tap } from "./ui";

type Pt = { latitude: number; longitude: number };

// Bộ chuyển bản đồ (maps.native / maps.web) có thêm fitTo/fitKey so với thư viện gốc.
const FitMap = MapView as unknown as ComponentType<Record<string, unknown> & { children?: ReactNode }>;

/** Bản đồ chuyến: tự thu phóng cho thấy đủ các điểm khi sang chặng mới; còn lại để người dùng kéo xem. */
export function TripMap({ trip, car, carTitle, focus, approach, onBack }: { trip: Trip; car: Pt | null; carTitle: string; focus: "pickup" | "route"; approach?: Pt[] | null; onBack: () => void }) {
  const insets = useSafeAreaInsets();
  const [again, setAgain] = useState(0);
  const pickup = { latitude: trip.pickup_lat, longitude: trip.pickup_lng };
  const dropoff = trip.dropoff_lat != null && trip.dropoff_lng != null ? { latitude: trip.dropoff_lat, longitude: trip.dropoff_lng } : null;
  const route = useMemo(() => (trip.route_polyline ? toCoords(parsePolyline(trip.route_polyline)) : dropoff ? [pickup, dropoff] : []), [trip.route_polyline, trip.dropoff_lat]); // eslint-disable-line react-hooks/exhaustive-deps
  const points = focus === "pickup" && car ? [car, pickup] : [pickup, ...(dropoff ? [dropoff] : []), ...(car ? [car] : [])];
  return (
    <View style={{ flex: 1 }}>
      <FitMap provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ flex: 1 }} fitTo={points} fitKey={`${focus}-${!!car}-${again}`}
        initialRegion={{ ...pickup, latitudeDelta: 0.03, longitudeDelta: 0.03 }}>
        {route.length > 1 ? <Polyline coordinates={route} strokeColor={color.green} strokeWidth={5} /> : null}
        {approach && approach.length > 1 ? <Polyline coordinates={approach} strokeColor={color.ink} strokeWidth={5} /> : null}
        <Marker coordinate={pickup} pinColor={color.ink} title={tr("Điểm đón")} />
        {dropoff ? <Marker coordinate={dropoff} pinColor={color.green} title={tr("Điểm đến")} /> : null}
        {car ? <Marker coordinate={car} title={carTitle}><View style={{ width: 26, height: 26, borderRadius: 13, backgroundColor: color.brand, borderWidth: 4, borderColor: "#FFFFFF" }} /></Marker> : null}
      </FitMap>
      <MapButton icon="home" label={tr("Về trang chủ")} onPress={onBack} style={{ top: insets.top + 10, left: 16 }} />
      <MapButton icon="crosshair" label={tr("Xem toàn bộ chuyến")} onPress={() => setAgain((n) => n + 1)} style={{ right: 16, bottom: 36 }} />
    </View>
  );
}

export function MapButton({ icon, label, onPress, style }: { icon: IconName; label: string; onPress: () => void; style: object }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={() => { tap(); onPress(); }}
      style={({ pressed }) => [{ position: "absolute", width: 44, height: 44, borderRadius: 22, backgroundColor: color.paper, alignItems: "center", justifyContent: "center" }, elevation(), pressed && { opacity: 0.8 }, style]}>
      <Icon name={icon} size={20} />
    </Pressable>
  );
}

/** Tấm thông tin dưới bản đồ. Phần giữa cuộn, `footer` luôn thấy. */
export function TripSheet({ children, footer, ratio = 0.58 }: { children: ReactNode; footer?: ReactNode; ratio?: number }) {
  const insets = useSafeAreaInsets();
  return (
    <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={[{ height: `${ratio * 100}%`, marginTop: -22, borderTopLeftRadius: 26, borderTopRightRadius: 26, backgroundColor: color.canvas, overflow: "hidden" }]}>
      <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: 16, paddingTop: 20, gap: 12 }}>{children}</ScrollView>
      {footer ? <View style={{ paddingHorizontal: 16, paddingTop: 10, paddingBottom: Math.max(insets.bottom, 14), gap: 4, backgroundColor: color.paper, borderTopWidth: 1, borderTopColor: color.line }}>{footer}</View> : null}
    </KeyboardAvoidingView>
  );
}

export function SheetCard({ children, style }: { children: ReactNode; style?: object }) {
  return <View style={[{ backgroundColor: color.paper, borderRadius: 20, padding: 14, gap: 12 }, style]}>{children}</View>;
}

/** Bốn chặng của chuyến. Đoạn đã qua tô đậm: nhìn một cái là biết đang ở đâu. */
export function TripSteps({ step }: { step: 0 | 1 | 2 | 3 }) {
  const names = [tr("Tài xế tới"), tr("Nhận xe"), tr("Trên đường"), tr("Tới nơi")];
  return (
    <View accessibilityLabel={tr("Bước {0} trên 4: {1}", step + 1, names[step])} style={{ flexDirection: "row", gap: 6 }}>
      {names.map((n, i) => (
        <View key={n} style={{ flex: 1, gap: 5 }}>
          <View style={{ height: 4, borderRadius: 2, backgroundColor: i <= step ? color.green : color.border }} />
          <Text numberOfLines={1} style={{ fontFamily: i === step ? font.semibold : font.regular, fontSize: 12, color: i === step ? color.text : color.muted }}>{n}</Text>
        </View>
      ))}
    </View>
  );
}

const initials = (name: string) => name.trim().split(/\s+/).slice(-2).map((w) => w[0]?.toUpperCase() ?? "").join("");

/** Thẻ người ở đầu bên kia: tên, uy tín, nút gọi và nhắn đặt ngay cạnh. */
export function PersonCard({ who, role, onChat, children }: { who: TripContact; role: "driver" | "rider"; onChat?: () => void; children?: ReactNode }) {
  const name = who.name ?? (role === "driver" ? tr("Tài xế") : tr("Khách"));
  const facts = role === "driver"
    ? [who.total_trips > 0 ? tr("{0} chuyến", who.total_trips) : tr("Tài xế mới"), who.years_experience ? tr("{0} năm lái xe", who.years_experience) : null].filter(Boolean).join(", ")
    : tr("Khách của chuyến này");
  return (
    <SheetCard>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
        <View style={{ width: 48, height: 48, borderRadius: 24, backgroundColor: color.brand, alignItems: "center", justifyContent: "center" }}>
          <Text allowFontScaling={false} style={{ fontFamily: font.semibold, fontSize: 17, color: "#FFFFFF" }}>{initials(name)}</Text>
        </View>
        <View style={{ flex: 1, gap: 1 }}>
          <Text numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 16.5, letterSpacing: -0.2, color: color.text }}>{name}</Text>
          <View style={{ flexDirection: "row", alignItems: "center", gap: 5 }}>
            {who.rating_avg ? <><Icon name="star-solid" size={14} color="#E09A1A" accent="#E09A1A" /><Text style={{ fontFamily: font.semibold, fontSize: 13, color: color.text }}>{Number(who.rating_avg).toFixed(1).replace(".", ",")}</Text></> : null}
            <Text numberOfLines={1} style={[type.caption, { flexShrink: 1 }]}>{facts}</Text>
          </View>
        </View>
        {onChat ? <RoundButton icon="message-circle" label={tr("Nhắn tin")} onPress={onChat} /> : null}
        {who.phone ? <RoundButton icon="phone" label={tr("Gọi {0}", name)} onPress={() => { Linking.openURL(`tel:${who.phone}`).catch(() => undefined); }} fill /> : null}
      </View>
      {children}
    </SheetCard>
  );
}

function RoundButton({ icon, label, onPress, fill }: { icon: IconName; label: string; onPress: () => void; fill?: boolean }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={() => { tap(); onPress(); }}
      style={({ pressed }) => ({ width: 46, height: 46, borderRadius: 23, alignItems: "center", justifyContent: "center", backgroundColor: fill ? color.green : color.field, opacity: pressed ? 0.75 : 1 })}>
      <Icon name={icon} size={20} color={fill ? "#FFFFFF" : color.text} mono={fill} />
    </Pressable>
  );
}

/** Hàng thao tác phụ (Chia sẻ, SOS, Chỉ đường…). */
export function QuickActions({ items }: { items: { icon: IconName; label: string; onPress: () => void; danger?: boolean }[] }) {
  return (
    <View style={{ flexDirection: "row", gap: 8 }}>
      {items.map((a) => (
        <Pressable key={a.label} accessibilityRole="button" onPress={() => { tap(); a.onPress(); }}
          style={({ pressed }) => ({ flex: 1, minHeight: 48, borderRadius: 16, paddingHorizontal: 8, flexDirection: "row", gap: 8, alignItems: "center", justifyContent: "center", backgroundColor: a.danger ? color.roseSoft : color.paper, opacity: pressed ? 0.75 : 1 })}>
          <Icon name={a.icon} size={18} color={a.danger ? color.danger : color.text} />
          <Text numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 14, color: a.danger ? color.danger : color.text }}>{a.label}</Text>
        </Pressable>
      ))}
    </View>
  );
}

/** Dòng đón → đến. */
export function RouteLines({ from, to }: { from: string; to: string }) {
  return (
    <View style={{ flexDirection: "row", gap: 12 }}>
      <View style={{ alignItems: "center", paddingTop: 6, paddingBottom: 6 }}>
        <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: color.ink }} />
        <View style={{ width: 2, flex: 1, minHeight: 14, backgroundColor: color.border, marginVertical: 3 }} />
        <View style={{ width: 10, height: 10, borderRadius: 3, backgroundColor: color.green }} />
      </View>
      <View style={{ flex: 1, gap: 12 }}>
        <Text numberOfLines={2} style={type.body}>{from}</Text>
        <Text numberOfLines={2} style={type.bodyStrong}>{to}</Text>
      </View>
    </View>
  );
}

/** Đang tìm tài xế: vạch chạy qua lại đều, chậm. Bật Giảm chuyển động thì vạch đứng yên. */
export function SearchBar() {
  const v = useRef(new Animated.Value(0)).current;
  const w = useRef(new Animated.Value(300)).current;
  useEffect(() => {
    let loop: Animated.CompositeAnimation | null = null;
    AccessibilityInfo.isReduceMotionEnabled().then((reduce) => {
      if (reduce) return v.setValue(0.5);
      loop = Animated.loop(Animated.sequence([
        Animated.timing(v, { toValue: 1, duration: 1500, easing: Easing.inOut(Easing.cubic), useNativeDriver: true }),
        Animated.timing(v, { toValue: 0, duration: 1500, easing: Easing.inOut(Easing.cubic), useNativeDriver: true }),
      ]));
      loop.start();
    }).catch(() => undefined);
    return () => loop?.stop();
  }, [v]);
  return (
    <View accessibilityRole="progressbar" accessibilityLabel={tr("Đang tìm tài xế")} onLayout={(e) => w.setValue(e.nativeEvent.layout.width)} style={{ height: 5, borderRadius: 3, backgroundColor: color.border, overflow: "hidden" }}>
      <Animated.View style={{ width: "34%", height: 5, borderRadius: 3, backgroundColor: color.green, transform: [{ translateX: Animated.multiply(Animated.multiply(v, 0.66), w) }] }} />
    </View>
  );
}

/** Tấm trượt từ đáy có tiêu đề, dùng cho mọi câu hỏi trong chuyến. */
export function BottomSheet({ open, onClose, title, note, children }: { open: boolean; onClose: () => void; title: string; note?: string; children: ReactNode }) {
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={open} transparent animationType="slide" onRequestClose={onClose}>
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={{ flex: 1 }}>
        <Pressable style={{ flex: 1, backgroundColor: color.scrim }} onPress={onClose} accessibilityLabel={tr("Đóng")} />
        <View style={{ backgroundColor: color.paper, borderTopLeftRadius: 26, borderTopRightRadius: 26, padding: 20, paddingBottom: Math.max(insets.bottom, 20), gap: 12 }}>
          <H1>{title}</H1>
          {note ? <P muted>{note}</P> : null}
          {children}
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

/** Chọn một lý do rồi xác nhận (huỷ chuyến). */
export function ReasonSheet({ open, onClose, title, note, reasons, value, onChange, confirm, keep, busy, onConfirm }: { open: boolean; onClose: () => void; title: string; note: string; reasons: string[]; value: string | null; onChange: (r: string) => void; confirm: string; keep: string; busy?: boolean; onConfirm: () => void }) {
  return (
    <BottomSheet open={open} onClose={onClose} title={title} note={note}>
      <View accessibilityRole="radiogroup">
        {reasons.map((r, i) => (
          <Pressable key={r} accessibilityRole="radio" accessibilityState={{ checked: value === r }} onPress={() => { tap(); onChange(r); }}
            style={{ flexDirection: "row", alignItems: "center", gap: 12, minHeight: 52, borderTopWidth: i ? 1 : 0, borderTopColor: color.line }}>
            <View style={{ width: 22, height: 22, borderRadius: 11, borderWidth: value === r ? 7 : 1.5, borderColor: value === r ? color.green : color.disabled }} />
            <Text style={[type.body, { flex: 1 }]}>{r}</Text>
          </Pressable>
        ))}
      </View>
      <Button title={keep} onPress={onClose} />
      <Button variant="danger" title={confirm} disabled={!value} loading={busy} onPress={onConfirm} />
    </BottomSheet>
  );
}

/** Dòng tiền lớn cuối chuyến. */
export function PayLine({ label, amount, discount }: { label: string; amount: string | number; discount?: string | number | null }) {
  return (
    <SheetCard style={{ gap: 2 }}>
      <Text style={type.caption}>{label}</Text>
      <Text style={{ fontFamily: font.bold, fontSize: 34, lineHeight: 41, letterSpacing: -1, color: color.text, fontVariant: ["tabular-nums"] }}>{formatVnd(amount)}</Text>
      {Number(discount ?? 0) > 0 ? <Text style={[type.caption, { color: color.greenDeep }]}>{tr("Đã giảm {0}", formatVnd(discount))}</Text> : null}
    </SheetCard>
  );
}
