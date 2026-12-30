import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { bearing, box, calm, dot, line, many, metres, openMap, type GlMap, type GlMarker, type LngLat } from "./gl";

export type Kind = "cho" | "don" | "ranh" | "mat" | "sos";
export interface Car { id: string; name: string; kind: Kind; label: string; at: LngLat | null; time: number }
export interface Pin { kind: "pickup" | "stop" | "dropoff"; label: string; at: LngLat }
export interface Spot { id: string; label: string; at: LngLat }
export interface LiveMapHandle { move: (id: string, at: LngLat, time: number) => void; frame: (points: LngLat[]) => void; centre: (at: LngLat) => void }

interface Body { marker: GlMarker; el: HTMLButtonElement; at: LngLat; from: LngLat; to: LngLat; t0: number; ms: number; time: number; turn: number; trail: LngLat[]; label: string }

const TRAIL = 14;
const JUMP_M = 1500;
const STILL_M = 6;
const ARROW = '<svg viewBox="-16 -20 32 36" width="32" height="36" aria-hidden="true"><path d="M0-17 11 12 0 6-11 12Z"/><circle r="9"/></svg>';

const round = { "line-cap": "round", "line-join": "round" };

interface Props { cars: Car[]; spots: Spot[]; pins: Pin[]; route: LngLat[]; trail: LngLat[]; toPickup: boolean; picked: string | null; follow: boolean; onPick: (id: string) => void; onLoose: () => void }

const narrow = () => window.innerWidth <= 900;
const lift = () => [0, narrow() ? window.innerHeight * -0.2 : 0];
const room = () => (narrow() ? { top: 80, bottom: window.innerHeight * 0.46, left: 40, right: 40 } : { top: 70, bottom: 90, left: 370, right: 390 });

