/**
 * Thanh menu dưới đáy: mép trên lượn ôm theo dáng từng biểu tượng (mái nhà, mặt đồng hồ, bóng chat, hình
 * người…), biểu tượng nhô nửa người lên khỏi thanh. Mục đang chọn đổi sang biểu tượng đặc và chữ đậm.
 * Giữa thanh có thể có nút tròn cho việc chính của app (khách: đặt lái hộ).
 *
 * Phần nhô nằm trong khung của thanh và lề trên âm: để tràn ra ngoài khung thì Android không nhận chạm.
 * Dùng làm `tabBar` của <Tabs> (expo-router).
 */
import { Fragment, memo, useState } from "react";
import { Pressable, Text, View, useWindowDimensions } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import Svg, { Circle, Defs, G, LinearGradient, Path, Rect, Stop } from "react-native-svg";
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

/** Cỡ vẽ của biểu tượng, độ lùi của viền, chiều cao phần thanh phẳng, bề ngang nút giữa. */
const DRAW = 37, HALO = 7.5, BASE = 58, ACTION = 52, GAP = 7;
/** Tâm biểu tượng thấp hơn mép thanh chừng này. */
const SINK = 6;

/** Dáng ngoài của biểu tượng trong khung 64, và ô vuông [x, y, cạnh] mà tệp PNG được cắt theo. */
const CLOCK = "M32 8A24 24 0 1 1 32 56A24 24 0 1 1 32 8Z";
const SHAPES: Partial<Record<IconName, [d: string, box: readonly [number, number, number]]>> = {
  home: ["M9 32C7.5 30.5 8 28 10 26.5L29.5 11C31 9.8 33 9.8 34.5 11L54 26.5C56 28 56.5 30.5 55 32L49.5 33V52C49.5 55 47 57 44 57H20C17 57 14.5 55 14.5 52V33Z", [6.45, 8.01, 51.1]],
  clock: [CLOCK, [6.32, 6.32, 51.35]],
  steering: [CLOCK, [6.7, 6.7, 50.6]],
  "message-circle": ["M32 10C18.2 10 8 19.2 8 30.8C8 37.2 11.4 42.9 16.8 46.6L13.5 54.5C12.9 55.9 14.3 57.2 15.7 56.6L24.8 52.3C27.1 52.8 29.5 53 32 53C45.8 53 56 43.8 56 32.2C56 20.6 45.8 10 32 10Z", [6.32, 7.7, 51.35]],
  user: ["M14 54C14 45 19 41 25 39.5C20 36 17 30 17.5 23C18 13 24 8 32 8S46 13 46.5 23C47 30 44 36 39 39.5C45 41 50 45 50 54C50 56.5 47.5 58 44 58H20C16.5 58 14 56.5 14 54Z", [5.32, 6.32, 53.35]],
  wallet: ["M10 27C10 23 12 21 15 20L41 11C42.8 10.3 44.8 11.4 45.2 13.2L47 20C50 21 52 23.500 52 27L55 32V42L52 44V46C52 50 49 53 45 53H17C13 53 10 50 10 46Z", [7.2, 6.57, 50.6]],
};

/** Mặt thanh: hợp của dải phẳng và dáng các biểu tượng nới ra `HALO`. Lớp dưới nhỉnh hơn 1,2 làm nét viền. */
const Surface = memo(function Surface({ width, height, peak, at, middle, paper, edge, fade }: {
  width: number; height: number; peak: number; at: { x: number; icon: IconName }[]; middle: number | null; paper: string; edge: string;
  /** Màu nền trang: chữ cuộn tới thanh thì mờ dần, không hiện lem nhem giữa các hình. Bỏ trống khi dưới là bản đồ. */ fade?: string;
}) {
  const layer = (fill: string, grow: number) => (
    <G>
      <Rect x={-4} y={peak - grow} width={width + 8} height={height} fill={fill} />
      {at.map(({ x, icon }) => {
        const [d, [bx, by, side]] = SHAPES[icon] ?? [CLOCK, [6.32, 6.32, 51.35] as const];
        const k = DRAW / side;
        return <Path key={x} d={d} transform={`translate(${x - DRAW / 2 - bx * k} ${peak + SINK - DRAW / 2 - by * k}) scale(${k})`} fill={fill} stroke={fill} strokeWidth={(2 * (HALO + grow)) / k} strokeLinejoin="round" />;
      })}
      {middle != null ? <Circle cx={middle} cy={peak + SINK} r={ACTION / 2 + HALO + grow} fill={fill} /> : null}
    </G>
  );
  return <Svg width={width} height={height} style={{ position: "absolute", left: 0, top: 0 }}>
    {fade ? <><Defs><LinearGradient id="tabFade" x1="0" y1="0" x2="0" y2="1"><Stop offset="0" stopColor={fade} stopOpacity={0} /><Stop offset="0.62" stopColor={fade} stopOpacity={0.94} /><Stop offset="1" stopColor={fade} stopOpacity={1} /></LinearGradient></Defs><Rect x={0} y={0} width={width} height={peak} fill="url(#tabFade)" /></> : null}
    {layer(edge, 1.2)}{layer(paper, 0)}
  </Svg>;
});

