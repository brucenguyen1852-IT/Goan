/**
 * Thanh menu dưới đáy: nền đặc, liền mép màn hình, không đè lên nội dung. Mục đang chọn đổi sang
 * biểu tượng đặc và chữ đậm. Giữa thanh có thể có nút tròn cho việc chính của app (khách: đặt lái hộ).
 *
 * Dùng làm `tabBar` của <Tabs> (expo-router).
 */
import { Fragment } from "react";
import { Pressable, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Icon, type IconName } from "./Icon";
import { tr } from "./i18n";
import { color, font } from "./theme";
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

function Item({ focused, icon, label, badge, onPress }: { focused: boolean; icon: IconName; label: string; badge: number; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="tab" accessibilityState={{ selected: focused }} accessibilityLabel={badge ? tr("{0}, {1} tin chưa đọc", label, badge) : label} onPress={onPress}
      style={{ flex: 1, height: 60, alignItems: "center", justifyContent: "center", gap: 3 }}>
      <View><Icon name={icon} size={25} solid={focused} color={focused ? color.ink : color.muted} /><Badge n={badge} /></View>
      <Text numberOfLines={1} style={{ fontFamily: focused ? font.bold : font.medium, fontSize: 11, color: focused ? color.ink : color.muted }}>{label}</Text>
    </Pressable>
  );
}

/** Số tin chưa đọc, gắn ở góc trên phải của biểu tượng. */
export function Badge({ n }: { n: number }) {
  if (!n) return null;
  return (
    <View pointerEvents="none" style={{ position: "absolute", top: -5, left: "62%", minWidth: 18, height: 18, borderRadius: 9, paddingHorizontal: 5, backgroundColor: color.danger, alignItems: "center", justifyContent: "center" }}>
      <Text allowFontScaling={false} style={{ fontFamily: font.bold, fontSize: 11, lineHeight: 14, color: "#FFFFFF" }}>{n > 9 ? "9+" : n}</Text>
    </View>
  );
}

export function AppTabBar(all: Props & { icons: Record<string, IconName>; badges?: Record<string, number>; action?: { label: string; icon: IconName; onPress: () => void } }) {
  const { state, descriptors, icons, action } = all;
  const emitter = all.emitter ?? all.navigation;
  const go = (r: Route) => (all.navigateToTab ? all.navigateToTab(r.key) : all.navigation?.navigate(r.name));
  const insets = useSafeAreaInsets();
  const middle = Math.floor(state.routes.length / 2);
  return (
    <View style={{ flexDirection: "row", alignItems: "center", backgroundColor: color.paper, borderTopWidth: 1, borderTopColor: color.line, paddingHorizontal: 4, paddingBottom: Math.max(insets.bottom - 8, 4) }}>
      {state.routes.map((r, i) => {
        const focused = state.index === i;
        const label = descriptors[r.key]?.options.title ?? r.name;
        return (
          <Fragment key={r.key}>
            {action && i === middle ? (
              <Pressable accessibilityRole="button" accessibilityLabel={action.label} onPress={() => { tap(); action.onPress(); }}
                style={({ pressed }) => ({ width: 52, height: 52, marginHorizontal: 6, borderRadius: 26, backgroundColor: color.primary, alignItems: "center", justifyContent: "center", opacity: pressed ? 0.8 : 1 })}>
                <Icon name={action.icon} size={32} solid mono color={color.onPrimary} />
              </Pressable>
            ) : null}
            <Item focused={focused} icon={icons[r.name] ?? "home"} label={label} badge={all.badges?.[r.name] ?? 0} onPress={() => {
              const e = emitter?.emit({ type: "tabPress", target: r.key, canPreventDefault: true });
              if (!focused && !e?.defaultPrevented) { tap(); go(r); }
            }} />
          </Fragment>
        );
      })}
    </View>
  );
}
