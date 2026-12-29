import { useFocusEffect, useRouter } from "expo-router";
import { useCallback } from "react";
import { Button, H1, Icon, Row, Screen, Section, color, tr } from "@goan/mobile";
import { DEFAULT_ICON, useRider, type Place, type PlaceKind } from "@/store";

export default function Places() {
  const router = useRouter();
  const { home, work, favorites, syncPlaces } = useRider();
  useFocusEffect(useCallback(() => { void syncPlaces(); }, [syncPlaces]));

  const line = (k: PlaceKind, name: string, p: Place | null, last: boolean) => (
    <Row key={p?.id ?? k} icon={<Icon name={p?.icon ?? DEFAULT_ICON[k]} size={24} />} title={name} subtitle={p?.address ?? tr("Chạm để thêm")} last={last}
      right={<Icon name="chevron-right" size={18} color={color.muted} />}
      onPress={() => router.push({ pathname: p ? "/place" : "/search", params: { k, ...(p?.id ? { id: p.id } : {}) } })} />
  );
  return (
    <Screen back footer={<Button title={tr("Thêm địa chỉ")} onPress={() => router.push({ pathname: "/search", params: { k: "other" } })} />}>
      <H1>{tr("Địa chỉ đã lưu")}</H1>
      <Section>{line("home", tr("Nhà"), home, false)}{line("work", tr("Công ty"), work, true)}</Section>
      {favorites.length ? <Section title={tr("Nơi hay đến")}>{favorites.map((p, i) => line("other", p.name, p, i === favorites.length - 1))}</Section> : null}
    </Screen>
  );
}
