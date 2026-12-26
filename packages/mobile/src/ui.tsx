import { Icon } from "./Icon";
import { tr } from "./i18n";
import { useRouter } from "expo-router";
/**
 * Bộ thành phần giao diện dùng chung, kiểu app gọi xe phổ biến (nền xám cổ vịt rất nhạt, khối trắng viền mảnh):
 * - Nút chính nền xanh lá viền đậm, cao 54, bo 16, lún nhẹ khi bấm và rung nhẹ.
 * - Màn hình nền xám nhạt; nội dung nhóm trong các khối trắng (Section).
 */
import * as Haptics from "expo-haptics";
import { useEffect, useRef, type ReactNode } from "react";
import {
  AccessibilityInfo, ActivityIndicator, Animated, Easing, KeyboardAvoidingView, Pressable, ScrollView, StyleSheet, Text, TextInput, View,
  type PressableProps, type StyleProp, type TextInputProps, type ViewStyle,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Illo, type IlloName } from "./Illo";
import { HIT, color, elevation, font, onSchemeChange, radius, space, type } from "./theme";

/**
 * Màn phụ (mở từ màn khác) phải có nút quay lại: khi app được thêm ra màn hình chính,
 * điện thoại không còn thanh trình duyệt nên thiếu nút là người dùng bị kẹt.
 */
export function Screen({ children, scroll = true, footer, edges, back, canvas, tabs }: { children: ReactNode; scroll?: boolean; footer?: ReactNode; edges?: ("top" | "bottom")[]; back?: boolean; canvas?: boolean; tabs?: boolean }) {
  const router = useRouter();
  return (
    // Bọc cả phần chân: bàn phím số trên iPhone không có phím xong, nút bị che là người dùng kẹt lại.
    <KeyboardAvoidingView behavior="padding" style={[s.screen, canvas !== false && { backgroundColor: color.canvas }]}>
    <SafeAreaView style={{ flex: 1 }} edges={edges ?? ["top"]}>
      {back ? (
        <View style={{ height: 54, justifyContent: "center", paddingHorizontal: 8 }}>
          <Pressable accessibilityRole="button" accessibilityLabel={tr("Quay lại")} hitSlop={8} onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))} style={{ width: 44, height: 44, marginLeft: 6, alignItems: "center", justifyContent: "center", borderRadius: 22, backgroundColor: color.paper }}>
            <Icon name="arrow-left" size={22} color={color.ink} />
          </Pressable>
        </View>
      ) : null}
      {scroll ? <ScrollView contentContainerStyle={[s.body, back && { paddingTop: 4 }, tabs && { paddingBottom: TAB_SPACE }]} keyboardShouldPersistTaps="handled">{children}</ScrollView> : <View style={[s.body, { flex: 1 }]}>{children}</View>}
      {footer ? <View style={s.footer}>{footer}</View> : null}
    </SafeAreaView>
    </KeyboardAvoidingView>
  );
}

export function H1({ children }: { children: ReactNode }) {
  return <Text accessibilityRole="header" style={type.display}>{children}</Text>;
}
export function H2({ children }: { children: ReactNode }) {
  return <Text accessibilityRole="header" style={type.title}>{children}</Text>;
}
export function P({ children, muted, style }: { children: ReactNode; muted?: boolean; style?: object }) {
  return <Text style={[muted ? type.caption : type.body, style]}>{children}</Text>;
}

/** Lún nhẹ 2% khi chạm, nhả ra trở lại ngay — không nảy (nảy làm nút trông như đồ chơi). */
export function usePressScale() {
  const v = useRef(new Animated.Value(1)).current;
  return {
    style: { transform: [{ scale: v }] } as unknown as ViewStyle,
    onPressIn: () => Animated.timing(v, { toValue: 0.98, duration: 90, easing: Easing.out(Easing.quad), useNativeDriver: true }).start(),
    onPressOut: () => Animated.timing(v, { toValue: 1, duration: 160, easing: Easing.out(Easing.cubic), useNativeDriver: true }).start(),
  };
}

