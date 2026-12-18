import { CameraView, useCameraPermissions } from "expo-camera";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useRef, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Button, Field, Note, color, font, type PartnerQrInfo, tr, Icon } from "@goan/mobile";
import { api } from "@/api";
import { DEMO } from "@goan/mobile";
import * as Location from "expo-location";

async function riderPosition(): Promise<{ lat: number; lng: number } | Record<string, never>> {
  if (DEMO) return {}; // bản demo trên máy tính không có GPS thật của khách
  try {
    const perm = await Location.getForegroundPermissionsAsync();
    if (!perm.granted) return {};
    const p = await Location.getLastKnownPositionAsync({ maxAge: 120_000 });
    return p ? { lat: p.coords.latitude, lng: p.coords.longitude } : {};
  } catch {
    return {};
  }
}
import { useRider } from "@/store";

/**
 * Hai việc quét dùng chung một màn camera:
 *  - /scan/<tripId>: khách quét QR trên máy tài xế → verify-qr (bắt buộc để chuyến bắt đầu)
 *  - /scan/partner: quét QR trên bàn quán đối tác → đặt điểm đón tại quán
 */
export default function Scan() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [perm, ask] = useCameraPermissions();
  const [manual, setManual] = useState("");
  const [error, setError] = useState<string | null>(null);
  const handling = useRef(false);
  const partner = id === "partner";

  async function handle(raw: string) {
    if (handling.current) return;
    handling.current = true;
    setError(null);
    try {
      const code = raw.trim();
      if (partner) {
        const token = code.split("/").pop() ?? code;
        const info = await api.get<PartnerQrInfo>(`/partners/qr/${encodeURIComponent(token)}`);
        if (!info.pickup) throw new Error(tr("Quán này chưa có toạ độ điểm đón. Hãy nhập điểm đón bằng tay."));
        useRider.getState().setDraft({ pickup: { ...info.pickup, name: info.name, address: info.address ?? info.name }, partnerToken: token });
        router.replace("/search");
      } else {
        // Gửi kèm vị trí máy khách (nếu có) để máy chủ đối chiếu: khách phải đứng cạnh tài xế.
        await api.post(`/trips/${id}/verify-qr`, { qr_token: code, ...(await riderPosition()) });
        router.canGoBack() ? router.back() : router.replace(`/trip/${id}`);
      }
    } catch (e) {
      setError((e as Error).message);
      setTimeout(() => (handling.current = false), 1500);
    }
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.brand }}>
      <Pressable accessibilityRole="button" accessibilityLabel={tr("Đóng")} onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))} style={{ width: 44, height: 44, margin: 8, alignItems: "center", justifyContent: "center" }}>
        <Icon name="x" size={26} color={color.onColor} mono />
      </Pressable>
      <View style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: 18, padding: 20 }}>
        <Text style={{ color: color.onColor, fontFamily: font.semibold, fontSize: 19, textAlign: "center" }}>
          {partner ? tr("Quét mã QR trên bàn của quán") : tr("Quét mã QR trên điện thoại tài xế")}
        </Text>
        <View style={{ width: 260, height: 260, borderRadius: 18, overflow: "hidden", borderWidth: 3, borderColor: color.paper }}>
          {perm?.granted ? (
            <CameraView style={{ flex: 1 }} facing="back" barcodeScannerSettings={{ barcodeTypes: ["qr"] }} onBarcodeScanned={({ data }) => handle(data)} />
          ) : (
            <View style={{ flex: 1, alignItems: "center", justifyContent: "center", padding: 16, gap: 12 }}>
              <Text style={{ color: color.onColor, fontFamily: font.regular, fontSize: 15, textAlign: "center" }}>{tr("GoAn cần camera để quét mã.")}</Text>
              <Button title={tr("Cho phép camera")} variant="secondary" onPress={ask} />
            </View>
          )}
        </View>
        {error ? <Note tone="danger">{error}</Note> : null}
      </View>
      {!partner ? (
        <View style={{ backgroundColor: color.paper, padding: 16, gap: 8 }}>
          <Field label={tr("Hoặc nhập mã in dưới QR (phân biệt chữ hoa, chữ thường)")} value={manual} onChangeText={setManual} autoCapitalize="none" autoCorrect={false} placeholder={tr("Mã trên màn hình tài xế")} />
          <Button title={tr("Xác nhận mã")} disabled={manual.trim().length < 6} onPress={() => { handling.current = false; handle(manual); }} />
        </View>
      ) : null}
    </SafeAreaView>
  );
}
