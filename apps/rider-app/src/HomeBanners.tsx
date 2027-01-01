import { useRouter, type Href } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { AccessibilityInfo, FlatList, Image, Linking, Pressable, StyleSheet, Text, View } from "react-native";
import Svg, { Path } from "react-native-svg";
import { Icon, color, font, tap, tr, type HomeBanner } from "@goan/mobile";
import { SCREENS } from "@/inbox";

const GAP = 12;
const TURN_MS = 6000;
const LOOK: Record<HomeBanner["theme"], { bg: string; road: string; lane: string; ink: string; chip: string; chipInk: string }> = {
  sea: { bg: "#1465A6", road: "#0E4F86", lane: "#FFFFFF", ink: "#FFFFFF", chip: "#FFFFFF", chipInk: "#125A94" },
  night: { bg: "#0F2C4A", road: "#1E4A73", lane: "#FCD34D", ink: "#FFFFFF", chip: "#FCD34D", chipInk: "#10243A" },
  sunset: { bg: "#FFE9D6", road: "#FFBE8C", lane: "#FFFFFF", ink: "#4A1E05", chip: "#4A1E05", chipInk: "#FFFFFF" },
  mint: { bg: "#CDEFDD", road: "#2F9A66", lane: "#FFFFFF", ink: "#0C3B26", chip: "#0C3B26", chipInk: "#FFFFFF" },
};

function Banner({ b, width, height, onPress }: { b: HomeBanner; width: number; height: number; onPress: () => void }) {
  const [broken, setBroken] = useState(false);
  const look = LOOK[b.theme] ?? LOOK.sea;
  const title = tr(b.title), line = b.line ? tr(b.line) : null, go = b.show_button === false ? null : b.button ? tr(b.button) : SCREENS[b.screen]?.label();
  const photo = b.photo_url && !broken ? b.photo_url : null;
  const button = go ? (
    <Pressable accessibilityRole={b.link ? "link" : "button"} onPress={() => { tap(); onPress(); }} hitSlop={10}
      style={({ pressed }) => [{ borderRadius: 999, backgroundColor: look.chip, paddingHorizontal: 14, paddingVertical: 7, opacity: pressed ? 0.75 : 1 }, photo ? { position: "absolute", left: 18, bottom: 15 } : null]}>
      <Text numberOfLines={1} maxFontSizeMultiplier={1.15} style={{ fontFamily: font.semibold, fontSize: 13, lineHeight: 18, color: look.chipInk }}>{go}</Text>
    </Pressable>
  ) : null;
  return (
    <View style={{ width, height, borderRadius: 20, overflow: "hidden", backgroundColor: look.bg }}>
      {photo ? <><Image accessible accessibilityLabel={[title, line].filter(Boolean).join(". ")} source={{ uri: photo }} onError={() => setBroken(true)} resizeMode="cover" style={{ width, height }} />{button}</> : (
        <>
          <Svg width={width} height={height} viewBox="0 0 358 148" preserveAspectRatio="xMaxYMid slice" style={StyleSheet.absoluteFill}>
            <Path d="M196 176C214 128 268 132 290 96S330 22 392 8" stroke={look.road} strokeWidth={58} fill="none" />
            <Path d="M196 176C214 128 268 132 290 96S330 22 392 8" stroke={look.lane} strokeWidth={3} strokeDasharray="13 11" strokeLinecap="round" opacity={0.85} fill="none" />
          </Svg>
          <Icon name={b.art} size={94} style={{ position: "absolute", right: 12, bottom: 14 }} />
          <View style={{ flex: 1, width: width * 0.61, paddingLeft: 18, paddingVertical: 15, justifyContent: "space-between", alignItems: "flex-start" }}>
            <View style={{ gap: 4 }}>
              <Text numberOfLines={2} maxFontSizeMultiplier={1.15} style={{ fontFamily: font.bold, fontSize: 20, lineHeight: 25, letterSpacing: -0.4, color: look.ink }}>{title}</Text>
              {line ? <Text numberOfLines={1} maxFontSizeMultiplier={1.15} style={{ fontFamily: font.medium, fontSize: 13, lineHeight: 18, color: look.ink }}>{line}</Text> : null}
            </View>
            {button}
          </View>
        </>
      )}
    </View>
  );
}

export function HomeBanners({ items, screenWidth }: { items: HomeBanner[]; screenWidth: number }) {
  const router = useRouter();
  const width = screenWidth - 32, height = Math.round(Math.min(width * 0.42, 190)), step = width + GAP;
  const list = useRef<FlatList<HomeBanner>>(null);
  const [at, setAt] = useState(0);
  const [still, setStill] = useState(false);
  const shown = Math.min(at, items.length - 1);

  useEffect(() => {
    Promise.all([AccessibilityInfo.isReduceMotionEnabled(), AccessibilityInfo.isScreenReaderEnabled()]).then(([a, b]) => { if (a || b) setStill(true); }).catch(() => undefined);
  }, []);
  useEffect(() => {
    if (still || items.length < 2) return;
    const timer = setTimeout(() => {
      const next = (shown + 1) % items.length;
      list.current?.scrollToOffset({ offset: next * step, animated: true });
      setAt(next);
    }, TURN_MS);
    return () => clearTimeout(timer);
  }, [still, shown, items.length, step]);

  return (
    <View style={{ gap: 10 }}>
      <FlatList ref={list} horizontal data={items} keyExtractor={(b) => b.id} showsHorizontalScrollIndicator={false} snapToInterval={step} decelerationRate="fast" disableIntervalMomentum
        style={{ marginHorizontal: -16 }} contentContainerStyle={{ paddingHorizontal: 16, gap: GAP }}
        getItemLayout={(_, i) => ({ length: step, offset: i * step, index: i })}
        onScrollBeginDrag={() => setStill(true)} onMomentumScrollEnd={(e) => setAt(Math.round(e.nativeEvent.contentOffset.x / step))}
        renderItem={({ item }) => <Banner b={item} width={width} height={height} onPress={() => { const to = SCREENS[item.screen]?.to; if (item.link) Linking.openURL(item.link).catch(() => undefined); else if (to) router.push(to as Href); }} />} />
      {items.length > 1 ? (
        <View importantForAccessibility="no-hide-descendants" accessibilityElementsHidden style={{ flexDirection: "row", justifyContent: "center", gap: 6 }}>
          {items.map((b, i) => <View key={b.id} style={{ width: i === shown ? 18 : 6, height: 6, borderRadius: 3, backgroundColor: i === shown ? color.primary : color.border }} />)}
        </View>
      ) : null}
    </View>
  );
}
