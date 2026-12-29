import { Children, isValidElement, useEffect, useId, useMemo, useRef, useState, type ReactElement, type ReactNode } from "react";
import { Platform, View, type StyleProp, type ViewStyle } from "react-native";
import Constants, { ExecutionEnvironment } from "expo-constants";
import { goanMapStyle } from "./mapBase";
import { color, scheme } from "./theme";

type LatLng = { latitude: number; longitude: number };
interface Region extends LatLng { latitudeDelta: number; longitudeDelta: number }

function builtAs(): number {
  try {
    return Number(require("expo-application").nativeBuildVersion);
  } catch {
    return 0;
  }
}

const FIRST_GOOGLE_BUILD = 10;
const GOOGLE_BUILT_IN = Platform.OS === "android" && Constants.expoConfig?.extra?.googleMaps === true && builtAs() >= FIRST_GOOGLE_BUILD;
const GOOGLE_OR_APPLE = Constants.executionEnvironment === ExecutionEnvironment.StoreClient || GOOGLE_BUILT_IN;

type Any = any;
const ORIGINAL: Any = GOOGLE_OR_APPLE ? require("react-native-maps") : null;
const ML: Any = GOOGLE_OR_APPLE ? null : require("@maplibre/maplibre-react-native");

const lngLat = (c: LatLng): [number, number] => [c.longitude, c.latitude];
const zoomFor = (delta: number) => Math.max(3, Math.min(18.5, Math.log2(360 / Math.max(delta, 0.0005))));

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
  fitTo?: LatLng[];
  fitKey?: string;
  fitPad?: Pad;
  onMapReady?: () => void;
  onUserPan?: () => void;
  onCenterChange?: (c: LatLng) => void;
}
interface Pad { top: number; right: number; bottom: number; left: number }

const MIN_SPAN = 0.0035;
const FIT_PAD: Pad = { top: 110, right: 52, bottom: 64, left: 52 };
function boundsOf(pts: LatLng[]): [number, number, number, number] | null {
  if (pts.length < 2) return null;
  const lat = pts.map((p) => p.latitude), lng = pts.map((p) => p.longitude);
  let [w, s, e, n] = [Math.min(...lng), Math.min(...lat), Math.max(...lng), Math.max(...lat)];
  const grow = (MIN_SPAN - Math.max(e - w, n - s)) / 2;
  if (grow > 0) { w -= grow; e += grow; s -= grow; n += grow; }
  return [w, s, e, n];
}

export default function MapView(props: MapProps) {
  if (GOOGLE_OR_APPLE) {
    return <NativeMap {...props} />;
  }
  const r = props.region ?? props.initialRegion ?? { latitude: 16.0544, longitude: 108.2022, latitudeDelta: 0.04, longitudeDelta: 0.04 };
  const auto = props.fitKey === undefined ? lineBounds(props.children) : null;
  const cameraKey = props.fitKey ?? (auto ? auto.join() : `${r.latitude},${r.longitude}`);
  const camera = useMemo(() => {
    const fit = props.fitTo ? boundsOf(props.fitTo) : null;
    if (fit) return { bounds: fit, padding: props.fitPad ?? FIT_PAD, duration: 500 };
    if (auto) return { bounds: auto, padding: { top: 48, right: 48, bottom: 48, left: 48 }, duration: 400 };
    return { center: lngLat(r), zoom: zoomFor(r.longitudeDelta), duration: props.region ? 300 : 0 };
  }, [cameraKey]);
  const mapStyle = useMemo(() => goanMapStyle(scheme() === "dark"), [scheme()]);
  const interactive = props.scrollEnabled !== false;
  return (
    <View style={[{ backgroundColor: color.map, overflow: "hidden" }, props.style]} pointerEvents={props.pointerEvents}>
      <ML.Map
        style={{ flex: 1 }}
        mapStyle={mapStyle}
        dragPan={interactive}
        touchZoom={props.zoomEnabled !== false}
        doubleTapZoom={props.zoomEnabled !== false}
        doubleTapHoldZoom={props.zoomEnabled !== false}
        touchRotate={false}
        touchPitch={false}
        logo={false}
        compass={false}
        attributionPosition={{ bottom: 6, left: 6 }}
        onDidFinishLoadingMap={props.onMapReady}
        onRegionWillChange={(e: Any) => { if (e.nativeEvent.userInteraction) props.onUserPan?.(); }}
        onRegionDidChange={(e: Any) => { const [longitude, latitude] = e.nativeEvent.center; props.onCenterChange?.({ latitude, longitude }); }}
      >
        <ML.Camera {...camera} />
        {props.showsUserLocation ? <ML.NativeUserLocation /> : null}
        {props.children}
      </ML.Map>
    </View>
  );
}

