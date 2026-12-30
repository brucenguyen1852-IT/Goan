import { goanMapStyle } from "@goan/map-style";

export type LngLat = [number, number];
type Handler = (e: { originalEvent?: Event }) => void;
interface Source { setData: (d: unknown) => void }
export interface GlMarker { setLngLat: (p: LngLat) => GlMarker; addTo: (m: GlMap) => GlMarker; remove: () => void }
export interface GlMap {
  on: (event: string, fn: Handler) => void;
  once: (event: string, fn: Handler) => void;
  addSource: (id: string, source: unknown) => void;
  addLayer: (layer: unknown) => void;
  getSource: (id: string) => Source | undefined;
  addControl: (control: unknown, at: string) => void;
  easeTo: (o: Record<string, unknown>) => void;
  fitBounds: (box: [LngLat, LngLat], o: Record<string, unknown>) => void;
  getZoom: () => number;
  isZooming: () => boolean;
  remove: () => void;
  touchZoomRotate: { disableRotation: () => void };
}
interface Lib {
  Map: new (o: Record<string, unknown>) => GlMap;
  Marker: new (o: Record<string, unknown>) => GlMarker;
  NavigationControl: new (o: Record<string, unknown>) => unknown;
  setWorkerUrl: (url: string) => void;
}

const LOCALE = {
  "NavigationControl.ZoomIn": "Phóng to",
  "NavigationControl.ZoomOut": "Thu nhỏ",
  "AttributionControl.ToggleAttribution": "Nguồn bản đồ",
  "Map.Title": "Bản đồ",
  "Marker.Title": "Ghim",
};

export const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
export const isNight = () => document.documentElement.dataset.room === "tongdai";
export const line = (points: LngLat[]) => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: points } });
export const many = (features: unknown[]) => ({ type: "FeatureCollection", features });

const file = (name: string) => new URL(`/static/site/maplibre/${name}?v=6.23.1`, location.origin).href;
let lib: Promise<Lib> | null = null;
function load(): Promise<Lib> {
  lib ??= import(/* @vite-ignore */ file("maplibre-gl.js")).then((gl: Lib) => { gl.setWorkerUrl(file("maplibre-gl-worker.js")); return gl; });
  lib.catch(() => { lib = null; });
  return lib;
}

export async function openMap(el: HTMLElement): Promise<{ gl: Lib; map: GlMap }> {
  const gl = await load();
  const map = new gl.Map({
    container: el, style: goanMapStyle(isNight()), center: [108.2208, 16.0605], zoom: 12.7, maxZoom: 19,
    dragRotate: false, pitchWithRotate: false, touchPitch: false, attributionControl: { compact: false }, locale: LOCALE,
  });
  map.touchZoomRotate.disableRotation();
  map.addControl(new gl.NavigationControl({ showCompass: false }), "bottom-right");
  await new Promise<void>((done) => map.once("style.load", () => done()));
  return { gl, map };
}

export function box(points: LngLat[]): [LngLat, LngLat] | null {
  if (!points.length) return null;
  const x = points.map((p) => p[0]), y = points.map((p) => p[1]);
  return [[Math.min(...x), Math.min(...y)], [Math.max(...x), Math.max(...y)]];
}

export function dot(kind: "pickup" | "stop" | "dropoff", label: string) {
  const el = document.createElement("div");
  el.className = `pin pin-${kind}`;
  el.title = label;
  return el;
}

export function metres(a: LngLat, b: LngLat) {
  const k = Math.cos((a[1] * Math.PI) / 180) * 111_320;
  return Math.hypot((b[0] - a[0]) * k, (b[1] - a[1]) * 110_540);
}

export function bearing(a: LngLat, b: LngLat) {
  return (Math.atan2((b[0] - a[0]) * Math.cos((a[1] * Math.PI) / 180), b[1] - a[1]) * 180) / Math.PI;
}
