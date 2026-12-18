import { Icon } from "./Icon";
import { tr } from "./i18n";
import { useRouter } from "expo-router";
/**
 * Bộ thành phần giao diện dùng chung, kiểu app gọi xe phổ biến (nền xám nhạt, khối trắng bo 14):
 * - Nút chính nền navy GoAn, cao 54, bo 12, lún nhẹ khi bấm và rung nhẹ.
 * - Màn hình nền xám nhạt; nội dung nhóm trong các khối trắng (Section).
 * - Lối tắt là ô biểu tượng nền màu nhạt (Tile).
 */
import * as Haptics from "expo-haptics";
import { useEffect, useRef, type ReactNode } from "react";
import {
  AccessibilityInfo, ActivityIndicator, Animated, Pressable, ScrollView, StyleSheet, Text, TextInput, View,
  type PressableProps, type StyleProp, type TextInputProps, type ViewStyle,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { HIT, color, font, onSchemeChange, radius, space, type } from "./theme";

/**
 * Màn phụ (mở từ màn khác) phải có nút quay lại: khi app được thêm ra màn hình chính,
 * điện thoại không còn thanh trình duyệt nên thiếu nút là người dùng bị kẹt.
 */
export function Screen({ children, scroll = true, footer, edges, back, canvas }: { children: ReactNode; scroll?: boolean; footer?: ReactNode; edges?: ("top" | "bottom")[]; back?: boolean; canvas?: boolean }) {
  const router = useRouter();
  return (
    <SafeAreaView style={[s.screen, canvas && { backgroundColor: color.canvas }]} edges={edges ?? ["top"]}>
      {back ? (
        <View style={{ height: 48, justifyContent: "center", paddingHorizontal: 8 }}>
          <Pressable accessibilityRole="button" accessibilityLabel={tr("Quay lại")} hitSlop={8} onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))} style={{ width: 44, height: 44, alignItems: "center", justifyContent: "center", borderRadius: 22 }}>
            <Icon name="arrow-left" size={22} color={color.ink} />
          </Pressable>
        </View>
      ) : null}
      {scroll ? <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled">{children}</ScrollView> : <View style={[s.body, { flex: 1 }]}>{children}</View>}
      {footer ? <View style={s.footer}>{footer}</View> : null}
    </SafeAreaView>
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

/** Lún 3% khi chạm, bật lại có lò xo. Dùng chung cho nút và các khối bấm được. */
export function usePressScale() {
  const v = useRef(new Animated.Value(1)).current;
  return {
    style: { transform: [{ scale: v }] } as unknown as ViewStyle,
    onPressIn: () => Animated.spring(v, { toValue: 0.97, useNativeDriver: true, speed: 40, bounciness: 0 }).start(),
    onPressOut: () => Animated.spring(v, { toValue: 1, useNativeDriver: true, speed: 18, bounciness: 8 }).start(),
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
        {loading ? <ActivityIndicator color={light ? (variant === "go" ? color.onColor : color.onInk) : color.ink} /> : (
          <>
            <Text style={[s.btnText, light && { color: variant === "go" ? color.onColor : color.onInk }, variant === "danger" && { color: color.danger }, off && variant !== "danger" && { color: color.disabled }]}>{title}</Text>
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

/** Ô lối tắt: biểu tượng trong ô màu nhạt + nhãn ngắn bên dưới. */
export function Tile({ label, icon, tint, onPress }: { label: string; icon: ReactNode; tint: string; onPress: () => void }) {
  const press = usePressScale();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={() => { tap(); onPress(); }} onPressIn={press.onPressIn} onPressOut={press.onPressOut} style={{ flex: 1, alignItems: "center", gap: 6 }}>
      <Animated.View style={[{ width: 52, height: 52, borderRadius: 14, backgroundColor: tint, alignItems: "center", justifyContent: "center" }, press.style]}>{icon}</Animated.View>
      <Text numberOfLines={1} style={{ fontFamily: font.medium, fontSize: 12.5, color: color.text }}>{label}</Text>
    </Pressable>
  );
}

/** Nhãn nhỏ nền màu (Đặt hộ, Về hướng nhà…). */
export function Tag({ children, tone = "green" }: { children: ReactNode; tone?: "green" | "navy" | "grey" | "amber" }) {
  const map = { green: [color.greenSoft, color.greenDeep], navy: [color.ink, color.paper], grey: [color.field, color.text], amber: [color.amberSoft, color.warning] } as const;
  const [bg, fg] = map[tone];
  return <View style={{ alignSelf: "flex-start", backgroundColor: bg, borderRadius: 6, paddingHorizontal: 8, paddingVertical: 3 }}><Text style={{ fontFamily: font.semibold, fontSize: 12.5, color: fg }}>{children}</Text></View>;
}

/** Hiện dần + trượt lên một lần khi xuất hiện. */
export function Appear({ children, delay = 0, style }: { children: ReactNode; delay?: number; style?: StyleProp<ViewStyle> }) {
  const v = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    AccessibilityInfo.isReduceMotionEnabled()
      .then((reduce) => (reduce ? v.setValue(1) : Animated.timing(v, { toValue: 1, duration: 320, delay, useNativeDriver: true }).start()))
      .catch(() => v.setValue(1));
  }, [v, delay]);
  return <Animated.View style={[style, { opacity: v, transform: [{ translateY: v.interpolate({ inputRange: [0, 1], outputRange: [16, 0] }) }] }]}>{children}</Animated.View>;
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

export function Empty({ title, action }: { title: string; action?: ReactNode }) {
  return <View style={{ paddingVertical: 32, gap: 16 }}><Text style={[type.body, { color: color.muted }]}>{title}</Text>{action}</View>;
}

export function Card({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return <View style={[s.card, style]}>{children}</View>;
}

const makeStyles = () => StyleSheet.create({
  screen: { flex: 1, backgroundColor: color.paper },
  body: { padding: space.xl, gap: space.lg, paddingBottom: space.xxl },
  footer: { paddingHorizontal: space.lg, paddingTop: space.md, paddingBottom: space.lg, gap: space.sm, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: color.line, backgroundColor: color.paper },
  section: { backgroundColor: color.paper, borderRadius: radius.card, paddingHorizontal: space.lg, paddingVertical: 4 },
  btn: { minHeight: 54, borderRadius: radius.control, paddingHorizontal: space.lg, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: space.sm },
  primary: { backgroundColor: color.ink },
  go: { backgroundColor: color.green },
  secondary: { backgroundColor: color.field },
  danger: { backgroundColor: "transparent", minHeight: HIT },
  btnOff: { backgroundColor: color.field },
  btnText: { fontFamily: font.bold, fontSize: 16.5, color: color.ink },
  label: { fontFamily: font.semibold, fontSize: 15, color: color.text },
  input: { height: 54, borderRadius: radius.control, backgroundColor: color.field, paddingHorizontal: space.lg, fontSize: 17, fontFamily: font.regular, color: color.text },
  error: { color: color.danger, fontFamily: font.semibold, fontSize: 14.5 },
  row: { flexDirection: "row", alignItems: "center", gap: 14, minHeight: 64, paddingVertical: 10, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: color.line },
  icoWrap: { width: 42, height: 42, borderRadius: 21, backgroundColor: color.field, alignItems: "center", justifyContent: "center" },
  plate: { borderWidth: 2, borderColor: color.ink, borderRadius: 5, paddingHorizontal: 10, paddingVertical: 2 },
  plateText: { fontFamily: font.bold, fontSize: 18, letterSpacing: 0.8, fontVariant: ["tabular-nums"] },
  kv: { flexDirection: "row", justifyContent: "space-between", gap: 12, paddingVertical: 3 },
  kvTotal: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: color.line, paddingTop: 12, marginTop: 4 },
  note: { borderRadius: 10, padding: 14 },
  card: { borderRadius: radius.card, borderWidth: StyleSheet.hairlineWidth, borderColor: color.line, padding: space.lg, gap: space.sm },
});
/** Bảng style dùng chung; dựng lại tại chỗ khi đổi sáng/tối. */
export const s = makeStyles();
onSchemeChange(() => Object.assign(s, makeStyles()));

