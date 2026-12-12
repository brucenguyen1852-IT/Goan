import * as ImagePicker from "expo-image-picker";
import { useRouter } from "expo-router";
import { useState } from "react";
import { Image, Pressable, Text, View } from "react-native";
import { Button, Field, H1, Note, P, Screen, color, font, type EkycResult } from "@goan/mobile";
import { api } from "@/api";
import { uploadImage } from "@/upload";

type Slot = "front" | "back" | "license" | "selfie";
const SLOTS: { key: Slot; label: string; front?: boolean }[] = [
  { key: "front", label: "CCCD mặt trước" },
  { key: "back", label: "CCCD mặt sau" },
  { key: "license", label: "GPLX mặt trước" },
  { key: "selfie", label: "Ảnh chân dung nhìn thẳng", front: true },
];

/** Hồ sơ tài xế: CCCD gắn chip, GPLX, ảnh chân dung làm mốc đối chiếu selfie ngẫu nhiên. */
export default function Onboarding() {
  const router = useRouter();
  const [cccd, setCccd] = useState("");
  const [photos, setPhotos] = useState<Partial<Record<Slot, string>>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<EkycResult | null>(null);

  async function shoot(slot: Slot, front?: boolean) {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) return setError("Cần quyền camera để chụp giấy tờ.");
    const r = await ImagePicker.launchCameraAsync({ quality: 0.7, cameraType: front ? ImagePicker.CameraType.front : ImagePicker.CameraType.back });
    if (!r.canceled && r.assets[0]) setPhotos((p) => ({ ...p, [slot]: r.assets[0]!.uri }));
  }

  async function submit() {
    if (!/^\d{12}$/.test(cccd)) return setError("Số CCCD gồm 12 chữ số.");
    if (SLOTS.some((s) => !photos[s.key])) return setError("Chụp đủ 3 ảnh giấy tờ và ảnh chân dung.");
    setBusy(true);
    setError(null);
    try {
      await Promise.all((["front", "back", "license"] as const).map((k) => uploadImage(photos[k]!, "document")));
      const selfieUrl = await uploadImage(photos.selfie!, "ekyc");
      setDone(await api.post<EkycResult>("/drivers/me/ekyc", { national_id_number: cccd, selfie_reference_url: selfieUrl }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <Screen footer={<Button title="Về màn hình ca làm" onPress={() => router.replace("/(tabs)")} />}>
        <H1>Hồ sơ đang chờ duyệt</H1>
        <P muted>CCCD {done.national_id_masked ?? ""} đã được ghi nhận. Đội vận hành kiểm tra giấy tờ và đối chiếu khuôn mặt, thường trong 24 giờ. Bạn nhận thông báo khi có kết quả.</P>
      </Screen>
    );
  }

  return (
    <Screen footer={<Button title="Gửi hồ sơ" loading={busy} onPress={submit} />}>
      <H1>Hồ sơ tài xế</H1>
      <P muted>Số CCCD được mã hoá khi lưu, nhân viên chỉ thấy 4 số cuối.</P>
      <Field label="Số CCCD gắn chip" keyboardType="number-pad" maxLength={12} value={cccd} onChangeText={setCccd} />
      <View style={{ gap: 8 }}>
        {SLOTS.map((s) => (
          <Pressable key={s.key} accessibilityRole="button" onPress={() => shoot(s.key, s.front)} style={{ flexDirection: "row", alignItems: "center", gap: 12, minHeight: 64, padding: 10, borderRadius: 10, backgroundColor: photos[s.key] ? "#E7F5EE" : color.fog }}>
            {photos[s.key] ? <Image source={{ uri: photos[s.key] }} style={{ width: 44, height: 44, borderRadius: 6 }} accessibilityIgnoresInvertColors /> : <View style={{ width: 44, height: 44, borderRadius: 6, backgroundColor: color.field }} />}
            <Text style={{ flex: 1, fontFamily: font.semibold, fontSize: 16 }}>{s.label}</Text>
            <Text style={{ fontFamily: font.medium, fontSize: 14.5, color: color.muted }}>{photos[s.key] ? "Chụp lại" : "Chụp"}</Text>
          </Pressable>
        ))}
      </View>
      {error ? <Note tone="danger">{error}</Note> : null}
    </Screen>
  );
}
