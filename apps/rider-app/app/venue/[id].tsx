import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Image, ScrollView, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Button, Icon, MapButton, Note, color, formatKm, haversineKm, tr, type, type HotVenue } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";
import { useVenuePhoto } from "@/venues";

export default function Venue() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const pickup = useRider((s) => s.pickup);
  const setDraft = useRider((s) => s.setDraft);
  const [v, setV] = useState<HotVenue | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.get<HotVenue[]>("/places/hot").then((l) => {
      const found = l.find((x) => x.id === id);
      if (found) setV(found);
      else setError(tr("Quán này không còn trong danh sách."));
    }).catch((e: Error) => setError(e.message));
  }, [id]);
  const { photo, broken } = useVenuePhoto(v);

  return (
    <View style={{ flex: 1, backgroundColor: color.paper }}>
      <ScrollView contentContainerStyle={{ paddingBottom: 20 }}>
        <View style={{ height: 300 + insets.top, backgroundColor: color.field, alignItems: "center", justifyContent: "center" }}>
          {photo ? <Image source={{ uri: photo.url }} onError={broken} resizeMode="cover" style={{ position: "absolute", top: 0, right: 0, bottom: 0, left: 0 }} /> : <Icon name="food" size={64} color={color.muted} />}
        </View>
        {photo?.credit ? <Text style={[type.caption, { fontSize: 12, paddingHorizontal: 20, paddingTop: 6, textAlign: "right" }]}>{tr("Ảnh: {0}, Google Maps", photo.credit)}</Text> : null}
        {error ? <View style={{ padding: 20 }}><Note tone="danger">{error}</Note></View> : null}
        {v ? (
          <View style={{ paddingHorizontal: 20, paddingTop: 16, gap: 16 }}>
            <View style={{ gap: 4 }}>
              <Text accessibilityRole="header" style={type.display}>{v.name}</Text>
              {v.sponsored ? <Text style={type.caption}>{tr("Quảng cáo")}</Text> : null}
            </View>
            {v.dishes ? <Line icon="food" text={v.dishes} /> : null}
            <Line icon="map-pin" text={v.address} right={pickup ? formatKm(haversineKm(pickup, v)) : null} />
          </View>
        ) : null}
      </ScrollView>
      <MapButton icon="arrow-left" label={tr("Quay lại")} onPress={() => (router.canGoBack() ? router.back() : router.replace("/(tabs)"))} style={{ top: insets.top + 10, left: 16 }} />
      {v ? (
        <View style={{ paddingHorizontal: 16, paddingTop: 10, paddingBottom: Math.max(insets.bottom, 16), gap: 10, borderTopWidth: 1, borderTopColor: color.line }}>
          <Button title={tr("Đón tôi tại quán")} onPress={() => router.push({ pathname: "/pick-point", params: { k: "pickup", go: "1", lat: String(v.lat), lng: String(v.lng), name: v.name, address: v.address, level: "near" } })} />
          <Button variant="secondary" title={tr("Đi tới quán")} onPress={() => { setDraft({ dropoff: { lat: v.lat, lng: v.lng, name: v.name, address: v.address }, scheduledAt: null, forOther: false, again: null }); router.push("/quote"); }} />
        </View>
      ) : null}
    </View>
  );
}

function Line({ icon, text, right }: { icon: "food" | "map-pin"; text: string; right?: string | null }) {
  return (
    <View style={{ flexDirection: "row", gap: 12 }}>
      <Icon name={icon} size={22} />
      <Text style={[type.body, { flex: 1 }]}>{text}</Text>
      {right ? <Text style={type.bodyStrong}>{right}</Text> : null}
    </View>
  );
}
