import { useState } from "react";
import { Image, Text, View } from "react-native";
import { tr } from "./i18n";
import { color, font } from "./theme";

const initials = (name: string) => name.trim().split(/\s+/).slice(-2).map((w) => w[0]?.toUpperCase() ?? "").join("");

export function Avatar({ name, photo, size }: { name: string; photo?: string | null; size: number }) {
  const [broken, setBroken] = useState<string | null>(null);
  return (
    <View style={{ width: size, height: size, borderRadius: size / 2, backgroundColor: color.brand, alignItems: "center", justifyContent: "center" }}>
      <Text allowFontScaling={false} style={{ fontFamily: font.semibold, fontSize: Math.round(size * 0.35), color: "#FFFFFF" }}>{initials(name)}</Text>
      {photo && photo !== broken ? <Image source={{ uri: photo }} onError={() => setBroken(photo)} accessibilityLabel={tr("Ảnh của {0}", name)} style={{ position: "absolute", width: size, height: size, borderRadius: size / 2 }} /> : null}
    </View>
  );
}
