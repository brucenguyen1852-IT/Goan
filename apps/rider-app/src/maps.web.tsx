import { tr } from "@goan/mobile";
/**
 * Bản thay react-native-maps khi chạy trên trình duyệt: nhúng bản đồ OpenStreetMap theo vùng
 * đang xem. Marker/Polyline/Circle không vẽ được lên iframe nên bỏ qua trên web — đủ để thử
 * luồng nghiệp vụ; bản đồ đầy đủ chạy trên iOS/Android.
 */
import { createElement, type ReactNode } from "react";
import { View, type StyleProp, type ViewStyle } from "react-native";

interface Region { latitude: number; longitude: number; latitudeDelta: number; longitudeDelta: number }

export default function MapView(props: { style?: StyleProp<ViewStyle>; region?: Region; initialRegion?: Region; children?: ReactNode }) {
  const r = props.region ?? props.initialRegion ?? { latitude: 10.7769, longitude: 106.7009, latitudeDelta: 0.04, longitudeDelta: 0.04 };
  const dLat = Math.max(r.latitudeDelta, 0.01) / 2;
  const dLng = Math.max(r.longitudeDelta, 0.01) / 2;
  const bbox = [r.longitude - dLng, r.latitude - dLat, r.longitude + dLng, r.latitude + dLat].join(",");
  const src = `https://www.openstreetmap.org/export/embed.html?bbox=${bbox}&layer=mapnik&marker=${r.latitude},${r.longitude}`;
  return (
    <View style={[{ backgroundColor: "#EEEEEE", overflow: "hidden" }, props.style]}>
      {createElement("iframe", { src, title: tr("Bản đồ"), style: { border: 0, width: "100%", height: "100%", filter: "grayscale(1) contrast(0.95)" } })}
    </View>
  );
}

export const Marker = (_: { children?: ReactNode } & Record<string, unknown>) => null;
export const Polyline = (_: Record<string, unknown>) => null;
export const Circle = (_: Record<string, unknown>) => null;
export const PROVIDER_GOOGLE = "google";
