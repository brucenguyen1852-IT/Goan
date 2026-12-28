import { CameraView, useCameraPermissions } from "expo-camera";
import { useRef, useState } from "react";
import { Linking, Modal, Pressable, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Button, Icon, font, tr } from "@goan/mobile";

export interface CccdInfo { national_id: string; full_name: string; date_of_birth: string | null; address: string | null }

export function readCccd(raw: string): CccdInfo | null {
  const part = raw.trim().split("|").map((s) => s.trim());
  const [id, , name, born, , address] = part;
  if (part.length < 6 || !id || !/^\d{12}$/.test(id) || !name) return null;
  const d = /^(\d{2})(\d{2})(\d{4})$/.exec(born ?? "");
  return { national_id: id, full_name: name, date_of_birth: d ? `${d[3]}-${d[2]}-${d[1]}` : null, address: address ? address.slice(0, 255) : null };
}

export function CccdScan({ open, onClose, onRead }: { open: boolean; onClose: () => void; onRead: (info: CccdInfo) => void }) {
  const insets = useSafeAreaInsets();
  const [perm, ask] = useCameraPermissions();
  const [wrong, setWrong] = useState(false);
  const done = useRef(false);

  function handle(data: string) {
    if (done.current) return;
    const info = readCccd(data);
    if (!info) return setWrong(true);
    done.current = true;
    onRead(info);
  }

  return (
    <Modal visible={open} animationType="slide" onRequestClose={onClose} onShow={() => { done.current = false; setWrong(false); }}>
      <View style={{ flex: 1, backgroundColor: "#07131F", paddingTop: insets.top, paddingBottom: insets.bottom + 16 }}>
        <View style={{ height: 56, paddingHorizontal: 12, flexDirection: "row", alignItems: "center", gap: 8 }}>
          <Pressable accessibilityRole="button" accessibilityLabel={tr("Đóng")} onPress={onClose} style={{ width: 44, height: 44, alignItems: "center", justifyContent: "center" }}><Icon name="x" size={24} color="#FFFFFF" /></Pressable>
          <Text accessibilityRole="header" style={{ fontFamily: font.bold, fontSize: 18, color: "#FFFFFF" }}>{tr("Quét mã QR trên CCCD")}</Text>
        </View>
        <View style={{ flex: 1, margin: 16, borderRadius: 22, overflow: "hidden", backgroundColor: "#12273D", justifyContent: "center" }}>
          {open && perm?.granted ? (
            <>
              <CameraView style={{ position: "absolute", left: 0, right: 0, top: 0, bottom: 0 }} facing="back" barcodeScannerSettings={{ barcodeTypes: ["qr"] }} onBarcodeScanned={({ data }) => handle(data)} />
              <View pointerEvents="none" style={{ alignSelf: "center", width: 210, height: 210, borderRadius: 24, borderWidth: 3, borderColor: "#FB8A45" }} />
            </>
          ) : (
            <View style={{ padding: 24, gap: 16 }}>
              <Text style={{ fontFamily: font.regular, fontSize: 16, lineHeight: 23, textAlign: "center", color: "#FFFFFF" }}>{tr("Cần quyền camera để quét mã QR.")}</Text>
              <Button title={tr("Cho phép camera")} onPress={() => (perm && !perm.canAskAgain ? Linking.openSettings() : ask())} />
            </View>
          )}
        </View>
        <Text accessibilityLiveRegion="polite" style={{ paddingHorizontal: 24, fontFamily: font.medium, fontSize: 15, lineHeight: 22, textAlign: "center", color: wrong ? "#FFB48A" : "#D5E1EC" }}>
          {wrong ? tr("Mã này không phải mã trên CCCD. Mã trong VNeID là mã riêng, không đọc được ở đây.") : tr("Mã QR nằm ở góc trên bên phải mặt trước CCCD, hoặc mặt sau thẻ Căn cước mới.")}
        </Text>
      </View>
    </Modal>
  );
}
