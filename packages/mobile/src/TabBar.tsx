/**
 * Thanh menu nổi: một viên thuốc kính mờ cách mép dưới, mục đang chọn có nền tròn xanh nhạt.
 * Bên phải có thể có một nút tròn riêng cho hành động chính của app (khách: đặt lái hộ).
 *
 * Dùng làm `tabBar` của <Tabs> (expo-router). Nội dung các tab cần chừa `TAB_SPACE` ở cuối.
 */
import { BlurView } from "expo-blur";
import { useEffect, useRef, type ReactNode } from "react";
import { Animated, Easing, Platform, Pressable, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Icon, type IconName } from "./Icon";
import { color, elevation, font, scheme } from "./theme";
import { tap } from "./ui";

type Route = { key: string; name: string };
type Emitter = { emit: (e: { type: "tabPress"; target: string; canPreventDefault: true }) => { defaultPrevented: boolean } };
/**
 * expo-router 58 đưa cho thanh tab `emitter` + `navigateToTab(key)` thay cho `navigation` cũ.
 * Nhận cả hai kiểu để không gãy khi đổi phiên bản — từng có lỗi thật: chỉ đọc `navigation`
 * (không còn được truyền vào) nên bấm tab không chuyển trang.
 */
type Props = {
  state: { index: number; routes: Route[] };
  descriptors: Record<string, { options: { title?: string; tabBarAccessibilityLabel?: string } }>;
  emitter?: Emitter;
  navigateToTab?: (routeKey: string) => void;
  navigation?: Emitter & { navigate: (name: string) => void };
};

function Item({ focused, icon, label, onPress }: { focused: boolean; icon: IconName; label: string; onPress: () => void }) {
  const v = useRef(new Animated.Value(focused ? 1 : 0)).current;
  useEffect(() => {
    Animated.timing(v, { toValue: focused ? 1 : 0, duration: 200, easing: Easing.out(Easing.cubic), useNativeDriver: true }).start();
  }, [focused, v]);
  return (
    <Pressable accessibilityRole="tab" accessibilityState={{ selected: focused }} accessibilityLabel={label} onPress={onPress} style={{ flex: 1, alignItems: "center", justifyContent: "center", height: 64 }}>
      <Animated.View style={{ position: "absolute", width: 70, height: 48, borderRadius: 24, backgroundColor: color.activeSoft, opacity: v, transform: [{ scale: v.interpolate({ inputRange: [0, 1], outputRange: [0.8, 1] }) }] }} />
      <View style={{ alignItems: "center", zIndex: 1 }}>
        <Icon name={icon} size={23} brand={focused} color={color.muted} />
        <Text numberOfLines={1} style={{ marginTop: 2, fontFamily: focused ? font.semibold : font.medium, fontSize: 10.5, color: focused ? color.text : color.muted }}>{label}</Text>
      </View>
    </Pressable>
  );
}

export function FloatingTabBar(all: Props & { icons: Record<string, IconName>; action?: { label: string; render: ReactNode; onPress: () => void } }) {
  const { state, descriptors, icons, action } = all;
  const emitter = all.emitter ?? all.navigation;
  const go = (r: Route) => (all.navigateToTab ? all.navigateToTab(r.key) : all.navigation?.navigate(r.name));
  const insets = useSafeAreaInsets();
  const bottom = Math.max(insets.bottom - 6, 12);
  const dark = scheme() === "dark";
  const glass = (child: ReactNode, style: object) => (
    <View style={[style, elevation(), { overflow: Platform.OS === "android" ? "hidden" : "visible" }]}>
      <View style={[StyleSheet.absoluteFill, { borderRadius: 34, overflow: "hidden" }]}>
        {Platform.OS === "android"
          ? <View style={[StyleSheet.absoluteFill, { backgroundColor: color.paper }]} />
          : <BlurView intensity={40} tint={dark ? "dark" : "light"} style={{ position: "absolute", top: 0, left: 0, right: 0, bottom: 0 }} />}
        <View style={[StyleSheet.absoluteFill, { backgroundColor: color.glass, borderRadius: 34, borderWidth: 1, borderColor: color.glassLine }]} />
      </View>
      {child}
    </View>
  );
  return (
    <View pointerEvents="box-none" style={{ position: "absolute", left: 0, right: 0, bottom, flexDirection: "row", alignItems: "center", paddingHorizontal: 16, gap: 10 }}>
      {glass(
        <View style={{ flexDirection: "row", paddingHorizontal: 6 }}>
          {state.routes.map((r, i) => {
            const focused = state.index === i;
            const label = descriptors[r.key]?.options.title ?? r.name;
            return (
              <Item key={r.key} focused={focused} icon={icons[r.name] ?? "home"} label={label} onPress={() => {
                const e = emitter?.emit({ type: "tabPress", target: r.key, canPreventDefault: true });
                if (!focused && !e?.defaultPrevented) { tap(); go(r); }
              }} />
            );
          })}
        </View>,
        { flex: 1, height: 64, borderRadius: 34 },
      )}
      {action ? glass(
        <Pressable accessibilityRole="button" accessibilityLabel={action.label} onPress={() => { tap(); action.onPress(); }} style={{ width: 64, height: 64, alignItems: "center", justifyContent: "center" }}>
          {action.render}
        </Pressable>,
        { width: 64, height: 64, borderRadius: 34 },
      ) : null}
    </View>
  );
}
