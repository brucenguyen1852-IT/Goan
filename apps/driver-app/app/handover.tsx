import * as ImagePicker from "expo-image-picker";
import { useLocalSearchParams, useRouter } from "expo-router";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { useEffect, useState } from "react";
import { ActivityIndicator, Image, Pressable, Text, View, useWindowDimensions } from "react-native";
import { Button, FUEL_LABEL, Field, H1, Note, P, Screen, color, font, type, type HandoverPhase, tr, lz, Icon } from "@goan/mobile";
import { api } from "@/api";
import { uploadHandoverPhoto } from "@/upload";

const SHOTS = lz(() => ([tr("Đầu xe"), tr("Đuôi xe"), tr("Bên trái"), tr("Bên phải"), tr("Đồng hồ km & xăng"), tr("Nội thất")]));
const REQUIRED = 4;
const GAP = 12;

type Shot = { uri: string; key: string | null; error?: string };

export default function HandoverScreen() {
  const { trip, phase } = useLocalSearchParams<{ trip: string; phase: HandoverPhase }>();
  const router = useRouter();
  const pickup = phase !== "dropoff";
  const { width } = useWindowDimensions();
  const tileW = Math.floor((width - 40 - GAP) / 2);
  const [shots, setShots] = useState<(Shot | null)[]>(SHOTS.map(() => null));
  const [odo, setOdo] = useState("");
  const [fuel, setFuel] = useState<string | null>(null);
  const [belongings, setBelongings] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Ảnh đã tải lên được giữ lại: bấm lùi, hay Android tắt app lúc mở camera, thì không phải chụp lại từ đầu.
  const draft = `goan.handover.${trip}.${pickup ? "pickup" : "dropoff"}`;
  useEffect(() => {
    AsyncStorage.getItem(draft).then((raw) => {
      if (raw) setShots((p) => (JSON.parse(raw) as (Shot | null)[]).map((x, i) => p[i] ?? x));
    }).catch(() => undefined);
  }, [draft]);
  useEffect(() => {
    if (shots.some((x) => x?.key)) AsyncStorage.setItem(draft, JSON.stringify(shots.map((x) => (x?.key ? x : null)))).catch(() => undefined);
  }, [shots, draft]);

  async function shoot(i: number) {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) return setError(tr("Cần quyền camera để chụp ảnh xe."));
    const r = await ImagePicker.launchCameraAsync({ quality: 0.5 });
    if (r.canceled || !r.assets[0]) return;
    const uri = r.assets[0].uri;
    setShots((p) => p.map((x, j) => (j === i ? { uri, key: null } : x)));
    try {
      const up = await uploadHandoverPhoto(trip!, uri);
      setShots((p) => p.map((x, j) => (j === i ? { uri, key: up.key } : x)));
    } catch (e) {
      setShots((p) => p.map((x, j) => (j === i ? { uri, key: null, error: (e as Error).message } : x)));
    }
  }

  const done = shots.filter((x) => x?.key).length;
  const uploading = shots.some((x) => x && !x.key && !x.error);
  const coreDone = shots.slice(0, REQUIRED).every((x) => x?.key);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/trips/${trip}/handover`, {
        phase: pickup ? "pickup" : "dropoff",
        photo_keys: shots.filter((x): x is Shot => !!x?.key).map((x) => x.key),
        odometer_km: odo ? Number(odo.replace(/\D/g, "")) : null,
        fuel_level: fuel,
        belongings: belongings || null,
        note: note || null,
      });
      await AsyncStorage.removeItem(draft).catch(() => undefined);
      router.canGoBack() ? router.back() : router.replace(`/trip/${trip}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen back footer={<Button title={pickup ? tr("Lưu biên bản nhận xe") : tr("Lưu biên bản trả xe")} disabled={!coreDone || uploading} loading={busy} onPress={submit} />}>
      <H1>{pickup ? tr("Biên bản nhận xe") : tr("Biên bản trả xe")}</H1>
      <P muted>
        {pickup
          ? tr("Chụp xe của khách trước khi lái: bốn góc, đồng hồ km và mức xăng. Có vết trầy sẵn thì chụp cận và ghi chú. Đây là bằng chứng bảo vệ bạn nếu khách khiếu nại.")
          : tr("Chụp lại xe tại điểm trả, cùng các góc như lúc nhận. Khách xem ảnh và xác nhận trong app.")}
      </P>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: GAP }}>
        {SHOTS.map((label, i) => {
          const sh = shots[i];
          const state = !sh ? "empty" : sh.key ? "ok" : sh.error ? "error" : "loading";
          return (
            <Pressable key={label} accessibilityRole="button" accessibilityLabel={tr("Chụp {0}", label)} onPress={() => shoot(i)}
              style={{ width: tileW, height: tileW * 0.78, borderRadius: 18, overflow: "hidden", backgroundColor: color.paper, borderWidth: state === "error" ? 2 : state === "empty" ? 1.5 : 0, borderColor: state === "error" ? color.danger : color.border, borderStyle: state === "empty" ? "dashed" : "solid" }}>
              {sh ? <Image source={{ uri: sh.uri }} style={{ position: "absolute", width: "100%", height: "100%" }} /> : null}
              {state === "empty" ? (
                <View style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: 8, padding: 8 }}>
                  <View style={{ width: 44, height: 44, borderRadius: 22, backgroundColor: color.primarySoft, alignItems: "center", justifyContent: "center" }}><Icon name="camera" size={21} /></View>
                  <Text numberOfLines={2} style={{ fontFamily: font.semibold, fontSize: 14, color: color.text, textAlign: "center" }}>{label}</Text>
                  {i >= REQUIRED ? <Text style={[type.caption, { fontSize: 12 }]}>{tr("Nên có")}</Text> : null}
                </View>
              ) : (
                <>
                  <View style={{ position: "absolute", top: 8, right: 8, width: 28, height: 28, borderRadius: 14, alignItems: "center", justifyContent: "center", backgroundColor: state === "ok" ? color.primary : state === "error" ? color.danger : "rgba(0,0,0,0.5)" }}>
                    {state === "loading" ? <ActivityIndicator size="small" color="#FFFFFF" /> : <Icon name={state === "ok" ? "check" : "rotate-ccw"} size={15} color={state === "ok" ? color.onPrimary : color.onColor} mono />}
                  </View>
                  <View style={{ position: "absolute", left: 0, right: 0, bottom: 0, paddingHorizontal: 10, paddingVertical: 7, backgroundColor: "rgba(10,20,30,0.62)" }}>
                    <Text numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 13, color: "#FFFFFF" }}>{state === "error" ? tr("{0} · chạm để chụp lại", label) : label}</Text>
                  </View>
                </>
              )}
            </Pressable>
          );
        })}
      </View>
      {shots.find((x) => x?.error) ? <Note tone="danger">{shots.find((x) => x?.error)!.error}</Note> : null}
      <Text style={type.caption}>{tr("Đã tải")} {done}/{SHOTS.length} {tr("ảnh · bắt buộc")} {REQUIRED} {tr("góc xe")}</Text>
      <Field label={tr("Số km trên đồng hồ")} keyboardType="number-pad" value={odo} onChangeText={setOdo} placeholder={tr("Ví dụ 52340")} />
      <View style={{ gap: 8 }}>
        <Text style={type.caption}>{tr("Mức xăng")}</Text>
        <View style={{ flexDirection: "row", gap: 8 }}>
          {Object.entries(FUEL_LABEL).map(([k, v]) => (
            <Pressable key={k} accessibilityRole="radio" accessibilityState={{ checked: fuel === k }} onPress={() => setFuel(k)}
              style={{ flex: 1, minHeight: 46, borderRadius: 14, alignItems: "center", justifyContent: "center", backgroundColor: fuel === k ? color.ink : color.paper, borderWidth: fuel === k ? 0 : 1, borderColor: color.line }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 14.5, color: fuel === k ? color.onInk : color.text }}>{v}</Text>
            </Pressable>
          ))}
        </View>
      </View>
      <Field label={tr("Đồ trong xe")} value={belongings} onChangeText={setBelongings} placeholder={tr("Ví dụ: túi xách ghế sau, ô dưới ghế phụ")} />
      <Field label={pickup ? tr("Tình trạng xe khi nhận") : tr("Ghi chú khi trả xe")} value={note} onChangeText={setNote} multiline placeholder={pickup ? tr("Ví dụ: vết trầy sẵn ở cản sau bên trái") : tr("Ví dụ: đã đỗ trong hầm B1")} />
      {error ? <Note tone="danger">{error}</Note> : null}
    </Screen>
  );
}
