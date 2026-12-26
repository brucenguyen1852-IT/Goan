import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Alert, Pressable } from "react-native";
import { Button, H1, Icon, Note, Row, Screen, Section, color, tr, type IconName } from "@goan/mobile";
import { useRider, type Place } from "@/store";

export default function Places() {
  const router = useRouter();
  const { home, work, favorites, syncPlaces, clearPlace, removeFavorite } = useRider();
  const [error, setError] = useState<string | null>(null);
  useFocusEffect(useCallback(() => { void syncPlaces(); }, [syncPlaces]));

  const edit = (k: "home" | "work" | "other") => router.push({ pathname: "/search", params: { k } });
  const askRemove = (name: string, job: () => Promise<void>) => Alert.alert(tr("Xoá địa chỉ {0}?", name), undefined, [
    { text: tr("Giữ lại"), style: "cancel" },
    { text: tr("Xoá"), style: "destructive", onPress: () => { setError(null); job().catch((e: Error) => setError(e.message)); } },
  ]);
  const bin = (name: string, job: () => Promise<void>) => (
    <Pressable accessibilityRole="button" accessibilityLabel={tr("Xoá địa chỉ {0}", name)} hitSlop={12} onPress={() => askRemove(name, job)}><Icon name="x" size={18} mono color={color.muted} /></Pressable>
  );
  const fixed = (k: "home" | "work", icon: IconName, name: string, p: Place | null, last?: boolean) => (
    <Row icon={<Icon name={icon} size={26} />} title={name} subtitle={p?.address ?? tr("Chạm để thêm")} onPress={() => edit(k)} last={last} right={p ? bin(name, () => clearPlace(k)) : <Icon name="chevron-right" size={18} color={color.muted} />} />
  );
  return (
    <Screen back footer={<Button title={tr("Thêm địa chỉ")} onPress={() => edit("other")} />}>
      <H1>{tr("Địa chỉ đã lưu")}</H1>
      {error ? <Note tone="danger">{error}</Note> : null}
      <Section>{fixed("home", "home", tr("Nhà"), home)}{fixed("work", "briefcase", tr("Công ty"), work, true)}</Section>
      {favorites.length ? (
        <Section title={tr("Nơi hay đến")}>
          {favorites.map((p, i) => <Row key={p.id ?? p.address} icon={<Icon name="heart" size={26} />} title={p.name} subtitle={p.address} last={i === favorites.length - 1} right={bin(p.name, () => removeFavorite(p))} />)}
        </Section>
      ) : null}
    </Screen>
  );
}
