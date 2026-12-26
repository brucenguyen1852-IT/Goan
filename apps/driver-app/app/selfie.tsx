import * as ImagePicker from "expo-image-picker";
import { useRouter } from "expo-router";
import { useState } from "react";
import { Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Button, Note, color, font, type SelfieCheckResult, tr } from "@goan/mobile";
import { uploadSelfie } from "@/upload";

/** Câu nói với tài xế cho từng kết quả. Không hiện điểm giống nhau: máy chủ cũng không gửi về. */
function explain(r: SelfieCheckResult): { tone: "neutral" | "warning" | "danger"; text: string } {
  if (r.status === "passed") return { tone: "neutral", text: tr("Đúng là bạn rồi. Cảm ơn bạn, tiếp tục nhận chuyến nhé.") };
  if (r.status === "manual") return { tone: "neutral", text: tr("Máy chưa so được ảnh, nhân viên GoAn sẽ xem giúp. Bạn vẫn nhận chuyến bình thường.") };
  if (r.status === "review") return { tone: "danger", text: tr("Ảnh chưa khớp với hồ sơ. GoAn tạm dừng nhận chuyến của bạn để nhân viên xem lại, xong sẽ báo ngay. Tài khoản chưa bị phạt.") };
  switch (r.reason) {
    case "many_faces": return { tone: "warning", text: tr("Trong ảnh có hơn một người. Chụp lại chỉ một mình bạn.") };
    case "too_small": return { tone: "warning", text: tr("Mặt ở quá xa. Đưa máy lại gần rồi chụp lại.") };
    case "too_dark": return { tone: "warning", text: tr("Ảnh quá tối. Bật đèn hoặc ra chỗ sáng hơn rồi chụp lại.") };
    case "mismatch": return { tone: "warning", text: tr("Ảnh chưa khớp với hồ sơ. Giữ máy thật yên, nhìn thẳng rồi chụp lại. Còn {0} lần.", r.attempts_left ?? 1) };
    case "unreadable": return { tone: "warning", text: tr("Không đọc được ảnh. Chụp lại nhé.") };
    default: return { tone: "warning", text: tr("Không thấy rõ khuôn mặt. Nhìn thẳng, bỏ khẩu trang và kính râm rồi chụp lại.") };
  }
}

/**
 * Selfie ngẫu nhiên trong ca (máy chủ gọi khi tài xế đang rảnh). Để sau được, nhưng quá 10 phút thì
 * máy chủ tắt nhận chuyến cho tới khi chụp.
 */
export default function Selfie() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<SelfieCheckResult | null>(null);

  const leave = () => (router.canGoBack() ? router.back() : router.replace("/(tabs)"));

  async function shoot() {
    setError(null);
    try {
      const perm = await ImagePicker.requestCameraPermissionsAsync();
      if (!perm.granted) return setError(tr("Cần quyền camera để chụp selfie."));
      const r = await ImagePicker.launchCameraAsync({ quality: 0.6, cameraType: ImagePicker.CameraType.front });
      if (r.canceled || !r.assets[0]) return;
      setBusy(true);
      setResult(null);
      setResult(await uploadSelfie(r.assets[0].uri));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const said = result ? explain(result) : null;
  const done = !!result && result.status !== "retry";
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.brand, padding: 24, justifyContent: "space-between" }}>
      <View style={{ gap: 14, marginTop: 40 }}>
        <Text style={{ color: color.onColor, fontFamily: font.bold, fontSize: 28, letterSpacing: -0.6 }}>{tr("Selfie xác minh")}</Text>
        <Text style={{ color: color.onColor, opacity: 0.85, fontFamily: font.regular, fontSize: 16, lineHeight: 23 }}>
          {tr("Để khách yên tâm đúng người đã đăng ký đang cầm lái. Nhìn thẳng, đủ sáng, bỏ khẩu trang và kính râm.")}
        </Text>
        <Text style={{ color: color.onColor, opacity: 0.85, fontFamily: font.regular, fontSize: 15, lineHeight: 21 }}>
          {tr("Ảnh được so trên máy chủ GoAn với chân dung chụp tại văn phòng. Khớp là xoá ngay.")}
        </Text>
        {said ? <Note tone={said.tone}>{said.text}</Note> : null}
        {error ? <Note tone="danger">{error}</Note> : null}
      </View>
      {done ? <Button variant="secondary" title={tr("Xong")} onPress={leave} /> : (
        <View style={{ gap: 10 }}>
          <Button variant="secondary" title={result ? tr("Chụp lại") : tr("Chụp selfie")} loading={busy} onPress={shoot} />
          <Text accessibilityRole="button" onPress={busy ? undefined : leave} style={{ color: color.onColor, fontFamily: font.semibold, fontSize: 16, textAlign: "center", paddingVertical: 12 }}>{tr("Để sau")}</Text>
        </View>
      )}
    </SafeAreaView>
  );
}
