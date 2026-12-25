/**
 * Bản đồ trên điện thoại — thay cho `react-native-maps` (Metro chuyển hướng import về file này).
 *
 * - App cài thật (APK / bản build riêng): MapLibre + nền bản đồ raster mở, KHÔNG cần khoá
 *   Google Maps, không phát sinh phí.
 * - Đang chạy trong Expo Go (thử nhanh trên iPhone/Android): Expo Go không có MapLibre, nên
 *   dùng lại react-native-maps gốc (Apple Maps trên iPhone, Google Maps của Expo Go trên Android).
 *
 * Chỉ cài đặt đúng phần app dùng: MapView (region / initialRegion, tắt kéo-zoom, showsUserLocation),
 * Marker (chấm màu hoặc view tuỳ chỉnh), Polyline (tự canh khung vừa tuyến), Circle (bán kính mét).
 */
import { Children, isValidElement, useEffect, useId, useMemo, useRef, type ReactElement, type ReactNode } from "react";
import { View, type StyleProp, type ViewStyle } from "react-native";
import Constants, { ExecutionEnvironment } from "expo-constants";
import { color, scheme } from "./theme";

type LatLng = { latitude: number; longitude: number };
interface Region extends LatLng { latitudeDelta: number; longitudeDelta: number }

const IN_EXPO_GO = Constants.executionEnvironment === ExecutionEnvironment.StoreClient;

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;
// Nạp trễ: chỉ require thư viện của nhánh đang dùng. MapLibre không có trong Expo Go — require
// nó ở đó là app đỏ màn hình ngay lúc mở.
const ORIGINAL: Any = IN_EXPO_GO ? require("react-native-maps") : null;
const ML: Any = IN_EXPO_GO ? null : require("@maplibre/maplibre-react-native");

const tileUrl = (dark: boolean) =>
  `https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_${dark ? "Dark" : "Light"}_Gray_Base/MapServer/tile/{z}/{y}/{x}`;
const baseStyle = (dark: boolean) => ({
  version: 8,
  sources: {
    base: {
      type: "raster",
      tiles: [tileUrl(dark)],
      tileSize: 256,
      maxzoom: 16,
      attribution: "© Esri, HERE, OpenStreetMap",
    },
  },
  layers: [
    { id: "paper", type: "background", paint: { "background-color": dark ? "#1A1C20" : "#EEF0F2" } },
    { id: "base", type: "raster", source: "base" },
  ],
});

const lngLat = (c: LatLng): [number, number] => [c.longitude, c.latitude];
const zoomFor = (delta: number) => Math.max(3, Math.min(17, Math.log2(360 / Math.max(delta, 0.0005))));

function lineBounds(children: ReactNode): [number, number, number, number] | null {
  let w = 180, s = 90, e = -180, n = -90, found = false;
  Children.forEach(children, (child) => {
    if (!isValidElement(child) || child.type !== Polyline) return;
    const coords = (child.props as { coordinates: LatLng[] }).coordinates ?? [];
    if (coords.length < 2) return;
    for (const c of coords) {
      w = Math.min(w, c.longitude); e = Math.max(e, c.longitude);
      s = Math.min(s, c.latitude); n = Math.max(n, c.latitude);
      found = true;
    }
  });
  return found ? [w, s, e, n] : null;
}

interface MapProps {
  style?: StyleProp<ViewStyle>;
  region?: Region;
  initialRegion?: Region;
  children?: ReactNode;
  showsUserLocation?: boolean;
  scrollEnabled?: boolean;
  zoomEnabled?: boolean;
  pointerEvents?: "auto" | "none" | "box-none" | "box-only";
  provider?: Any;
  customMapStyle?: Any;
  /** Thu phóng cho thấy đủ các điểm này, chỉ khi `fitKey` đổi — không giật lại lúc người dùng đang kéo. */
  fitTo?: LatLng[];
  fitKey?: string;
  onMapReady?: () => void;
}

const FIT_PAD = { top: 110, right: 52, bottom: 64, left: 52 };
function boundsOf(pts: LatLng[]): [number, number, number, number] | null {
  if (pts.length < 2) return null;
  const lat = pts.map((p) => p.latitude), lng = pts.map((p) => p.longitude);
  return [Math.min(...lng), Math.min(...lat), Math.max(...lng), Math.max(...lat)];
}

