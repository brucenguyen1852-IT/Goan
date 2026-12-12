import { Platform } from "react-native";

/** iOS dùng Apple Maps (chạy được cả trong Expo Go); Android dùng Google Maps với kiểu tối giản. */
export const MAP_PROVIDER: "google" | undefined = Platform.OS === "android" ? "google" : undefined;

/** Kiểu bản đồ Google tối giản: nền xám nhạt, đường trắng, ẩn POI để tuyến đường nổi bật. */
export const MAP_STYLE = [
  { elementType: "geometry", stylers: [{ color: "#f2f2f0" }] },
  { elementType: "labels.icon", stylers: [{ visibility: "off" }] },
  { elementType: "labels.text.fill", stylers: [{ color: "#8a8a8a" }] },
  { elementType: "labels.text.stroke", stylers: [{ color: "#f2f2f0" }] },
  { featureType: "poi", stylers: [{ visibility: "off" }] },
  { featureType: "poi.park", elementType: "geometry", stylers: [{ visibility: "on" }, { color: "#ddebd5" }] },
  { featureType: "road", elementType: "geometry", stylers: [{ color: "#ffffff" }] },
  { featureType: "road.arterial", elementType: "geometry.stroke", stylers: [{ color: "#dadad6" }] },
  { featureType: "road.highway", elementType: "geometry", stylers: [{ color: "#ffffff" }] },
  { featureType: "road.highway", elementType: "geometry.stroke", stylers: [{ color: "#d6d6d2" }] },
  { featureType: "transit", stylers: [{ visibility: "off" }] },
  { featureType: "water", elementType: "geometry", stylers: [{ color: "#c3d7e2" }] },
];
