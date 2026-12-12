/**
 * Bộ thành phần giao diện tối giản dùng chung. Quy tắc:
 * - Nút chính nền đen, cao 56, bo 8. Nút phụ nền xám #EEEEEE. Huỷ là chữ đỏ, không có nền.
 * - Danh sách là các dòng ngăn bằng đường kẻ mảnh, biểu tượng nằm trong vòng tròn xám.
 * - Không đổ bóng thẻ; chỉ bảng trượt (sheet) và nút nổi trên bản đồ mới có bóng.
 */
import type { ReactNode } from "react";
import {
  ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View,
  type PressableProps, type StyleProp, type TextInputProps, type ViewStyle,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { HIT, color, font, radius, space, type } from "./theme";

export function Screen({ children, scroll = true, footer, edges }: { children: ReactNode; scroll?: boolean; footer?: ReactNode; edges?: ("top" | "bottom")[] }) {
  return (
    <SafeAreaView style={s.screen} edges={edges ?? ["top"]}>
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

type Variant = "primary" | "secondary" | "danger";
export function Button({ title, onPress, variant = "primary", loading, disabled, right, ...rest }: { title: string; variant?: Variant; loading?: boolean; right?: ReactNode } & PressableProps) {
  const off = disabled || loading;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: !!off, busy: !!loading }}
      onPress={onPress}
      disabled={off}
      style={({ pressed }) => [s.btn, s[variant], off && variant !== "danger" && s.btnOff, pressed && { opacity: 0.82 }, right ? { justifyContent: "space-between" } : null]}
      {...rest}
    >
      {loading ? <ActivityIndicator color={variant === "primary" ? color.paper : color.ink} /> : (
        <>
          <Text style={[s.btnText, variant === "primary" && { color: color.paper }, variant === "danger" && { color: color.danger }, off && variant !== "danger" && { color: color.disabled }]}>{title}</Text>
          {right}
        </>
      )}
    </Pressable>
  );
}

export function Field({ label, error, ...input }: { label: string; error?: string | null } & TextInputProps) {
  return (
    <View style={{ gap: 6 }}>
      <Text style={s.label}>{label}</Text>
      <TextInput accessibilityLabel={label} placeholderTextColor={color.disabled} style={s.input} {...input} />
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
    <View accessibilityLabel={`Biển số ${value}`} style={s.plate}>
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
  const bg = tone === "danger" ? "#FFEFED" : tone === "warning" ? "#FFF4E0" : color.fog;
  return <View style={[s.note, { backgroundColor: bg }]}><Text style={[type.body, { fontSize: 15 }]}>{children}</Text></View>;
}

export function Empty({ title, action }: { title: string; action?: ReactNode }) {
  return <View style={{ paddingVertical: 32, gap: 16 }}><Text style={[type.body, { color: color.muted }]}>{title}</Text>{action}</View>;
}

export function Card({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return <View style={[s.card, style]}>{children}</View>;
}

export const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: color.paper },
  body: { padding: space.xl, gap: space.lg, paddingBottom: space.xxl },
  footer: { paddingHorizontal: space.lg, paddingTop: space.md, paddingBottom: space.lg, gap: space.sm, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: color.line, backgroundColor: color.paper },
  btn: { minHeight: 56, borderRadius: radius.control, paddingHorizontal: space.lg, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: space.sm },
  primary: { backgroundColor: color.ink },
  secondary: { backgroundColor: color.field },
  danger: { backgroundColor: "transparent", minHeight: HIT },
  btnOff: { backgroundColor: color.field },
  btnText: { fontFamily: font.semibold, fontSize: 18, color: color.ink },
  label: { fontFamily: font.semibold, fontSize: 15 },
  input: { height: 54, borderRadius: radius.control, backgroundColor: color.field, paddingHorizontal: space.lg, fontSize: 17, fontFamily: font.regular, color: color.ink },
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
