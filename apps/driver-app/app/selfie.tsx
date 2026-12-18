import * as ImagePicker from "expo-image-picker";
import { useRouter } from "expo-router";
import { useState } from "react";
import { Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Button, Note, color, font, type SelfieCheckResult, tr } from "@goan/mobile";
import { api } from "@/api";
import { uploadImage } from "@/upload";

/**
 * Selfie ngẫu nhiên 30–90 phút mỗi phiên (server đẩy `selfie_check_required`). Không thể bỏ qua:
 * độ khớp dưới 0,85 so với ảnh eKYC thì tài khoản bị khoá để chống tráo người lái.
 */
export default function Selfie() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<SelfieCheckResult | null>(null);

  async function shoot() {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) return setError(tr("Cần quyền camera để chụp selfie."));
    const r = await ImagePicker.launchCameraAsync({ quality: 0.6, cameraType: ImagePicker.CameraType.front });
    if (r.canceled || !r.assets[0]) return;
    setBusy(true);
    setError(null);
    try {
      const url = await uploadImage(r.assets[0].uri, "selfie");
      setResult(await api.post<SelfieCheckResult>("/drivers/me/selfie-check", { selfie_url: url }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.brand, padding: 24, justifyContent: "space-between" }}>
      <View style={{ gap: 14, marginTop: 40 }}>
        <Text style={{ color: color.onColor, fontFamily: font.bold, fontSize: 28, letterSpacing: -0.6 }}>{tr("Selfie xác minh")}</Text>
        <Text style={{ color: "#C8C8C8", fontFamily: font.regular, fontSize: 16, lineHeight: 23 }}>
          {tr("Ảnh được đối chiếu với hồ sơ eKYC của bạn. Nhìn thẳng, đủ sáng, không đeo khẩu trang hay kính râm.")}
        </Text>
        {result ? <Note tone={result.passed ? "neutral" : "danger"}>{result.passed ? tr("Khớp {0}. Cảm ơn bạn, tiếp tục nhận chuyến.", result.match_score.toFixed(2)) : tr("Không khớp ({0}). Tài khoản tạm khoá; mở khiếu nại trong mục Tài khoản để đội rủi ro xem lại.", result.match_score.toFixed(2))}</Note> : null}
        {error ? <Note tone="danger">{error}</Note> : null}
      </View>
      {result ? <Button variant="secondary" title="Xong" onPress={() => router.back()} /> : <Button variant="secondary" title={tr("Chụp selfie")} loading={busy} onPress={shoot} />}
    </SafeAreaView>
  );
}
