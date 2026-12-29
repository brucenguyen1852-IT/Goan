import { CameraView, useCameraPermissions } from "expo-camera";
import { useRef, useState } from "react";
import { Image, Linking, Modal, Pressable, Text, View, useWindowDimensions } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Button, Icon, Note, dayText, font, tap, tr } from "@goan/mobile";
import { readCccd, readPhoto, sameCard, type CardInfo, type Found } from "@/cards";
import type { DocKind } from "@/upload";

export interface Shot { key: DocKind; label: string; hint: string }

const CARD_RATIO = 85.6 / 53.98;
const QR_FRESH_MS = 4000;
const FILL = { position: "absolute", left: 0, right: 0, top: 0, bottom: 0 } as const;

function summary(i: CardInfo): string {
  return [
    i.full_name,
    i.national_id && tr("số {0}", i.national_id),
    i.license_class && tr("hạng {0}", i.license_class),
    i.license_number && tr("số {0}", i.license_number),
    i.license_expires_on && tr("hạn {0}", dayText(i.license_expires_on)),
  ].filter(Boolean).join(", ");
}

function Shooter({ shot, onClose, onSend }: { shot: Shot; onClose: () => void; onSend: (uri: string, found: Found | null) => Promise<void> }) {
  const face = shot.key === "selfie";
  const ink = face ? "#0B2238" : "#FFFFFF", soft = face ? "#4A5F73" : "#D5E1EC";
  const { width, height } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const [perm, ask] = useCameraPermissions();
  const camera = useRef<CameraView>(null);
  const [live, setLive] = useState(false);
  const [code, setCode] = useState<CardInfo | null>(null);
  const seen = useRef(0);
  const [uri, setUri] = useState<string | null>(null);
  const [found, setFound] = useState<Found | null>(null);
  const [busy, setBusy] = useState<"shoot" | "read" | "send" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function shoot() {
    setError(null);
    setBusy("shoot");
    try {
      const photo = await camera.current?.takePictureAsync({ quality: 0.7 });
      if (!photo) throw new Error(tr("Không chụp được ảnh. Đóng màn hình này rồi mở lại."));
      tap("success");
      setUri(photo.uri);
      if (shot.key === "selfie") return;
      setBusy("read");
      const live = Date.now() - seen.current < QR_FRESH_MS ? code : null;
      const read = await readPhoto(photo.uri, shot.key);
      setFound(live && !read.exact && !read.wrong && sameCard(live, read.info) ? { info: live, exact: true } : read);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  async function send() {
    if (!uri) return;
    setError(null);
    setBusy("send");
    try {
      await onSend(uri, found);
    } catch (e) {
      setError((e as Error).message);
      setBusy(null);
    }
  }

  function again() {
    setUri(null);
    setFound(null);
    setCode(null);
    setError(null);
  }

  const oval = Math.min(width - 96, (height - 420) * 0.78, 300);
  const card = Math.min(width - 32, (height - 360) * CARD_RATIO, 520);
  const frame = face ? { width: oval, height: oval / 0.78, borderRadius: oval } : { width: card, height: card / CARD_RATIO, borderRadius: 16 };
  const read = found ? summary(found.info) : "";
  const said = busy === "read" ? tr("Đang đọc thông tin trên thẻ")
    : !uri ? (code ? tr("Đã đọc mã QR. Đặt cả thẻ vào khung rồi chụp") : face ? tr("Đưa mặt vào giữa khung") : tr("Đặt thẻ vừa khít khung"))
    : found?.wrong ? tr("Thẻ này không phải {0}", shot.label)
    : read ? tr("Đã đọc: {0}", read)
    : face ? tr("Mặt rõ và nhìn thẳng chưa?") : tr("Chữ rõ và đủ 4 góc chưa?");
  const more = !uri ? shot.hint
    : busy === "read" ? tr("Chờ vài giây")
    : found?.wrong ? tr("Đổi đúng thẻ rồi chụp lại.")
    : read ? tr("Xem lại và sửa được ở bước sau.")
    : face ? tr("Ảnh này nhân viên dùng để so với giấy tờ của bạn.")
    : shot.key === "id_back" ? tr("Ảnh rõ thì dùng luôn.")
    : tr("Máy chưa đọc được chữ. Ảnh mờ hay loá thì chụp lại, ảnh rõ thì dùng luôn rồi tự gõ ở bước sau.");

  return (
    <View style={{ flex: 1, backgroundColor: face ? "#FFFFFF" : "#07131F", paddingTop: insets.top, paddingBottom: insets.bottom + 16 }}>
      <View style={{ height: 56, paddingHorizontal: 12, flexDirection: "row", alignItems: "center", gap: 8 }}>
        <Pressable accessibilityRole="button" accessibilityLabel={tr("Đóng")} onPress={onClose} style={{ width: 44, height: 44, alignItems: "center", justifyContent: "center" }}><Icon name="x" size={24} color={ink} /></Pressable>
        <Text accessibilityRole="header" style={{ flex: 1, fontFamily: font.bold, fontSize: 19, color: ink }}>{shot.label}</Text>
      </View>
      {perm && !perm.granted ? (
        <View style={{ flex: 1, justifyContent: "center", padding: 24, gap: 16 }}>
          <Text style={{ fontFamily: font.regular, fontSize: 16, lineHeight: 23, textAlign: "center", color: ink }}>{tr("Cần quyền camera để chụp giấy tờ và chân dung.")}</Text>
          <Button title={tr("Cho phép camera")} onPress={() => (perm.canAskAgain ? ask() : Linking.openSettings())} />
        </View>
      ) : (
        <>
          <View style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: 20 }}>
            <View style={{ ...frame, overflow: "hidden", backgroundColor: face ? "#E3EAF1" : "#12273D" }}>
              {perm?.granted ? (
                <CameraView ref={camera} style={FILL} facing={face ? "front" : "back"} mirror={false} animateShutter={false} onCameraReady={() => setLive(true)}
                  {...(shot.key === "id_front" || shot.key === "id_back" ? { barcodeScannerSettings: { barcodeTypes: ["qr" as const] }, onBarcodeScanned: uri ? undefined : ({ data }: { data: string }) => { const info = readCccd(data); if (!info) return; seen.current = Date.now(); if (info.national_id !== code?.national_id) { tap("success"); setCode(info); } } } : {})} />
              ) : null}
              {uri ? <Image source={{ uri }} resizeMode="cover" style={FILL} accessibilityLabel={shot.label} accessibilityIgnoresInvertColors /> : null}
              <View pointerEvents="none" style={{ ...FILL, borderWidth: 4, borderRadius: frame.borderRadius, borderColor: code || read ? "#3DBE7B" : face ? "#1770B6" : "#FB8A45" }} />
            </View>
            <View accessibilityLiveRegion="polite" style={{ gap: 6, paddingHorizontal: 24, minHeight: 104 }}>
              <Text style={{ fontFamily: font.bold, fontSize: 19, lineHeight: 26, textAlign: "center", color: ink }}>{said}</Text>
              <Text style={{ fontFamily: font.regular, fontSize: 15, lineHeight: 22, textAlign: "center", color: soft }}>{more}</Text>
            </View>
          </View>
          <View style={{ paddingHorizontal: 20, gap: 8 }}>
            {error ? <Note tone="danger">{error}</Note> : null}
            <Button title={uri ? tr("Dùng ảnh này") : tr("Chụp")} loading={busy !== null || (!uri && !live)} onPress={uri ? send : shoot} />
            <Pressable accessibilityRole="button" disabled={!uri || busy !== null} onPress={again} style={{ minHeight: 48, alignItems: "center", justifyContent: "center", opacity: uri && busy === null ? 1 : 0 }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 16, color: ink }}>{tr("Chụp lại")}</Text>
            </Pressable>
          </View>
        </>
      )}
    </View>
  );
}

export function DocCamera({ shot, onClose, onSend }: { shot: Shot | null; onClose: () => void; onSend: (uri: string, found: Found | null) => Promise<void> }) {
  return (
    <Modal visible={!!shot} animationType="slide" onRequestClose={onClose}>
      {shot ? <Shooter key={shot.key} shot={shot} onClose={onClose} onSend={onSend} /> : null}
    </Modal>
  );
}
