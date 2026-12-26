import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { Button, Field, H1, Note, P, Screen, color, font, formatDate, formatTime, type, type Contract, type User, tr, Icon } from "@goan/mobile";
import { api } from "@/api";

/** Hợp đồng hợp tác: đọc toàn văn, ký bằng họ tên đúng hồ sơ. Ký xong mới bật nhận chuyến được. */
export default function ContractScreen() {
  const router = useRouter();
  const [c, setC] = useState<Contract | null>(null);
  const [me, setMe] = useState<User | null>(null);
  const [name, setName] = useState("");
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useFocusEffect(useCallback(() => {
    Promise.all([api.get<Contract>("/contracts/current"), api.get<User>("/users/me")])
      .then(([k, u]) => { setC(k); setMe(u); }).catch((e: Error) => setError(e.message));
  }, []));

  async function sign() {
    if (!c) return;
    setBusy(true);
    setError(null);
    try {
      setC(await api.post<Contract>("/contracts/current/sign", { version: c.version, signer_name: name.trim(), agree }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!c) return <Screen back>{error ? <Note tone="danger">{error}</Note> : <P muted>{tr("Đang tải hợp đồng…")}</P>}</Screen>;

  const footer = c.signed ? (
    <Button title={tr("Về ca làm")} onPress={() => router.replace("/(tabs)")} />
  ) : (
    <View style={{ gap: 10 }}>
      <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: agree }} onPress={() => setAgree(!agree)} style={{ flexDirection: "row", gap: 10, alignItems: "flex-start" }}>
        <View style={{ width: 24, height: 24, borderRadius: 6, borderWidth: 2, borderColor: agree ? color.primary : color.disabled, backgroundColor: agree ? color.primary : "transparent", alignItems: "center", justifyContent: "center", marginTop: 1 }}>
          {agree ? <Icon name="check" size={16} color={color.onPrimary} mono /> : null}
        </View>
        <Text style={[type.body, { flex: 1, fontSize: 15 }]}>{tr("Tôi đã đọc, hiểu và đồng ý toàn bộ điều khoản của hợp đồng này.")}</Text>
      </Pressable>
      <Button title={tr("Ký hợp đồng")} loading={busy} disabled={!agree || name.trim().length < 2} onPress={sign} />
    </View>
  );

  return (
    <Screen back footer={footer}>
      <View style={{ gap: 4 }}>
        <Text style={type.caption}>{tr("Phiên bản")} {c.version}</Text>
        <H1>{c.title}</H1>
      </View>
      {c.signed ? (
        <Note>
          {tr("Đã ký bởi")} {c.signer_name} {tr("lúc")} {formatTime(c.signed_at)} {tr("ngày")} {formatDate(c.signed_at)}{tr(". Mã đối chiếu nội dung:")} {c.content_sha256.slice(0, 12).toUpperCase()}.
        </Note>
      ) : (
        <P muted>{tr("Đọc kỹ trước khi ký. Chữ ký điện tử gồm họ tên, thời điểm, thiết bị và địa chỉ mạng của bạn.")}</P>
      )}
      {c.sections.map((s) => (
        <View key={s.heading} style={{ gap: 6 }}>
          <Text style={[type.title, { fontSize: 17 }]}>{s.heading}</Text>
          <Text style={[type.body, { fontSize: 15.5, lineHeight: 23 }]}>{s.body}</Text>
        </View>
      ))}
      {!c.signed ? (
        <View style={{ gap: 8, marginTop: 8 }}>
          <Field label={tr("Ký tên: gõ đúng họ tên \"{0}\"", me?.full_name ?? "")} value={name} onChangeText={setName} autoCapitalize="words" placeholder={tr("Họ và tên")} />
          <Text style={{ fontFamily: font.semibold, fontSize: 22, color: color.ink, minHeight: 30, fontStyle: "italic" }}>{name}</Text>
        </View>
      ) : null}
      {error ? <Note tone="danger">{error}</Note> : null}
    </Screen>
  );
}
