import { Feather } from "@expo/vector-icons";
import * as Location from "expo-location";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Pressable, Text, View } from "react-native";
import MapView, { Marker } from "react-native-maps";
import { SafeAreaView } from "react-native-safe-area-context";
import { MAP_PROVIDER, MAP_STYLE, Note, Plate, Row, color, font, type, type Trip } from "@goan/mobile";
import { api } from "@/api";
import { useRider, type Place } from "@/store";

const ACTIVE: Trip["status"][] = ["requested", "matching", "matched", "driver_arriving", "qr_verified", "in_progress"];
const FALLBACK: Place = { lat: 10.774, lng: 106.7038, name: "Vị trí hiện tại", address: "Quận 1, TP.HCM" };

export default function Home() {
  const router = useRouter();
  const { pickup, home, recent, vehicle, setDraft } = useRider();
  const [active, setActive] = useState<Trip | null>(null);
  const [unrated, setUnrated] = useState<Trip | null>(null);

  useEffect(() => {
    (async () => {
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.status !== "granted") return setDraft({ pickup: pickup ?? FALLBACK });
      const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
      const [addr] = await Location.reverseGeocodeAsync(pos.coords).catch(() => []);
      setDraft({
        pickup: {
          lat: pos.coords.latitude,
          lng: pos.coords.longitude,
          name: "Vị trí hiện tại",
          address: addr ? [addr.streetNumber, addr.street, addr.district].filter(Boolean).join(" ") : "Vị trí của bạn",
        },
      });
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useFocusEffect(
    useCallback(() => {
      api.get<Trip[]>("/trips").then((trips) => {
        setActive(trips.find((t) => ACTIVE.includes(t.status)) ?? null);
        setUnrated(trips.find((t) => t.status === "completed") ?? null);
      }).catch(() => undefined);
    }, []),
  );

  const here = pickup ?? FALLBACK;
  const suggestions = [home, ...recent].filter((p): p is Place => !!p).slice(0, 3);

  function choose(p: Place) {
    setDraft({ dropoff: p });
    router.push("/quote");
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.paper }} edges={["top"]}>
      <View style={{ paddingHorizontal: 20, paddingTop: 6, gap: 16, flex: 1 }}>
        <Text accessibilityRole="header" style={{ fontFamily: font.bold, fontSize: 30, letterSpacing: -0.8 }}>GoAn</Text>
        {active ? (
          <Pressable accessibilityRole="button" onPress={() => router.push(`/trip/${active.id}`)}>
            <Note tone="warning">Bạn đang có một chuyến chưa kết thúc. Chạm để mở lại.</Note>
          </Pressable>
        ) : null}
        {unrated ? (
          <Pressable accessibilityRole="button" onPress={() => router.push(`/trip/${unrated.id}`)}>
            <Note>Chuyến vừa rồi đã xong. Chạm để đánh giá tài xế.</Note>
          </Pressable>
        ) : null}
        <Pressable accessibilityRole="search" accessibilityLabel="Về đâu?" onPress={() => router.push("/search")} style={{ minHeight: 56, borderRadius: 28, backgroundColor: color.field, flexDirection: "row", alignItems: "center", gap: 12, paddingLeft: 18, paddingRight: 8 }}>
          <Feather name="map-pin" size={22} />
          <Text style={{ flex: 1, fontFamily: font.semibold, fontSize: 20, letterSpacing: -0.3 }}>Về đâu?</Text>
          <View style={{ backgroundColor: color.paper, borderRadius: 20, paddingHorizontal: 14, minHeight: 40, flexDirection: "row", alignItems: "center", gap: 6 }}>
            <Feather name="clock" size={15} />
            <Text style={{ fontFamily: font.semibold, fontSize: 15 }}>Ngay bây giờ</Text>
          </View>
        </Pressable>
        <View>
          {suggestions.map((p, i) => (
            <Row key={p.address} title={p === home ? "Nhà" : p.name} subtitle={p.address} icon={<Feather name={p === home ? "home" : "clock"} size={20} />} onPress={() => choose(p)} last={i === suggestions.length - 1} />
          ))}
        </View>
        <View style={{ height: 160, borderRadius: 12, overflow: "hidden" }}>
          <MapView provider={MAP_PROVIDER} customMapStyle={MAP_STYLE} style={{ flex: 1 }} region={{ latitude: here.lat, longitude: here.lng, latitudeDelta: 0.02, longitudeDelta: 0.02 }} scrollEnabled={false} zoomEnabled={false} pointerEvents="none">
            <Marker coordinate={{ latitude: here.lat, longitude: here.lng }} pinColor={color.ink} />
          </MapView>
        </View>
        <Row title="Đang ở quán đối tác?" subtitle="Quét mã QR trên bàn để đặt tài xế đón tại quán" icon={<Feather name="maximize" size={20} />} onPress={() => router.push("/scan/partner")} />
        <Row
          title={vehicle ? vehicle.model : "Thêm xe của bạn"}
          subtitle={vehicle ? (vehicle.gearbox === "auto" ? "Số tự động" : "Số sàn") : "Tài xế cần biết xe để tìm và lái đúng xe"}
          icon={<Feather name="truck" size={20} />}
          right={vehicle ? <Plate value={vehicle.plate} /> : null}
          onPress={() => router.push("/vehicle")}
          last
        />
        <Text style={[type.caption, { marginTop: "auto", marginBottom: 8 }]}>Điểm đón: {here.address}</Text>
      </View>
    </SafeAreaView>
  );
}