function NativeMap({ fitTo, fitKey, fitPad, onUserPan, onCenterChange, ...props }: MapProps) {
  const Original = ORIGINAL.default;
  const ref = useRef<Any>(null);
  const fit = (animated: boolean) => {
    const b = fitTo ? boundsOf(fitTo) : null;
    if (b) ref.current?.fitToCoordinates([{ latitude: b[1], longitude: b[0] }, { latitude: b[3], longitude: b[2] }], { edgePadding: fitPad ?? FIT_PAD, animated });
  };
  useEffect(() => {
    if (fitKey === undefined) return;
    const t = setTimeout(() => fit(true), 200);
    return () => clearTimeout(t);
  }, [fitKey]);
  return <Original ref={ref} userInterfaceStyle={scheme()} {...props} showsMyLocationButton={false} toolbarEnabled={false} rotateEnabled={false} pitchEnabled={false}
    onPanDrag={onUserPan} onRegionChangeComplete={onCenterChange ? (r: Region) => onCenterChange({ latitude: r.latitude, longitude: r.longitude }) : undefined} onMapReady={() => { fit(false); props.onMapReady?.(); }} />;
}

interface MarkerProps {
  coordinate: LatLng; title?: string; description?: string; pinColor?: string; children?: ReactNode;
  anchor?: "center" | "bottom"; size?: { width: number; height: number };
  live?: boolean; zIndex?: number;
}

export function Marker(props: MarkerProps) {
  return GOOGLE_OR_APPLE ? <NativeMarker {...props} /> : <LibreMarker {...props} />;
}

function NativeMarker({ anchor = "center", size, live, children, ...rest }: MarkerProps) {
  const Original = ORIGINAL.Marker;
  const [fresh, setFresh] = useState(true);
  useEffect(() => { const t = setTimeout(() => setFresh(false), 1200); return () => clearTimeout(t); }, []);
  if (!children) return <Original {...rest} />;
  const bottom = anchor === "bottom";
  return (
    <Original {...rest} tracksViewChanges={live || fresh} anchor={{ x: 0.5, y: bottom ? 1 : 0.5 }} centerOffset={{ x: 0, y: bottom ? -(size?.height ?? 0) / 2 : 0 }}>
      {children}
    </Original>
  );
}

function LibreMarker(props: MarkerProps) {
  const id = useId();
  const body: ReactElement = isValidElement(props.children) ? (props.children as ReactElement) : (
    <View style={{ width: 16, height: 16, borderRadius: 8, backgroundColor: props.pinColor ?? "#1770B6", borderWidth: 3, borderColor: "#FFFFFF" }} />
  );
  return (
    <ML.Marker id={`m${id}`} lngLat={lngLat(props.coordinate)} anchor={props.anchor ?? "center"} style={{ zIndex: props.zIndex ?? 0 }}>
      {body}
    </ML.Marker>
  );
}

interface LineProps { coordinates: LatLng[]; strokeColor?: string; strokeWidth?: number; dash?: [number, number] }

export function Polyline(props: LineProps) {
  if (props.coordinates.length < 2) return null;
  return GOOGLE_OR_APPLE ? <ORIGINAL.Polyline lineCap={props.dash ? "butt" : "round"} lineJoin="round" lineDashPattern={props.dash} {...props} /> : <LibreLine {...props} />;
}

function LibreLine(props: LineProps) {
  const id = useId();
  const data = useMemo(() => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: props.coordinates.map(lngLat) } }), [props.coordinates]);
  return (
    <ML.GeoJSONSource id={`l${id}`} data={data}>
      <ML.Layer
        id={`ll${id}`}
        type="line"
        layout={{ "line-cap": props.dash ? "butt" : "round", "line-join": "round" }}
        paint={{ "line-color": props.strokeColor ?? "#F87121", "line-width": props.strokeWidth ?? 4, ...(props.dash ? { "line-dasharray": props.dash.map((d) => d / (props.strokeWidth ?? 4)) } : null) }}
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
  return GOOGLE_OR_APPLE ? <ORIGINAL.Circle strokeWidth={1} {...props} /> : <LibreCircle {...props} />;
}

function LibreCircle(props: { center: LatLng; radius: number; fillColor?: string; strokeColor?: string }) {
  const id = useId();
  const data = useMemo(() => circlePolygon(props.center, props.radius), [props.center.latitude, props.center.longitude, props.radius]);
  return (
    <ML.GeoJSONSource id={`c${id}`} data={data}>
      <ML.Layer id={`cf${id}`} type="fill" paint={{ "fill-color": props.fillColor ?? "rgba(23,112,182,0.12)" }} />
      <ML.Layer id={`cl${id}`} type="line" paint={{ "line-color": props.strokeColor ?? "rgba(23,112,182,0.5)", "line-width": 1 }} />
    </ML.GeoJSONSource>
  );
}

export const PROVIDER_GOOGLE = GOOGLE_OR_APPLE ? ORIGINAL.PROVIDER_GOOGLE : "google";
