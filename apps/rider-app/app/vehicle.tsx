import { useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, Text, View } from "react-native";
import { Button, Field, P, Screen, color, dayText, dayToIso, font, tr, type, typeDay } from "@goan/mobile";
import { useRider, type Vehicle } from "@/store";

const PLATE = /^\d{2}[A-Z][A-Z0-9]?-?\d{3}\.?\d{1,2}$/;

export default function VehicleScreen() {
  const router = useRouter();
  const { vehicle, emergency, inspectionDue, saveVehicle } = useRider();
  const [busy, setBusy] = useState(false);
  const [model, setModel] = useState(vehicle?.model ?? "");
  const [plate, setPlate] = useState(vehicle?.plate ?? "");
  const [gearbox, setGearbox] = useState<Vehicle["gearbox"]>(vehicle?.gearbox ?? "auto");
  const [ename, setEname] = useState(emergency?.name ?? "");
  const [ephone, setEphone] = useState(emergency?.phone ?? "");
  const [typedDue, setTypedDue] = useState<string | null>(null);
  const due = typedDue ?? dayText(inspectionDue);
  const [error, setError] = useState<string | null>(null);
  const [dueError, setDueError] = useState<string | null>(null);

  async function submit() {
    const p = plate.trim().toUpperCase();
    if (!model.trim()) return setError(tr("Nhập dòng xe, ví dụ Toyota Vios."));
    if (!PLATE.test(p)) return setError(tr("Biển số chưa đúng dạng, ví dụ 43A-123.45."));
    setError(null);
    if (due && !dayToIso(due)) return setDueError(tr("Nhập đủ ngày, tháng, năm, ví dụ 15/08/2027."));
    setDueError(null);
    setBusy(true);
    try {
      await saveVehicle({ model: model.trim(), plate: p, gearbox }, ename.trim() ? { name: ename.trim(), phone: ephone.replace(/\D/g, "") } : null, typedDue === null ? undefined : due ? dayToIso(due) : null);
      router.back();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen back title={tr("Xe của tôi")} footer={<Button title={tr("Lưu")} onPress={submit} loading={busy} />}>
      <Field label={tr("Dòng xe")} value={model} onChangeText={setModel} placeholder={tr("Ví dụ: Mazda CX-5")} />
      <Field label={tr("Biển số")} value={plate} onChangeText={setPlate} autoCapitalize="characters" placeholder="43A-123.45" error={error} />
      <View style={{ gap: 6 }}>
        <Text style={{ fontFamily: font.semibold, fontSize: 15, color: color.text }}>{tr("Hộp số")}</Text>
        <View accessibilityRole="radiogroup" style={{ flexDirection: "row", gap: 8 }}>
          {(["auto", "manual"] as const).map((g) => (
            <Pressable key={g} accessibilityRole="radio" accessibilityState={{ checked: gearbox === g }} onPress={() => setGearbox(g)} style={{ flex: 1, minHeight: 48, borderRadius: 24, alignItems: "center", justifyContent: "center", backgroundColor: gearbox === g ? color.ink : color.field }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 17, color: gearbox === g ? color.paper : color.ink }}>{g === "auto" ? tr("Số tự động") : tr("Số sàn")}</Text>
            </Pressable>
          ))}
        </View>
      </View>
      <Field label={tr("Hạn đăng kiểm, GoAn nhắc trước 30 ngày")} value={due} onChangeText={(v) => setTypedDue(typeDay(v))} keyboardType="number-pad" placeholder={tr("ngày/tháng/năm")} error={dueError} />
      <View style={{ gap: 2, paddingTop: 12 }}>
        <Text accessibilityRole="header" style={type.title}>{tr("Liên hệ khẩn cấp")}</Text>
        <P muted>{tr("Nhận tin khi bạn bấm SOS")}</P>
      </View>
      <Field label={tr("Tên")} value={ename} onChangeText={setEname} />
      <Field label={tr("Số điện thoại")} keyboardType="phone-pad" value={ephone} onChangeText={setEphone} />
    </Screen>
  );
}
