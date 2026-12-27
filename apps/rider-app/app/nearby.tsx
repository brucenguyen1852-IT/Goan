import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Button, CITY_CENTER, color, DriversMap, font, Icon, MapButton, tr, type, type DriversAround } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

const EVERY_MS = 10_000;
const PANEL = 250;

/** Bản đồ tài xế đang online quanh điểm đón, tự cập nhật khi màn đang mở. */
export default function Nearby() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { pickup, setDraft } = useRider();
  const center = { lat: pickup?.lat ?? CITY_CENTER.lat, lng: pickup?.lng ?? CITY_CENTER.lng };
  const [data, setData] = useState<DriversAround | null>(null);
  const [failed, setFailed] = useState(false);
  const [nonce, setNonce] = useState(0);

  useFocusEffect(useCallback(() => {
    let alive = true;
    const load = () => api.get<DriversAround>(`/matching/around?lat=${center.lat}&lng=${center.lng}`)
      .then((r) => { if (alive) { setData(r); setFailed(false); } })
      .catch(() => { if (alive) setFailed(true); });
    load();
    const t = setInterval(load, EVERY_MS);
    return () => { alive = false; clearInterval(t); };
  }, [center.lat, center.lng]));

  // Mất mạng thì bỏ các ghim cũ: tài xế trên bản đồ có thể đã đi rồi.
  const shown = failed ? null : data;
  const km = data?.radius_km ?? 3;
  const title = shown ? (shown.count ? tr("{0} tài xế đang online trong {1} km", shown.count, km) : tr("Chưa có ai online trong {0} km", km)) : tr("Tài xế quanh đây");
  const note = failed ? tr("Không tải được bản đồ tài xế. App đang thử lại.") : !shown ? tr("Đang tìm tài xế quanh đây…") : shown.count ? tr("Vị trí trên bản đồ là gần đúng.") : tr("Bạn vẫn đặt được, GoAn sẽ tìm tài xế ở xa hơn.");

  return (
    <View style={{ flex: 1, backgroundColor: color.map }}>
      <DriversMap center={center} radiusKm={km} spots={shown?.spots ?? []} bottom={PANEL + insets.bottom} nonce={nonce} />
      <MapButton icon="arrow-left" label={tr("Quay lại")} onPress={() => (router.canGoBack() ? router.back() : router.replace("/(tabs)"))} style={{ top: insets.top + 10, left: 16 }} />
      <View style={{ position: "absolute", left: 0, right: 0, bottom: 0 }}>
        <MapButton icon="crosshair" label={tr("Về điểm đón")} onPress={() => setNonce((n) => n + 1)} style={{ right: 16, top: -58 }} />
        <View style={{ borderTopLeftRadius: 26, borderTopRightRadius: 26, backgroundColor: color.paper, padding: 20, paddingBottom: Math.max(insets.bottom, 20), gap: 14 }}>
          <View accessibilityLiveRegion="polite" style={{ gap: 3 }}>
            <Text accessibilityRole="header" style={type.title}>{title}</Text>
            <Text style={type.caption}>{note}</Text>
          </View>
          <Pressable accessibilityRole="button" onPress={() => router.push({ pathname: "/search", params: { k: "pickup" } })} style={{ minHeight: 44, flexDirection: "row", alignItems: "center", gap: 10 }}>
            <Icon name="map-pin" size={20} />
            <Text numberOfLines={1} style={[type.caption, { flex: 1, fontSize: 14 }]}>{tr("Đón tại")} <Text style={{ fontFamily: font.semibold, color: color.text }}>{pickup ? (pickup.name === tr("Vị trí hiện tại") ? pickup.address : pickup.name) : tr("Chọn điểm đón")}</Text></Text>
            <Text style={{ fontFamily: font.semibold, fontSize: 14, color: color.primaryDeep }}>{tr("Đổi")}</Text>
          </Pressable>
          <Button title={tr("Đặt tài xế")} onPress={() => { setDraft({ scheduledAt: null, forOther: false, again: null }); router.push("/search"); }} />
        </View>
      </View>
    </View>
  );
}
