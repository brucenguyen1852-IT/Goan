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
  AccessibilityInfo, ActivityIndicator, Animated, Easing, Pressable, ScrollView, StyleSheet, Text, TextInput, View,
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
  const fg = light ? color.onColor : variant === "danger" ? color.danger : color.text;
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
            <Text style={[s.btnText, { color: fg }, off && variant !== "danger" && { color: color.disabled }]}>{title}</Text>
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

/** Ô lối tắt: biểu tượng màu logo trên nền trung tính + nhãn ngắn. Không dùng nền màu pastel. */
export function Tile({ label, icon, onPress }: { label: string; icon: ReactNode; tint?: string; onPress: () => void }) {
  const press = usePressScale();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={() => { tap(); onPress(); }} onPressIn={press.onPressIn} onPressOut={press.onPressOut} style={{ flex: 1, alignItems: "center", gap: 8 }}>
      <Animated.View style={[{ width: 56, height: 56, borderRadius: 18, backgroundColor: color.field, alignItems: "center", justifyContent: "center" }, press.style]}>{icon}</Animated.View>
      <Text numberOfLines={1} style={{ fontFamily: font.medium, fontSize: 13, color: color.text }}>{label}</Text>
    </Pressable>
  );
}

/** Nhãn nhỏ nền màu (Đặt hộ, Về hướng nhà…). */
export function Tag({ children, tone = "green" }: { children: ReactNode; tone?: "green" | "navy" | "grey" | "amber" }) {
  const map = { green: [color.greenSoft, color.greenDeep], navy: [color.navySoft, color.ink], grey: [color.field, color.text], amber: [color.amberSoft, color.warning] } as const;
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
  btn: { minHeight: 52, borderRadius: radius.control, paddingHorizontal: space.lg, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: space.sm },
  primary: { backgroundColor: color.green },
  go: { backgroundColor: color.green },
  secondary: { backgroundColor: color.paper, borderWidth: 1, borderColor: color.border },
  danger: { backgroundColor: "transparent", minHeight: HIT },
  btnOff: { backgroundColor: color.field, borderWidth: 0 },
  btnText: { fontFamily: font.semibold, fontSize: 16, letterSpacing: -0.1, color: color.text },
  label: { fontFamily: font.medium, fontSize: 14, color: color.muted },
  input: { height: 52, borderRadius: radius.control, backgroundColor: color.paper, borderWidth: 1, borderColor: color.border, paddingHorizontal: space.lg, fontSize: 16, fontFamily: font.regular, color: color.text },
  error: { color: color.danger, fontFamily: font.semibold, fontSize: 14.5 },
  row: { flexDirection: "row", alignItems: "center", gap: 14, minHeight: 64, paddingVertical: 10, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: color.line },
  icoWrap: { width: 40, height: 40, borderRadius: 12, backgroundColor: color.field, alignItems: "center", justifyContent: "center" },
  plate: { borderWidth: 1.5, borderColor: color.text, borderRadius: 6, paddingHorizontal: 10, paddingVertical: 3, backgroundColor: color.paper },
  plateText: { fontFamily: font.bold, fontSize: 17, letterSpacing: 0.8, color: color.text, fontVariant: ["tabular-nums"] },
  kv: { flexDirection: "row", justifyContent: "space-between", gap: 12, paddingVertical: 3 },
  kvTotal: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: color.line, paddingTop: 12, marginTop: 4 },
  note: { borderRadius: 10, padding: 14 },
  card: { borderRadius: radius.card, borderWidth: StyleSheet.hairlineWidth, borderColor: color.line, padding: space.lg, gap: space.sm },
});
/** Bảng style dùng chung; dựng lại tại chỗ khi đổi sáng/tối. */
export const s = makeStyles();
onSchemeChange(() => Object.assign(s, makeStyles()));

