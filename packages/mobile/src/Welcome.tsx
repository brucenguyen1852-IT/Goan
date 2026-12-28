import { useId } from "react";
import { Image, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import Svg, { Defs, LinearGradient, Rect, Stop } from "react-native-svg";
import type { Api } from "./api";
import { AgreeLine, useAuthMethods, type AuthMethod, type AuthMode } from "./Auth";
import { LangButton } from "./display";
import { tr } from "./i18n";
import { LOGO } from "./logoAssets";
import { font } from "./theme";
import { Pressy } from "./ui";

const ROAD = require("../assets/night-road.jpg");
const FILL = { position: "absolute", left: 0, right: 0, top: 0, bottom: 0 } as const;
const button = { minHeight: 56, borderRadius: 16, alignItems: "center", justifyContent: "center" } as const;
const label = { fontFamily: font.bold, fontSize: 17 } as const;

export function WelcomeScreen({ api, title, badge, signUp, onStart }: { api: Api; title: string; badge?: string; signUp: string; onStart: (mode: AuthMode, by: AuthMethod) => void }) {
  const can = useAuthMethods(api, { email: true });
  const shade = `shade${useId().replace(/\W/g, "")}`;
  const by: AuthMethod = can.email ? "gmail" : "phone";
  return (
    <View style={{ flex: 1, backgroundColor: "#07131F" }}>
      <Image source={ROAD} fadeDuration={0} resizeMode="cover" accessible={false} style={[FILL, { width: "100%", height: "100%" }]} />
      <Svg width="100%" height="100%" style={FILL}>
        <Defs>
          <LinearGradient id={shade} x1="0" y1="0" x2="0" y2="1">
            <Stop offset="0" stopColor="#050F1C" stopOpacity={0.3} /><Stop offset="0.34" stopColor="#050F1C" stopOpacity={0} /><Stop offset="0.5" stopColor="#050D17" stopOpacity={0} />
            <Stop offset="0.7" stopColor="#050D17" stopOpacity={0.84} /><Stop offset="0.86" stopColor="#050D17" stopOpacity={1} />
          </LinearGradient>
        </Defs>
        <Rect x={0} y={0} width="100%" height="100%" fill={`url(#${shade})`} />
      </Svg>
      <SafeAreaView style={{ flex: 1, paddingHorizontal: 24, paddingBottom: 14 }}>
        <View style={{ height: 52, flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 16, color: "#FFFFFF" }}>{badge ?? ""}</Text>
          <LangButton onDark />
        </View>
        <View style={{ flex: 1, alignItems: "center", paddingTop: "3%" }}>
          <Image source={LOGO.fullDark} accessibilityLabel={tr("GoAn — Lái hộ an toàn, về nhà an tâm")} resizeMode="contain" style={{ width: 212, height: 224 }} />
        </View>
        <Text accessibilityRole="header" style={{ fontFamily: font.bold, fontSize: 28, lineHeight: 35, letterSpacing: -0.6, color: "#FFFFFF", marginBottom: 6 }}>{title}</Text>
        <Text style={{ fontFamily: font.regular, fontSize: 15.5, lineHeight: 22, color: "#C3D0DD", marginBottom: 18 }}>{tr("Vào bằng Gmail hoặc số điện thoại")}</Text>
        <View style={{ gap: 12 }}>
          <Pressy accessibilityLabel={signUp} onPress={() => onStart("signup", by)} style={[button, { backgroundColor: "#FB8A45" }]}>
            <Text style={[label, { color: "#2A1303" }]}>{signUp}</Text>
          </Pressy>
          <Pressy accessibilityLabel={tr("Đăng nhập")} onPress={() => onStart("login", by)} style={[button, { backgroundColor: "rgba(255,255,255,0.12)", borderWidth: 1, borderColor: "rgba(255,255,255,0.4)" }]}>
            <Text style={[label, { color: "#FFFFFF" }]}>{tr("Đăng nhập")}</Text>
          </Pressy>
        </View>
        <View style={{ marginTop: 16 }}><AgreeLine onDark /></View>
      </SafeAreaView>
    </View>
  );
}