/** Khối bấm được có hiệu ứng lún + rung nhẹ (thẻ, ô tìm kiếm…). */
export function Pressy({ children, onPress, style, accessibilityLabel, accessibilityRole = "button" }: { children: ReactNode; onPress: () => void; style?: StyleProp<ViewStyle>; accessibilityLabel?: string; accessibilityRole?: PressableProps["accessibilityRole"] }) {
  const press = usePressScale();
  return (
    <Animated.View style={press.style}>
      <Pressable accessibilityRole={accessibilityRole} accessibilityLabel={accessibilityLabel} onPress={() => { tap(); onPress(); }} onPressIn={press.onPressIn} onPressOut={press.onPressOut} style={style}>{children}</Pressable>
    </Animated.View>
  );
}

export function tap(kind: "light" | "success" = "light") {
  (kind === "success"
    ? Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success)
    : Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light)
  ).catch(() => undefined);
}

type Variant = "primary" | "secondary" | "danger" | "go";
export function Button({ title, onPress, variant = "primary", loading, disabled, right, ...rest }: { title: string; variant?: Variant; loading?: boolean; right?: ReactNode } & PressableProps) {
  const off = disabled || loading;
  const press = usePressScale();
  const light = variant === "primary" || variant === "go";
  const fg = light ? color.onPrimary : variant === "danger" ? color.danger : color.text;
  return (
    <Animated.View style={press.style}>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ disabled: !!off, busy: !!loading }}
        onPress={(e) => { tap(); onPress?.(e); }}
        onPressIn={press.onPressIn}
        onPressOut={press.onPressOut}
        disabled={off}
        style={[s.btn, s[variant], off && variant !== "danger" && s.btnOff, right ? { justifyContent: "space-between" } : null]}
        {...rest}
      >
        {loading ? <ActivityIndicator color={fg} /> : (
          <>
            <Text style={[s.btnText, { color: fg }, off && { color: variant === "danger" ? color.disabled : color.muted }]}>{title}</Text>
            {right}
          </>
        )}
      </Pressable>
    </Animated.View>
  );
}

/** Khối trắng bo góc trên nền xám — đơn vị bố cục chính. */
export function Section({ children, title, action, style }: { children: ReactNode; title?: string; action?: ReactNode; style?: StyleProp<ViewStyle> }) {
  return (
    <View style={{ gap: 8 }}>
      {title ? <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: 2 }}><Text accessibilityRole="header" style={type.title}>{title}</Text>{action}</View> : null}
      <View style={[s.section, style]}>{children}</View>
    </View>
  );
}

/** Lề cuối trang ở các tab (thanh menu nằm ngoài nội dung, không cần chừa chỗ cho nó). */
export const TAB_SPACE = 28;

/** Thẻ ngang có minh hoạ bên phải (Nhắn CSKH, Gửi khiếu nại…). */
export function IlloCard({ title, subtitle, illo, onPress }: { title: string; subtitle?: string; illo: IlloName; onPress: () => void }) {
  return (
    <Pressy accessibilityLabel={title} onPress={onPress} style={[s.raised, { minHeight: 96, padding: 16, flexDirection: "row", alignItems: "center", gap: 12 }]}>
      <View style={{ flex: 1, gap: 3 }}>
        <Text style={type.title}>{title}</Text>
        {subtitle ? <Text style={type.caption}>{subtitle}</Text> : null}
      </View>
      <Illo name={illo} size={60} />
    </Pressy>
  );
}

/** Ô dịch vụ ở trang chủ: bốn ô một hàng, hình trên, tên dưới. */
export function ServiceTile({ title, illo, onPress }: { title: string; illo: IlloName; onPress: () => void }) {
  return (
    <View style={{ flex: 1 }}>
      <Pressy accessibilityLabel={title} onPress={onPress} style={[s.raised, { borderRadius: 18, paddingTop: 12, paddingBottom: 11, alignItems: "center", gap: 8 }]}>
        <Illo name={illo} size={52} />
        <Text numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 13.5, color: color.text }}>{title}</Text>
      </Pressy>
    </View>
  );
}

