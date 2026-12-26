import { useEffect, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { H1, Note, P, Screen, color, font, tap, tr, type, type LegalDoc } from "@goan/mobile";
import { api } from "@/api";

type Kind = "terms" | "privacy";
export default function Legal() {
  const [kind, setKind] = useState<Kind>("terms");
  const [docs, setDocs] = useState<Partial<Record<Kind, LegalDoc>>>({});
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    (["terms", "privacy"] as const).forEach((k) => api.get<LegalDoc>(`/info/legal/${k}`).then((d) => setDocs((o) => ({ ...o, [k]: d }))).catch((e: Error) => setError(e.message)));
  }, []);
  const doc = docs[kind];
  return (
    <Screen back>
      <H1>{tr("Điều khoản và chính sách")}</H1>
      <View accessibilityRole="tablist" style={{ flexDirection: "row", backgroundColor: color.field, borderRadius: 16, padding: 4 }}>
        {(["terms", "privacy"] as const).map((k) => (
          <Pressable key={k} accessibilityRole="tab" accessibilityState={{ selected: k === kind }} onPress={() => { tap(); setKind(k); }}
            style={{ flex: 1, minHeight: 44, borderRadius: 12, alignItems: "center", justifyContent: "center", backgroundColor: k === kind ? color.paper : "transparent" }}>
            <Text style={{ fontFamily: font.semibold, fontSize: 14.5, color: k === kind ? color.text : color.muted }}>{k === "terms" ? tr("Điều khoản") : tr("Bảo mật")}</Text>
          </Pressable>
        ))}
      </View>
      {error ? <Note tone="danger">{error}</Note> : null}
      {doc ? <P muted>{tr("Cập nhật {0}", doc.updated)}</P> : null}
      {doc?.sections.map((s) => <View key={s.title} style={{ gap: 4 }}><Text accessibilityRole="header" style={type.title}>{s.title}</Text><Text style={type.body}>{s.body}</Text></View>)}
    </Screen>
  );
}
