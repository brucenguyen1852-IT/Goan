import type { ReactNode } from "react";
import { Image, Text, View, type ImageSourcePropType } from "react-native";
import Svg, { Defs, LinearGradient, Rect, Stop } from "react-native-svg";
import { Pressy, font } from "@goan/mobile";

const FILL = { position: "absolute", top: 0, right: 0, bottom: 0, left: 0 } as const;
const NIGHT = "#071A30";
export const onPhoto = {
  row: { flexDirection: "row", alignItems: "flex-end", gap: 12 },
  title: { fontFamily: font.bold, fontSize: 19, lineHeight: 25, letterSpacing: -0.3, color: "#FFFFFF" },
  body: { fontFamily: font.regular, fontSize: 13.5, lineHeight: 19, color: "rgba(255,255,255,0.9)" },
  action: { fontFamily: font.bold, fontSize: 13.5, color: NIGHT, height: 32, lineHeight: 32, paddingHorizontal: 14, borderRadius: 16, overflow: "hidden", backgroundColor: "#FFFFFF" },
} as const;

export function PhotoBanner({ source, onError, credit, badge, width, label, onPress, children }: {
  source: ImageSourcePropType | null; onError?: () => void; credit?: string; badge?: string; width: number; label: string; onPress: () => void; children: ReactNode;
}) {
  return (
    <Pressy accessibilityLabel={label} onPress={onPress} style={{ width, height: 164, borderRadius: 20, overflow: "hidden", backgroundColor: NIGHT, justifyContent: "flex-end" }}>
      {source ? <Image source={source} onError={onError} resizeMode="cover" style={[FILL, { width, height: 164 }]} /> : null}
      <View pointerEvents="none" style={FILL}>
        <Svg width={width} height={164}>
          <Defs><LinearGradient id="shade" x1="0" y1="0" x2="0" y2="1"><Stop offset={0.2} stopColor={NIGHT} stopOpacity={0} /><Stop offset={0.62} stopColor={NIGHT} stopOpacity={0.72} /><Stop offset={1} stopColor={NIGHT} stopOpacity={0.92} /></LinearGradient></Defs>
          <Rect x={0} y={0} width={width} height={164} fill="url(#shade)" />
        </Svg>
      </View>
      <View style={{ position: "absolute", top: 8, left: 8, right: 8, flexDirection: "row", justifyContent: "space-between", gap: 8 }}>
        {badge ? <Text style={{ paddingHorizontal: 8, paddingVertical: 3, borderRadius: 8, overflow: "hidden", backgroundColor: "#FFFFFF", fontFamily: font.semibold, fontSize: 12, color: NIGHT }}>{badge}</Text> : <View />}
        {credit ? <Text numberOfLines={1} style={{ flexShrink: 1, alignSelf: "flex-start", paddingHorizontal: 7, paddingVertical: 2, borderRadius: 7, overflow: "hidden", backgroundColor: "rgba(7,26,48,0.62)", fontFamily: font.regular, fontSize: 11, color: "#FFFFFF" }}>{credit}</Text> : null}
      </View>
      <View style={{ padding: 14 }}>{children}</View>
    </Pressy>
  );
}