/** Nhãn nhỏ nền màu (Đặt hộ, Về hướng nhà…). */
export function Tag({ children, tone = "green" }: { children: ReactNode; tone?: "green" | "navy" | "grey" | "amber" }) {
  const map = { green: [color.positiveSoft, color.positive], navy: [color.navySoft, color.ink], grey: [color.field, color.text], amber: [color.amberSoft, color.warning] } as const;
  const [bg, fg] = map[tone];
  return <View style={{ alignSelf: "flex-start", backgroundColor: bg, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 4 }}><Text style={{ fontFamily: font.semibold, fontSize: 12, letterSpacing: 0.1, color: fg }}>{children}</Text></View>;
}

/** Hiện dần + nhích lên 6pt một lần khi xuất hiện (ngắn, không trễ dây chuyền). */
export function Appear({ children, delay = 0, style }: { children: ReactNode; delay?: number; style?: StyleProp<ViewStyle> }) {
  const v = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    AccessibilityInfo.isReduceMotionEnabled()
      .then((reduce) => (reduce ? v.setValue(1) : Animated.timing(v, { toValue: 1, duration: 220, delay: Math.min(delay, 120), easing: Easing.out(Easing.cubic), useNativeDriver: true }).start()))
      .catch(() => v.setValue(1));
  }, [v, delay]);
  return <Animated.View style={[style, { opacity: v, transform: [{ translateY: v.interpolate({ inputRange: [0, 1], outputRange: [6, 0] }) }] }]}>{children}</Animated.View>;
}

export function Field({ label, error, style, ...input }: { label: string; error?: string | null } & TextInputProps) {
  return (
    <View style={{ gap: 6 }}>
      <Text style={s.label}>{label}</Text>
      <TextInput accessibilityLabel={label} placeholderTextColor={color.disabled} style={[s.input, style]} {...input} />
      {error ? <Text accessibilityRole="alert" style={s.error}>{error}</Text> : null}
    </View>
  );
}

export function Row({ title, subtitle, icon, right, onPress, last }: { title: string; subtitle?: string; icon?: ReactNode; right?: ReactNode; onPress?: () => void; last?: boolean }) {
  const content = (
    <View style={[s.row, last && { borderBottomWidth: 0 }]}>
      {icon ? <View style={s.icoWrap}>{icon}</View> : null}
      <View style={{ flex: 1 }}>
        <Text style={type.bodyStrong}>{title}</Text>
        {subtitle ? <Text style={type.caption}>{subtitle}</Text> : null}
      </View>
      {right}
    </View>
  );
  return onPress ? <Pressable accessibilityRole="button" onPress={onPress} style={({ pressed }) => pressed && { opacity: 0.6 }}>{content}</Pressable> : content;
}

/** Chấm đón (tròn vàng) và đến (vuông xanh), cùng màu với ghim trên bản đồ. */
export function StopDot({ kind, size = 12 }: { kind: "pickup" | "dropoff"; size?: number }) {
  return <View style={{ width: size, height: size, borderRadius: kind === "pickup" ? size / 2 : 4, borderWidth: 2, borderColor: color.ink, backgroundColor: kind === "pickup" ? "#2A8C88" : color.accent }} />;
}

/** Biển số xe — chi tiết giúp tài xế tìm đúng xe của khách. */
export function Plate({ value }: { value: string }) {
  return (
    <View accessibilityLabel={tr("Biển số {0}", value)} style={s.plate}>
      <Text style={s.plateText}>{value}</Text>
    </View>
  );
}

export function KV({ k, v, total }: { k: string; v: string; total?: boolean }) {
  return (
    <View style={[s.kv, total && s.kvTotal]}>
      <Text style={total ? type.title : [type.body, { color: color.muted }]}>{k}</Text>
      <Text style={total ? type.money : [type.body, { fontFamily: font.semibold }]}>{v}</Text>
    </View>
  );
}

export function Note({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "danger" | "warning" }) {
  const bg = tone === "danger" ? color.roseSoft : tone === "warning" ? color.amberSoft : color.fog;
  return <View style={[s.note, { backgroundColor: bg }]}><Text style={[type.body, { fontSize: 15 }]}>{children}</Text></View>;
}

