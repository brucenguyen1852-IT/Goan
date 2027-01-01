import * as ImagePicker from "expo-image-picker";
import { useLocalSearchParams, useRouter } from "expo-router";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { useEffect, useState } from "react";
import { ActivityIndicator, Image, Pressable, Text, View, useWindowDimensions } from "react-native";
import { Button, FUEL_LABEL, Field, Note, P, Screen, color, font, type, tr, lz, Icon, type IconName, type Trip } from "@goan/mobile";
import { api } from "@/api";
import { uploadHandoverPhoto } from "@/upload";

const SHOTS = lz(() => ([tr("Đầu xe"), tr("Đuôi xe"), tr("Bên trái"), tr("Bên phải"), tr("Đồng hồ km & xăng"), tr("Nội thất")]));
const ART: IconName[] = ["car-front", "car-rear", "car-left", "car-right", "gauge", "seat"];
const RETURN_SHOTS = lz(() => ([tr("Xe ở chỗ đỗ"), tr("Chỗ để chìa khoá")]));
const RETURN_ART: IconName[] = ["car", "key"];
const GAP = 12;

type Shot = { uri: string; key: string | null; error?: string };

export default function HandoverScreen() {
  const { trip, phase = "pickup", go } = useLocalSearchParams<{ trip: string; phase?: string; go?: string }>();
  const back = phase === "dropoff";
  const labels = back ? RETURN_SHOTS : SHOTS;
  const need = back ? 2 : 4;
  const router = useRouter();
  const { width } = useWindowDimensions();
  const tileW = Math.floor((width - 40 - GAP) / 2);
  const [shots, setShots] = useState<(Shot | null)[]>(labels.map(() => null));
  const [odo, setOdo] = useState("");
  const [fuel, setFuel] = useState<string | null>(null);
  const [belongings, setBelongings] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const draft = `goan.handover.${trip}.${phase}`;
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
  const coreDone = shots.slice(0, need).every((x) => x?.key);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/trips/${trip}/handover`, {
        phase,
        photo_keys: shots.filter((x): x is Shot => !!x?.key).map((x) => x.key),
        odometer_km: odo ? Number(odo.replace(/\D/g, "")) : null,
        fuel_level: fuel,
        belongings: belongings || null,
        note: note || null,
      });
      await AsyncStorage.removeItem(draft).catch(() => undefined);
      router.canGoBack() ? router.back() : router.replace(`/trip/${trip}`);
    } catch (e) {
      const now = back ? null : await api.get<Trip>(`/trips/${trip}`).catch(() => null);
      if (now?.status === "in_progress") return router.canGoBack() ? router.back() : router.replace(`/trip/${trip}`);
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen back title={back ? tr("Ảnh trả xe") : tr("Biên bản nhận xe")} footer={<Button title={back ? tr("Gửi ảnh cho khách") : go ? tr("Lưu ảnh và bắt đầu chuyến") : tr("Lưu biên bản nhận xe")} disabled={!coreDone || uploading} loading={busy} onPress={submit} />}>
      <P muted>
        {back ? tr("Chụp xe ở chỗ đỗ và chỗ bạn để chìa khoá.") : tr("Chụp xe của khách trước khi lái: bốn góc, đồng hồ km và mức xăng. Có vết trầy sẵn thì chụp cận và ghi chú. Đây là bằng chứng bảo vệ bạn nếu khách khiếu nại.")}
      </P>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: GAP }}>
        {labels.map((label, i) => {
          const sh = shots[i];
          const state = !sh ? "empty" : sh.key ? "ok" : sh.error ? "error" : "loading";
          return (
            <Pressable key={label} accessibilityRole="button" accessibilityLabel={tr("Chụp {0}", label)} onPress={() => shoot(i)}
              style={{ width: tileW, height: Math.max(tileW * 0.78, 124), borderRadius: 18, overflow: "hidden", backgroundColor: color.paper, borderWidth: state === "error" ? 2 : state === "empty" ? 1.5 : 0, borderColor: state === "error" ? color.danger : color.border, borderStyle: state === "empty" ? "dashed" : "solid" }}>
              {sh ? <Image source={{ uri: sh.uri }} style={{ position: "absolute", width: "100%", height: "100%" }} /> : null}
              {state === "empty" ? (
                <View style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: 6, padding: 8 }}>
                  <Icon name={(back ? RETURN_ART : ART)[i]!} size={tileW < 145 ? 40 : 56} />
                  <Text numberOfLines={2} style={{ fontFamily: font.semibold, fontSize: 14, color: color.text, textAlign: "center" }}>{label}</Text>
                  {i >= need ? <Text style={[type.caption, { fontSize: 12 }]}>{tr("Nên có")}</Text> : null}
                </View>
              ) : (
                <View style={{ position: "absolute", left: 0, right: 0, bottom: 0, paddingHorizontal: 10, paddingVertical: 7, backgroundColor: "rgba(10,20,30,0.62)" }}>
                  <Text numberOfLines={2} style={{ fontFamily: font.semibold, fontSize: 13, color: "#FFFFFF" }}>{state === "error" ? tr("{0} · chạm để chụp lại", label) : label}</Text>
                </View>
              )}
              <View style={{ position: "absolute", top: 8, right: 8, width: 28, height: 28, borderRadius: 14, alignItems: "center", justifyContent: "center", backgroundColor: { empty: color.primarySoft, ok: color.primary, error: color.danger, loading: "rgba(0,0,0,0.5)" }[state] }}>
                {state === "loading" ? <ActivityIndicator size="small" color="#FFFFFF" /> : <Icon name={state === "ok" ? "check" : state === "error" ? "rotate-ccw" : "camera"} size={15} color={state === "ok" ? color.onPrimary : state === "error" ? color.onColor : color.primary} mono />}
              </View>
            </Pressable>
          );
        })}
      </View>
      {shots.find((x) => x?.error) ? <Note tone="danger">{shots.find((x) => x?.error)!.error}</Note> : null}
      <Text style={type.caption}>{tr("Đã tải")} {done}/{labels.length} {back ? tr("ảnh") : `${tr("ảnh · bắt buộc")} ${need} ${tr("góc xe")}`}</Text>
      {back ? null : <>
      <Field label={tr("Số km trên đồng hồ")} keyboardType="number-pad" value={odo} onChangeText={setOdo} placeholder={tr("Ví dụ 52340")} />
      <View style={{ gap: 8 }}>
        <Text style={type.caption}>{tr("Mức xăng")}</Text>
        <View style={{ flexDirection: "row", gap: 8 }}>
          {Object.entries(FUEL_LABEL).map(([k, v]) => (
            <Pressable key={k} accessibilityRole="radio" accessibilityState={{ checked: fuel === k }} onPress={() => setFuel(k)}
              style={{ flex: 1, minHeight: 46, borderRadius: 14, alignItems: "center", justifyContent: "center", backgroundColor: fuel === k ? color.ink : color.paper, borderWidth: fuel === k ? 0 : 1, borderColor: color.disabled }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 14, color: fuel === k ? color.onInk : color.text }}>{v}</Text>
            </Pressable>
          ))}
        </View>
      </View>
      <Field label={tr("Đồ trong xe")} value={belongings} onChangeText={setBelongings} placeholder={tr("Ví dụ: túi xách ghế sau, ô dưới ghế phụ")} />
      <Field label={tr("Tình trạng xe khi nhận")} value={note} onChangeText={setNote} multiline placeholder={tr("Ví dụ: vết trầy sẵn ở cản sau bên trái")} />
      </>}
      {error ? <Note tone="danger">{error}</Note> : null}
    </Screen>
  );
}
