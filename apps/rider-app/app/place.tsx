import { Redirect, useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { Alert, Pressable, View } from "react-native";
import { Button, Field, H1, Icon, Note, Row, Screen, Section, color, tap, tr } from "@goan/mobile";
import { DEFAULT_ICON, PLACE_ICONS, findPlace, useRider, type PlaceIcon, type PlaceKind } from "@/store";

export default function EditPlace() {
  const router = useRouter();
  const { k = "other", id } = useLocalSearchParams<{ k?: PlaceKind; id?: string }>();
  const { savePlace, removePlace, ...saved } = useRider();
  const place = findPlace(saved, k, id);
  const [name, setName] = useState(place?.name ?? "");
  const [icon, setIcon] = useState<PlaceIcon>(place?.icon ?? DEFAULT_ICON[k]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!place) return busy ? null : <Redirect href="/places" />;

  const leave = () => (router.canGoBack() ? router.back() : router.replace("/places"));
  async function run(job: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await job();
      leave();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }
  const askRemove = () => Alert.alert(tr("Xoá địa chỉ {0}?", place.name), undefined, [
    { text: tr("Giữ lại"), style: "cancel" },
    { text: tr("Xoá"), style: "destructive", onPress: () => void run(() => removePlace(k, place)) },
  ]);

  return (
    <Screen back footer={<Button title={tr("Lưu")} loading={busy} disabled={k === "other" && !name.trim()} onPress={() => run(() => savePlace(k, { ...place, icon }, k === "other" ? name.trim() : undefined))} />}>
      <H1>{k === "home" ? tr("Địa chỉ nhà") : k === "work" ? tr("Địa chỉ công ty") : tr("Sửa địa chỉ")}</H1>
      {error ? <Note tone="danger">{error}</Note> : null}
      {k === "other" ? <Field label={tr("Tên gọi")} placeholder={tr("Ví dụ: Nhà ba mẹ")} value={name} onChangeText={setName} maxLength={60} /> : null}
      <Section>
        <Row icon={<Icon name="map-pin" size={24} />} title={tr("Đổi vị trí")} subtitle={place.address} right={<Icon name="chevron-right" size={18} color={color.muted} />} last
          onPress={() => router.push({ pathname: "/search", params: { k, ...(place.id ? { id: place.id } : {}) } })} />
      </Section>
      <Section title={tr("Biểu tượng")}>
        <View accessibilityRole="radiogroup" style={{ flexDirection: "row", flexWrap: "wrap", paddingVertical: 8 }}>
          {Object.entries(PLACE_ICONS).map(([key, label]) => {
            const on = key === icon;
            return (
              <View key={key} style={{ width: "20%", alignItems: "center", paddingVertical: 5 }}>
                <Pressable accessibilityRole="radio" accessibilityLabel={tr(label)} accessibilityState={{ checked: on }} aria-checked={on} onPress={() => { tap(); setIcon(key as PlaceIcon); }}
                  style={{ width: 52, height: 52, borderRadius: 16, alignItems: "center", justifyContent: "center", borderWidth: 2, borderColor: on ? color.primary : "transparent", backgroundColor: color.canvas }}>
                  <Icon name={key as PlaceIcon} size={24} />
                </Pressable>
              </View>
            );
          })}
        </View>
      </Section>
      <Button title={tr("Xoá địa chỉ")} variant="danger" onPress={askRemove} disabled={busy} />
    </Screen>
  );
}