function Item({ focused, icon, label, badge, peak, onPress }: { focused: boolean; icon: IconName; label: string; badge: number; peak: number; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="tab" accessibilityState={{ selected: focused }} accessibilityLabel={badge ? tr("{0}, {1} tin chưa đọc", label, badge) : label} onPress={onPress}
      style={{ flex: 1, height: peak + BASE, alignItems: "center", paddingTop: peak + SINK - DRAW / 2 }}>
      <View style={{ width: DRAW, height: DRAW, alignItems: "center", justifyContent: "center" }}><Icon name={icon} size={DRAW / 1.18} solid={focused} /><Badge n={badge} /></View>
      <Text numberOfLines={1} style={{ marginTop: 10, fontFamily: focused ? font.bold : font.medium, fontSize: 11.5, lineHeight: 16, color: focused ? color.ink : color.muted }}>{label}</Text>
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

export function AppTabBar(all: Props & { icons: Record<string, IconName>; badges?: Record<string, number>; /** Tab có bản đồ phủ kín phía sau. */ maps?: string[]; action?: { label: string; icon: IconName; onPress: () => void } }) {
  const { state, descriptors, icons, action } = all;
  const emitter = all.emitter ?? all.navigation;
  const go = (r: Route) => (all.navigateToTab ? all.navigateToTab(r.key) : all.navigation?.navigate(r.name));
  const insets = useSafeAreaInsets();
  const middle = Math.floor(state.routes.length / 2);
  const screen = useWindowDimensions().width;
  const [width, setWidth] = useState(screen);
  const peak = action ? 30 : 23;
  const bottom = Math.max(insets.bottom - 8, 4);
  const cell = (width - (action ? ACTION + 2 * GAP : 0)) / state.routes.length;
  const at = state.routes.map((r, i) => ({ x: cell * (i + 0.5) + (action && i >= middle ? ACTION + 2 * GAP : 0), icon: icons[r.name] ?? ("home" as IconName) }));
  return (
    <View pointerEvents="box-none" onLayout={(e) => setWidth(e.nativeEvent.layout.width)} style={{ flexDirection: "row", marginTop: -peak, paddingBottom: bottom }}>
      <View pointerEvents="none" style={{ position: "absolute", left: 0, right: 0, top: 0, bottom: 0 }}>
        <Surface width={width} height={peak + BASE + bottom} peak={peak} at={at} middle={action ? cell * middle + GAP + ACTION / 2 : null} paper={color.paper} edge={color.border} fade={all.maps?.includes(state.routes[state.index]?.name ?? "") ? undefined : color.canvas} />
      </View>
      {state.routes.map((r, i) => {
        const focused = state.index === i;
        const label = descriptors[r.key]?.options.title ?? r.name;
        return (
          <Fragment key={r.key}>
            {action && i === middle ? (
              <Pressable accessibilityRole="button" accessibilityLabel={action.label} onPress={() => { tap(); action.onPress(); }}
                style={({ pressed }) => ({ width: ACTION, height: ACTION, marginHorizontal: GAP, marginTop: peak + SINK - ACTION / 2, borderRadius: ACTION / 2, backgroundColor: color.primary, alignItems: "center", justifyContent: "center", opacity: pressed ? 0.8 : 1 })}>
                <Icon name={action.icon} size={32} solid mono color={color.onPrimary} />
              </Pressable>
            ) : null}
            <Item peak={peak} focused={focused} icon={icons[r.name] ?? "home"} label={label} badge={all.badges?.[r.name] ?? 0} onPress={() => {
              const e = emitter?.emit({ type: "tabPress", target: r.key, canPreventDefault: true });
              if (!focused && !e?.defaultPrevented) { tap(); go(r); }
            }} />
          </Fragment>
        );
      })}
    </View>
  );
}