export default function MapView(props: MapProps) {
  if (IN_EXPO_GO) {
    return <ExpoGoMap {...props} />;
  }
  const r = props.region ?? props.initialRegion ?? { latitude: 16.0544, longitude: 108.2022, latitudeDelta: 0.04, longitudeDelta: 0.04 };
  const auto = props.fitKey === undefined ? lineBounds(props.children) : null;
  // Camera chỉ đổi khi thứ cần nhìn thật sự đổi. Dựng lại mỗi lần render thì bản đồ tự giật về
  // chỗ cũ trong lúc người dùng đang kéo xem.
  const cameraKey = props.fitKey ?? (auto ? auto.join() : `${r.latitude},${r.longitude}`);
  const camera = useMemo(() => {
    const fit = props.fitTo ? boundsOf(props.fitTo) : null;
    if (fit) return { bounds: fit, padding: FIT_PAD, duration: 500 };
    if (auto) return { bounds: auto, padding: { top: 48, right: 48, bottom: 48, left: 48 }, duration: 400 };
    return { center: lngLat(r), zoom: zoomFor(r.longitudeDelta), duration: props.region ? 300 : 0 };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cameraKey]);
  const interactive = props.scrollEnabled !== false;
  return (
    <View style={[{ backgroundColor: color.map, overflow: "hidden" }, props.style]} pointerEvents={props.pointerEvents}>
      <ML.Map
        style={{ flex: 1 }}
        mapStyle={baseStyle(scheme() === "dark")}
        dragPan={interactive}
        touchZoom={props.zoomEnabled !== false}
        doubleTapZoom={props.zoomEnabled !== false}
        doubleTapHoldZoom={props.zoomEnabled !== false}
        touchRotate={false}
        touchPitch={false}
        logo={false}
        compass={false}
        attributionPosition={{ bottom: 6, right: 6 }}
      >
        <ML.Camera {...camera} />
        {props.showsUserLocation ? <ML.NativeUserLocation /> : null}
        {props.children}
      </ML.Map>
    </View>
  );
}

/** Bản đồ gốc trong Expo Go: canh khung bằng lệnh fitToCoordinates. */
function ExpoGoMap({ fitTo, fitKey, ...props }: MapProps) {
  const Original = ORIGINAL.default;
  const ref = useRef<Any>(null);
  const fit = (animated: boolean) => {
    if (fitTo && fitTo.length > 1) ref.current?.fitToCoordinates(fitTo, { edgePadding: FIT_PAD, animated });
  };
  useEffect(() => {
    if (fitKey === undefined) return;
    const t = setTimeout(() => fit(true), 200);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fitKey]);
  return <Original ref={ref} userInterfaceStyle={scheme()} {...props} onMapReady={() => { fit(false); props.onMapReady?.(); }} />;
}

interface MarkerProps { coordinate: LatLng; title?: string; description?: string; pinColor?: string; children?: ReactNode }

export function Marker(props: MarkerProps) {
  if (IN_EXPO_GO) {
    const Original = ORIGINAL.Marker;
    return <Original userInterfaceStyle={scheme()} {...props} />;
  }
  const id = useId();
  const body: ReactElement = isValidElement(props.children) ? (props.children as ReactElement) : (
    <View style={{ width: 16, height: 16, borderRadius: 8, backgroundColor: props.pinColor ?? "#0B3663", borderWidth: 3, borderColor: "#FFFFFF" }} />
  );
  return (
    <ML.ViewAnnotation id={`m${id}`} lngLat={lngLat(props.coordinate)} title={props.title} snippet={props.description} anchor="center">
      {body}
    </ML.ViewAnnotation>
  );
}

export function Polyline(props: { coordinates: LatLng[]; strokeColor?: string; strokeWidth?: number }) {
  if (IN_EXPO_GO) {
    const Original = ORIGINAL.Polyline;
    return <Original userInterfaceStyle={scheme()} {...props} />;
  }
  const id = useId();
  if (props.coordinates.length < 2) return null;
  const data = { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: props.coordinates.map(lngLat) } };
  return (
    <ML.GeoJSONSource id={`l${id}`} data={data}>
      <ML.Layer
        id={`ll${id}`}
        type="line"
        layout={{ "line-cap": "round", "line-join": "round" }}
        paint={{ "line-color": props.strokeColor ?? "#1C8A44", "line-width": props.strokeWidth ?? 4 }}
      />
    </ML.GeoJSONSource>
  );
}

function circlePolygon(center: LatLng, radiusM: number, steps = 64) {
  const pts: [number, number][] = [];
  const dLat = radiusM / 111_320;
  const dLng = radiusM / (111_320 * Math.cos((center.latitude * Math.PI) / 180));
  for (let i = 0; i <= steps; i++) {
    const a = (i / steps) * 2 * Math.PI;
    pts.push([center.longitude + dLng * Math.cos(a), center.latitude + dLat * Math.sin(a)]);
  }
  return { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [pts] } };
}

export function Circle(props: { center: LatLng; radius: number; fillColor?: string; strokeColor?: string }) {
  if (IN_EXPO_GO) {
    const Original = ORIGINAL.Circle;
    return <Original userInterfaceStyle={scheme()} {...props} />;
  }
  const id = useId();
  const data = useMemo(() => circlePolygon(props.center, props.radius), [props.center.latitude, props.center.longitude, props.radius]);
  return (
    <ML.GeoJSONSource id={`c${id}`} data={data}>
      <ML.Layer id={`cf${id}`} type="fill" paint={{ "fill-color": props.fillColor ?? "rgba(39,162,67,0.12)" }} />
      <ML.Layer id={`cl${id}`} type="line" paint={{ "line-color": props.strokeColor ?? "rgba(27,138,62,0.5)", "line-width": 1 }} />
    </ML.GeoJSONSource>
  );
}

export const PROVIDER_GOOGLE = IN_EXPO_GO ? ORIGINAL.PROVIDER_GOOGLE : "google";
