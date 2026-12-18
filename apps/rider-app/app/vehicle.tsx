import { useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, Text, View } from "react-native";
import { Button, Field, H1, P, Screen, color, font, tr } from "@goan/mobile";
import { useRider, type Vehicle } from "@/store";

const PLATE = /^\d{2}[A-Z][A-Z0-9]?-?\d{3}\.?\d{1,2}$/;

export default function VehicleScreen() {
  const router = useRouter();
  const { vehicle, emergency, saveVehicle } = useRider();
  const [busy, setBusy] = useState(false);
  const [model, setModel] = useState(vehicle?.model ?? "");
  const [plate, setPlate] = useState(vehicle?.plate ?? "");
  const [gearbox, setGearbox] = useState<Vehicle["gearbox"]>(vehicle?.gearbox ?? "auto");
  const [ename, setEname] = useState(emergency?.name ?? "");
  const [ephone, setEphone] = useState(emergency?.phone ?? "");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    const p = plate.trim().toUpperCase();
    if (!model.trim()) return setError(tr("Nhập dòng xe, ví dụ Toyota Vios."));
    if (!PLATE.test(p)) return setError(tr("Biển số chưa đúng dạng, ví dụ 51K-123.45."));
    setBusy(true);
    try {
      await saveVehicle({ model: model.trim(), plate: p, gearbox }, ename.trim() ? { name: ename.trim(), phone: ephone.replace(/\D/g, "") } : null);
      router.back();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen back footer={<Button title={tr("Lưu")} onPress={submit} loading={busy} />}>
      <H1>{tr("Xe tài xế sẽ lái")}</H1>
      <Field label={tr("Dòng xe")} value={model} onChangeText={setModel} placeholder={tr("Ví dụ: Mazda CX-5")} />
      <Field label={tr("Biển số")} value={plate} onChangeText={setPlate} autoCapitalize="characters" placeholder="51K-123.45" error={error} />
      <View style={{ gap: 6 }}>
        <Text style={{ fontFamily: font.semibold, fontSize: 15, color: color.text }}>{tr("Hộp số")}</Text>
        <View accessibilityRole="radiogroup" style={{ flexDirection: "row", gap: 8 }}>
          {(["auto", "manual"] as const).map((g) => (
            <Pressable key={g} accessibilityRole="radio" accessibilityState={{ checked: gearbox === g }} onPress={() => setGearbox(g)} style={{ flex: 1, minHeight: 48, borderRadius: 24, alignItems: "center", justifyContent: "center", backgroundColor: gearbox === g ? color.ink : color.field }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 16, color: gearbox === g ? color.paper : color.ink }}>{g === "auto" ? tr("Số tự động") : tr("Số sàn")}</Text>
            </Pressable>
          ))}
        </View>
      </View>
      <P muted>{tr("Người liên hệ khẩn cấp nhận tin khi bạn bấm SOS trong chuyến. Không bắt buộc.")}</P>
      <Field label={tr("Tên người liên hệ khẩn cấp")} value={ename} onChangeText={setEname} />
      <Field label={tr("Số điện thoại người đó")} keyboardType="phone-pad" value={ephone} onChangeText={setEphone} />
    </Screen>
  );
}
