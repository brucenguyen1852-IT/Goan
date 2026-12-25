/**
 * Khối dùng chung cho trang Tài khoản của hai app: thẻ thành viên (kiểu thẻ ngân hàng) và
 * dòng mục có minh hoạ nhỏ. Thẻ chỉ có một hình trang trí là con đường trong logo — không
 * quầng sáng, không đốm màu.
 */
import { useState, type ReactNode } from "react";
import { Pressable, Text, View, useWindowDimensions } from "react-native";
import Svg, { Defs, LinearGradient, Path, Stop } from "react-native-svg";
import { Icon } from "./Icon";
import { Illo, type IlloName } from "./Illo";
import { color, elevation, font, type } from "./theme";
import { tap } from "./ui";

const ROAD = "M 295 185 L 308 185 C 322 185, 331 190, 336 200 L 372 300 L 236 300 A 94 94 0 0 0 329.6 214 C 329.6 196, 316 185, 295 185 Z";
const LANE = "M 308 187 C 327 189, 336 199, 336 218 C 336 248, 322 278, 291 297";

/** "0901000111" → "0901 ••• 111": đủ để nhận ra số của mình, không lộ hết khi người khác nhìn. */
export const maskPhone = (p?: string | null) => {
  const d = (p ?? "").replace(/\D/g, "").replace(/^84/, "0");
  return d.length >= 9 ? `${d.slice(0, 4)} ••• ${d.slice(-3)}` : d;
};

export function MemberCard({ name, phone, tier, stats, onPress }: { name: string; phone?: string | null; tier: string; stats: [string, string][]; onPress?: () => void }) {
  // Lấy bề rộng thật của khung chứa: lề trang mỗi app một khác, trừ cứng 32 là thẻ tràn mép phải.
  const [w, setW] = useState(useWindowDimensions().width - 40);
  const h = Math.round(w / 1.62);
  return (
    <View onLayout={(e) => setW(e.nativeEvent.layout.width)}>
    <Pressable accessibilityRole={onPress ? "button" : undefined} disabled={!onPress} onPress={() => { tap(); onPress?.(); }}
      style={({ pressed }) => [{ width: w, height: h, borderRadius: 22, overflow: "hidden", backgroundColor: "#13386B" }, elevation(), pressed && { opacity: 0.92 }]}>
      <Svg width={w} height={h} style={{ position: "absolute" }}>
        <Defs>
          <LinearGradient id="mcBg" x1="0" y1="0" x2="0.4" y2="1">
            <Stop offset="0" stopColor="#1A4682" />
            <Stop offset="1" stopColor="#0E2B52" />
          </LinearGradient>
          <LinearGradient id="mcRoad" x1="0.1" y1="0" x2="0.3" y2="1">
            <Stop offset="0" stopColor="#3BB54A" />
            <Stop offset="1" stopColor="#0E893D" />
          </LinearGradient>
        </Defs>
        <Path d={`M0 0H${w}V${h}H0z`} fill="url(#mcBg)" />
      </Svg>
      {/* Con đường của logo, phóng to và cắt ở góc phải dưới. */}
      <Svg width={h * 0.86} height={h * 0.72} viewBox="232 182 142 120" style={{ position: "absolute", right: -h * 0.1, bottom: 0, opacity: 0.9 }}>
        <Path d={ROAD} fill="url(#mcRoad)" />
        <Path d={LANE} fill="none" stroke="#FFFFFF" strokeOpacity={0.7} strokeWidth={3} strokeDasharray="10 7" />
      </Svg>
      <View style={{ flex: 1, padding: 20, justifyContent: "space-between" }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <Text allowFontScaling={false} style={{ fontFamily: "Montserrat_800ExtraBold", fontSize: 22, letterSpacing: -0.4, color: "#FFFFFF" }}>Go<Text style={{ color: "#6CCB90" }}>An</Text></Text>
          <View style={{ borderWidth: 1, borderColor: "rgba(255,255,255,0.45)", borderRadius: 12, paddingHorizontal: 10, paddingVertical: 4 }}>
            <Text style={{ fontFamily: font.semibold, fontSize: 12.5, color: "#FFFFFF" }}>{tier}</Text>
          </View>
        </View>
        <View style={{ gap: 2 }}>
          <Text numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 21, letterSpacing: -0.3, color: "#FFFFFF", maxWidth: w * 0.62 }}>{name}</Text>
          <Text style={{ fontFamily: font.medium, fontSize: 14.5, letterSpacing: 1, color: "rgba(255,255,255,0.72)" }}>{maskPhone(phone)}</Text>
        </View>
        <View style={{ flexDirection: "row", gap: 22 }}>
          {stats.map(([label, value]) => (
            <View key={label}>
              <Text style={{ fontFamily: font.bold, fontSize: 17, color: "#FFFFFF" }}>{value}</Text>
              <Text style={{ fontFamily: font.medium, fontSize: 12, color: "rgba(255,255,255,0.65)" }}>{label}</Text>
            </View>
          ))}
        </View>
      </View>
    </Pressable>
    </View>
  );
}

/** Một dòng mục: minh hoạ nhỏ, tên, mô tả ngắn hoặc giá trị bên phải, mũi tên. */
export function MenuRow({ illo, title, subtitle, value, onPress, last, danger }: { illo: IlloName; title: string; subtitle?: string; value?: ReactNode; onPress: () => void; last?: boolean; danger?: boolean }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={title} onPress={() => { tap(); onPress(); }}
      style={({ pressed }) => [{ flexDirection: "row", alignItems: "center", gap: 14, paddingVertical: 12, minHeight: 64 }, pressed && { opacity: 0.6 }]}>
      <Illo name={illo} size={40} />
      <View style={{ flex: 1, minWidth: 0, borderBottomWidth: last ? 0 : 1, borderBottomColor: color.line, alignSelf: "stretch", justifyContent: "center", paddingVertical: 4, marginVertical: -12, flexDirection: "row", alignItems: "center", gap: 8 }}>
        <View style={{ flex: 1, minWidth: 0, paddingVertical: 12 }}>
          <Text style={[type.bodyStrong, danger && { color: color.danger }]}>{title}</Text>
          {subtitle ? <Text numberOfLines={1} style={type.caption}>{subtitle}</Text> : null}
        </View>
        {value}
        {danger ? null : <Icon name="chevron-right" size={18} color={color.muted} />}
      </View>
    </Pressable>
  );
}