export const LiveMap = forwardRef<LiveMapHandle, Props>(function LiveMap(props, ref) {
  const { cars, spots, pins, route, trail, toPickup, picked } = props;
  const holder = useRef<HTMLDivElement>(null);
  const world = useRef<{ map: GlMap; mark: (el: HTMLElement, at: LngLat, anchor?: string) => GlMarker } | null>(null);
  const bodies = useRef(new Map<string, Body>());
  const early = useRef(new Map<string, [LngLat, number]>());
  const now = useRef(props);
  now.current = props;
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const frame = useRef(0);
  const framed = useRef(false);

  const drawTrails = () => world.current?.map.getSource("trails")?.setData(many([...bodies.current.entries()].filter(([id, b]) => b.trail.length > 1 && id !== now.current.picked).map(([, b]) => line(b.trail))));

  const step = (t: number) => {
    let moving = false;
    let landed = false;
    for (const b of bodies.current.values()) {
      if (!b.ms) continue;
      const k = Math.min(1, (t - b.t0) / b.ms);
      b.at = [b.from[0] + (b.to[0] - b.from[0]) * k, b.from[1] + (b.to[1] - b.from[1]) * k];
      b.marker.setLngLat(b.at);
      if (k < 1) moving = true;
      else { b.ms = 0; b.trail = [...b.trail, b.to].slice(-TRAIL); landed = true; }
    }
    if (landed) drawTrails();
    frame.current = moving ? requestAnimationFrame(step) : 0;
  };

  const drive = (id: string, to: LngLat, time: number) => {
    const b = bodies.current.get(id);
    if (!b) return void early.current.set(id, [to, time]);
    if (time <= b.time) return;
    const far = metres(b.at, to);
    const gap = b.time ? Math.min(4000, Math.max(600, time - b.time)) : 900;
    if (far > STILL_M) {
      const next = bearing(b.at, to);
      b.turn += ((((next - b.turn) % 360) + 540) % 360) - 180;
      b.el.style.setProperty("--turn", `${b.turn}deg`);
      b.el.classList.add("moving");
    }
    b.time = time;
    b.from = b.at;
    b.to = to;
    b.t0 = performance.now();
    b.ms = calm() || far > JUMP_M ? 1 : gap;
    if (far > JUMP_M) b.trail = [];
    if (!frame.current) frame.current = requestAnimationFrame(step);
    const map = world.current?.map;
    if (map && id === now.current.picked && now.current.follow && !map.isZooming()) map.easeTo({ center: to, offset: lift(), duration: calm() ? 0 : b.ms, easing: (x: number) => x });
  };

  useImperativeHandle(ref, () => ({
    move: drive,
    frame: (points) => {
      const b = box(points);
      if (b) world.current?.map.fitBounds(b, { padding: room(), maxZoom: 16, duration: calm() ? 0 : 700 });
    },
    centre: (at) => {
      const map = world.current?.map;
      map?.easeTo({ center: at, zoom: Math.max(map.getZoom(), 15), offset: lift(), duration: calm() ? 0 : 800 });
    },
  }));

  useEffect(() => {
    let alive = true;
    const held = bodies.current;
    if (!holder.current) return;
    openMap(holder.current).then(({ gl, map }) => {
      if (!alive) return map.remove();
      for (const id of ["trails", "trail", "route"]) map.addSource(id, { type: "geojson", data: many([]) });
      map.addLayer({ id: "trails", type: "line", source: "trails", layout: round, paint: { "line-color": "#9FC4E6", "line-width": 3, "line-opacity": 0.4 } });
      map.addLayer({ id: "route-edge", type: "line", source: "route", layout: round, paint: { "line-color": "#0B1D30", "line-width": 9, "line-opacity": 0.7 } });
      map.addLayer({ id: "route", type: "line", source: "route", layout: round, paint: { "line-color": ["case", ["get", "pickup"], "#5AA9E6", "#F87121"], "line-width": 5 } });
      map.addLayer({ id: "trail", type: "line", source: "trail", layout: round, paint: { "line-color": "#C9DCEE", "line-width": 4, "line-opacity": 0.55 } });
      map.on("dragstart", (e) => { if (e.originalEvent) now.current.onLoose(); });
      world.current = { map, mark: (element, at, anchor = "center") => new gl.Marker({ element, anchor, subpixelPositioning: true }).setLngLat(at).addTo(map) };
      setReady(true);
    }).catch(() => { if (alive) setFailed(true); });
    return () => {
      alive = false;
      cancelAnimationFrame(frame.current);
      frame.current = 0;
      held.clear();
      world.current?.map.remove();
      world.current = null;
      framed.current = false;
      setReady(false);
    };
  }, []);

  useEffect(() => {
    const w = world.current;
    if (!ready || !w) return;
    const seen = new Set<string>();
    for (const car of cars) {
      if (!car.at) continue;
      seen.add(car.id);
      let b = bodies.current.get(car.id);
      if (!b) {
        const el = document.createElement("button");
        el.type = "button";
        el.className = "car";
        el.innerHTML = `${ARROW}<span></span>`;
        el.addEventListener("click", (e) => { e.stopPropagation(); now.current.onPick(car.id); });
        const fix = early.current.get(car.id);
        const [at, time] = fix && fix[1] > car.time ? fix : [car.at, car.time];
        early.current.delete(car.id);
        b = { marker: w.mark(el, at), el, at, from: at, to: at, t0: 0, ms: 0, time, turn: 0, trail: [at], label: "" };
        bodies.current.set(car.id, b);
      } else if (metres(b.to, car.at) > STILL_M) drive(car.id, car.at, car.time || b.time + 1);
      b.el.dataset.kind = car.kind;
      b.el.classList.toggle("on", car.id === picked);
      if (b.label !== car.name + car.label) {
        b.label = car.name + car.label;
        b.el.setAttribute("aria-label", `${car.name}, ${car.label}`);
        b.el.lastElementChild!.textContent = car.name;
      }
    }
    for (const [id, b] of bodies.current) {
      if (seen.has(id)) continue;
      b.marker.remove();
      bodies.current.delete(id);
      drawTrails();
    }
  }, [ready, cars, picked]);

  useEffect(() => {
    if (!ready || framed.current) return;
    const all = cars.flatMap((c) => (c.at && c.kind !== "mat" ? [c.at] : []));
    if (!all.length) return;
    framed.current = true;
    const b = box(all);
    if (b) world.current?.map.fitBounds(b, { padding: room(), maxZoom: 14.5, duration: 0 });
  }, [ready, cars]);

  const spotKey = JSON.stringify(spots);
  useEffect(() => {
    const w = world.current;
    if (!ready || !w) return;
    const made = spots.map((s) => {
      const el = document.createElement("button");
      el.type = "button";
      el.className = "spot";
      el.setAttribute("aria-label", s.label);
      el.addEventListener("click", () => now.current.onPick(s.id));
      return w.mark(el, s.at);
    });
    return () => made.forEach((m) => m.remove());
  }, [ready, spotKey]);

  const pinKey = JSON.stringify(pins);
  useEffect(() => {
    const w = world.current;
    if (!ready || !w) return;
    const made = pins.map((p) => w.mark(dot(p.kind, p.label), p.at));
    return () => made.forEach((m) => m.remove());
  }, [ready, pinKey]);

  useEffect(() => {
    const map = world.current?.map;
    if (!ready || !map) return;
    map.getSource("route")?.setData(many(route.length > 1 ? [{ ...line(route), properties: { pickup: toPickup } }] : []));
    map.getSource("trail")?.setData(many(trail.length > 1 ? [line(trail)] : []));
    drawTrails();
  }, [ready, route, trail, toPickup, picked]);

  return (
    <>
      <div ref={holder} className="lv-map" />
      {failed ? <p className="lv-fail">Trình duyệt này không mở được bản đồ. Danh sách bên cạnh vẫn cập nhật bình thường.</p> : null}
    </>
  );
});
