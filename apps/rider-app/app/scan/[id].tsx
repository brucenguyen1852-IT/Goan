import { Feather } from "@expo/vector-icons";
import { CameraView, useCameraPermissions } from "expo-camera";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useRef, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Button, Field, Note, color, font, type PartnerQrInfo } from "@goan/mobile";
import { api } from "@/api";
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
        if (!info.pickup) throw new Error("Quán này chưa có toạ độ điểm đón. Hãy nhập điểm đón bằng tay.");
        useRider.getState().setDraft({ pickup: { ...info.pickup, name: info.name, address: info.address ?? info.name }, partnerToken: token });
        router.replace("/search");
      } else {
        await api.post(`/trips/${id}/verify-qr`, { qr_token: code.toUpperCase() });
        router.back();
      }
    } catch (e) {
      setError((e as Error).message);
      setTimeout(() => (handling.current = false), 1500);
    }
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.ink }}>
      <Pressable accessibilityRole="button" accessibilityLabel="Đóng" onPress={() => router.back()} style={{ width: 44, height: 44, margin: 8, alignItems: "center", justifyContent: "center" }}>
        <Feather name="x" size={26} color={color.paper} />
      </Pressable>
      <View style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: 18, padding: 20 }}>
        <Text style={{ color: color.paper, fontFamily: font.semibold, fontSize: 19, textAlign: "center" }}>
          {partner ? "Quét mã QR trên bàn của quán" : "Quét mã QR trên điện thoại tài xế"}
        </Text>
        <View style={{ width: 260, height: 260, borderRadius: 18, overflow: "hidden", borderWidth: 3, borderColor: color.paper }}>
          {perm?.granted ? (
            <CameraView style={{ flex: 1 }} facing="back" barcodeScannerSettings={{ barcodeTypes: ["qr"] }} onBarcodeScanned={({ data }) => handle(data)} />
          ) : (
            <View style={{ flex: 1, alignItems: "center", justifyContent: "center", padding: 16, gap: 12 }}>
              <Text style={{ color: color.paper, fontFamily: font.regular, fontSize: 15, textAlign: "center" }}>GoAn cần camera để quét mã.</Text>
              <Button title="Cho phép camera" variant="secondary" onPress={ask} />
            </View>
          )}
        </View>
        {error ? <Note tone="danger">{error}</Note> : null}
      </View>
      {!partner ? (
        <View style={{ backgroundColor: color.paper, padding: 16, gap: 8 }}>
          <Field label="Hoặc nhập mã in dưới QR" value={manual} onChangeText={setManual} autoCapitalize="characters" placeholder="GA-XXXX-XXXX" />
          <Button title="Xác nhận mã" disabled={manual.trim().length < 6} onPress={() => { handling.current = false; handle(manual); }} />
        </View>
      ) : null}
    </SafeAreaView>
  );
}
