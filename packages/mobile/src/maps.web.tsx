/**
 * Bản thay react-native-maps khi chạy trên trình duyệt, dùng Leaflet + nền bản đồ CARTO
 * Positron (xám nhạt, hợp giao diện đen trắng). Hỗ trợ đúng phần app dùng: MapView (region /
 * initialRegion), Marker (có thể vẽ con tuỳ chỉnh → chấm đen), Polyline, Circle.
 * Leaflet nạp một lần từ unpkg khi bản đồ đầu tiên xuất hiện.
 */
import { createContext, createElement, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { View, type StyleProp, type ViewStyle } from "react-native";

type LatLng = { latitude: number; longitude: number };
interface Region extends LatLng { latitudeDelta: number; longitudeDelta: number }
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type L = any;

let leaflet: Promise<L> | null = null;
function loadLeaflet(): Promise<L> {
  const w = window as unknown as { L?: L };
  if (w.L) return Promise.resolve(w.L);
  leaflet = leaflet ?? new Promise((resolve, reject) => {
    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
    document.head.appendChild(css);
    const js = document.createElement("script");
    js.src = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js";
    js.onload = () => resolve((window as unknown as { L: L }).L);
    js.onerror = reject;
    document.head.appendChild(js);
  });
  return leaflet;
}

const Ctx = createContext<{ L: L; map: L; fit?: boolean } | null>(null);
const ll = (c: LatLng) => [c.latitude, c.longitude] as [number, number];

export default function MapView(props: { style?: StyleProp<ViewStyle>; region?: Region; initialRegion?: Region; children?: ReactNode; showsUserLocation?: boolean; fitTo?: LatLng[]; fitKey?: string; fitPad?: { top: number; right: number; bottom: number; left: number }; onUserPan?: () => void; onCenterChange?: (c: LatLng) => void }) {
  const el = useRef<HTMLDivElement | null>(null);
  const [ctx, setCtx] = useState<{ L: L; map: L } | null>(null);
  const cb = useRef(props);
  cb.current = props;
  const r = props.region ?? props.initialRegion ?? { latitude: 16.0544, longitude: 108.2022, latitudeDelta: 0.04, longitudeDelta: 0.04 };
  useEffect(() => {
    let map: L;
    let dead = false;
    loadLeaflet().then((Lf) => {
      if (dead || !el.current) return;
      map = Lf.map(el.current, { zoomControl: false, attributionControl: true });
      Lf.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", { attribution: "© Esri, HERE, OpenStreetMap", maxZoom: 16 }).addTo(map);
      map.fitBounds([[r.latitude - r.latitudeDelta / 2, r.longitude - r.longitudeDelta / 2], [r.latitude + r.latitudeDelta / 2, r.longitude + r.longitudeDelta / 2]]);
      map.on("dragstart", () => cb.current.onUserPan?.());
      map.on("moveend", () => { const c = map.getCenter(); cb.current.onCenterChange?.({ latitude: c.lat, longitude: c.lng }); });
      setCtx({ L: Lf, map });
    });
    return () => {
      dead = true;
      map?.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    if (ctx && props.region) ctx.map.setView([props.region.latitude, props.region.longitude], ctx.map.getZoom());
  }, [ctx, props.region?.latitude, props.region?.longitude]);
  useEffect(() => {
    if (ctx && props.fitTo && props.fitTo.length > 1) ctx.map.fitBounds(props.fitTo.map(ll), { paddingTopLeft: [props.fitPad?.left ?? 52, props.fitPad?.top ?? 110], paddingBottomRight: [props.fitPad?.right ?? 52, props.fitPad?.bottom ?? 64], maxZoom: 17 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ctx, props.fitKey]);
  return (
    <View style={[{ backgroundColor: "#F2F2F0", overflow: "hidden" }, props.style]}>
      {createElement("div", { ref: el, style: { position: "absolute", inset: 0 } })}
      {ctx ? <Ctx.Provider value={{ ...ctx, fit: props.fitKey !== undefined }}>{props.children}</Ctx.Provider> : null}
    </View>
  );
}

/** Marker: vẽ đúng hình con truyền vào (ghim, xe); không có con thì là chấm tròn. */
export function Marker(props: { coordinate: LatLng; title?: string; children?: ReactNode; pinColor?: string; anchor?: "center" | "bottom"; zIndex?: number }) {
  const c = useContext(Ctx);
  const ref = useRef<L>(null);
  const [host, setHost] = useState<HTMLElement | null>(null);
  useEffect(() => {
    if (!c) return;
    if (props.children) {
      const el = document.createElement("div");
      el.style.cssText = `position:absolute;transform:translate(-50%,${props.anchor === "bottom" ? "-100%" : "-50%"})`;
      ref.current = c.L.marker(ll(props.coordinate), { icon: c.L.divIcon({ html: el, className: "", iconSize: [0, 0] }), zIndexOffset: (props.zIndex ?? 0) * 1000, keyboard: false }).addTo(c.map);
      setHost(el);
    } else {
      ref.current = c.L.circleMarker(ll(props.coordinate), { radius: 7, color: "#fff", weight: 3, fillColor: props.pinColor ?? "#0D4F4F", fillOpacity: 1 }).addTo(c.map);
    }
    if (props.title) ref.current.bindTooltip(props.title);
    return () => ref.current?.remove();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [c?.map]);
  useEffect(() => {
    ref.current?.setLatLng(ll(props.coordinate));
  }, [props.coordinate.latitude, props.coordinate.longitude]);
  return host ? createPortal(props.children, host) : null;
}

export function Polyline(props: { coordinates: LatLng[]; strokeColor?: string; strokeWidth?: number; dash?: [number, number] }) {
  const c = useContext(Ctx);
  useEffect(() => {
    if (!c || props.coordinates.length < 2) return;
    const line = c.L.polyline(props.coordinates.map(ll), { color: props.strokeColor ?? "#F97316", weight: props.strokeWidth ?? 4, ...(props.dash ? { dashArray: props.dash.join(" "), lineCap: "butt" } : null) }).addTo(c.map);
    if (!c.fit) c.map.fitBounds(line.getBounds(), { padding: [40, 40] });
    return () => line.remove();
  }, [c?.map, JSON.stringify(props.coordinates), props.strokeColor]);
  return null;
}

export function Circle(props: { center: LatLng; radius: number; fillColor?: string; strokeColor?: string }) {
  const c = useContext(Ctx);
  useEffect(() => {
    if (!c) return;
    const circle = c.L.circle(ll(props.center), { radius: props.radius, color: props.strokeColor ?? "rgba(13,79,79,0.5)", weight: 1.5, opacity: 1, fillColor: props.fillColor ?? "rgba(13,79,79,0.12)", fillOpacity: 1 }).addTo(c.map);
    return () => circle.remove();
  }, [c?.map, props.center.latitude, props.center.longitude, props.radius]);
  return null;
}

export const PROVIDER_GOOGLE = "google";