/** Danh sách lựa chọn một đáp án dạng dòng — đọc nhanh hơn một đám nút bo tròn dài ngắn khác nhau. */
export function ChoiceList({ items, value, onChange }: { items: string[]; value: number | null; onChange: (i: number) => void }) {
  return (
    <View accessibilityRole="radiogroup" style={s.section}>
      {items.map((label, i) => (
        <Pressable key={label} accessibilityRole="radio" accessibilityState={{ checked: value === i }} onPress={() => { tap(); onChange(i); }}
          style={{ minHeight: 52, flexDirection: "row", alignItems: "center", gap: 12, borderTopWidth: i ? StyleSheet.hairlineWidth : 0, borderTopColor: color.line }}>
          <Text style={[type.body, { flex: 1 }, value === i && { fontFamily: font.semibold }]}>{label}</Text>
          <View style={{ width: 22, height: 22, borderRadius: 11, borderWidth: value === i ? 7 : 1.5, borderColor: value === i ? color.primary : color.disabled }} />
        </Pressable>
      ))}
    </View>
  );
}

export function Empty({ title, action, illo }: { title: string; action?: ReactNode; illo?: IlloName }) {
  return (
    <View style={{ paddingVertical: illo ? 20 : 28, gap: illo ? 10 : 16 }}>
      {illo ? <View style={{ alignItems: "center" }}><Illo name={illo} size={84} /></View> : null}
      <Text style={[type.body, { color: color.muted, textAlign: "center" }]}>{title}</Text>{action}
    </View>
  );
}

export function Card({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return <View style={[s.card, style]}>{children}</View>;
}

const makeStyles = () => StyleSheet.create({
  screen: { flex: 1, backgroundColor: color.paper },
  raised: { backgroundColor: color.paper, borderRadius: radius.card, borderWidth: 1.5, borderColor: color.line, ...elevation() },
  body: { padding: space.xl, gap: space.lg, paddingBottom: space.xxl },
  footer: { paddingHorizontal: space.lg, paddingTop: space.md, paddingBottom: space.lg, gap: space.sm, backgroundColor: color.canvas },
  section: { backgroundColor: color.paper, borderRadius: radius.card, borderWidth: 1.5, borderColor: color.line, paddingHorizontal: space.lg, paddingVertical: 4, ...elevation() },
  btn: { minHeight: 54, borderRadius: radius.control, paddingHorizontal: space.lg, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: space.sm },
  primary: { backgroundColor: color.primary, borderWidth: 2, borderColor: color.outline },
  go: { backgroundColor: color.primary, borderWidth: 2, borderColor: color.outline },
  secondary: { backgroundColor: color.paper, borderWidth: 2, borderColor: color.border },
  danger: { backgroundColor: "transparent", minHeight: HIT },
  btnOff: { backgroundColor: color.border, borderWidth: 0 },
  btnText: { fontFamily: font.semibold, fontSize: 16, letterSpacing: -0.1, color: color.text },
  label: { fontFamily: font.medium, fontSize: 14, color: color.muted },
  input: { minHeight: 54, borderRadius: radius.control, backgroundColor: color.paper, borderWidth: 1, borderColor: color.line, paddingHorizontal: space.lg, fontSize: 16, fontFamily: font.regular, color: color.text },
  error: { color: color.danger, fontFamily: font.semibold, fontSize: 14.5 },
  row: { flexDirection: "row", alignItems: "center", gap: 14, minHeight: 64, paddingVertical: 10, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: color.line },
  icoWrap: { width: 40, height: 40, borderRadius: 12, backgroundColor: color.field, alignItems: "center", justifyContent: "center" },
  plate: { borderWidth: 1.5, borderColor: color.text, borderRadius: 6, paddingHorizontal: 10, paddingVertical: 3, backgroundColor: color.paper },
  plateText: { fontFamily: font.bold, fontSize: 17, letterSpacing: 0.8, color: color.text, fontVariant: ["tabular-nums"] },
  kv: { flexDirection: "row", justifyContent: "space-between", gap: 12, paddingVertical: 3 },
  kvTotal: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: color.line, paddingTop: 12, marginTop: 4 },
  note: { borderRadius: 16, padding: 14 },
  card: { borderRadius: radius.card, backgroundColor: color.paper, borderWidth: 1.5, borderColor: color.line, padding: space.lg, gap: space.sm, ...elevation() },
});
/** Bảng style dùng chung; dựng lại tại chỗ khi đổi sáng/tối. */
export const s = makeStyles();
onSchemeChange(() => Object.assign(s, makeStyles()));

