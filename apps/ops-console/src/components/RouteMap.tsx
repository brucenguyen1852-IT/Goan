import { useEffect, useRef, useState } from "react";
import { box, dot, line, many, openMap, type GlMap, type LngLat } from "@/live/gl";

export interface RoutePoint { lat: number; lng: number }

export function RouteMap({ points, pickup, dropoff }: { points: RoutePoint[]; pickup: RoutePoint | null; dropoff: RoutePoint | null }) {
  const holder = useRef<HTMLDivElement | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    let map: GlMap | null = null;
    if (!holder.current) return;
    openMap(holder.current).then((m) => {
      if (!alive) return m.map.remove();
      map = m.map;
      const run = points.map((p): LngLat => [p.lng, p.lat]);
      const pins = [["pickup", pickup, "Điểm đón"], ["dropoff", dropoff, "Điểm đến"]] as const;
      if (run.length > 1) {
        map.addSource("run", { type: "geojson", data: many([line([...run])]) });
        map.addLayer({ id: "run", type: "line", source: "run", layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#F87121", "line-width": 5 } });
      }
      for (const [kind, at, label] of pins) {
        if (!at) continue;
        new m.gl.Marker({ element: dot(kind, label) }).setLngLat([at.lng, at.lat]).addTo(map);
        run.push([at.lng, at.lat]);
      }
      const b = box(run);
      if (b) map.fitBounds(b, { padding: 36, maxZoom: 15.5, duration: 0 });
    }).catch(() => alive && setFailed(true));
    return () => { alive = false; map?.remove(); };
  }, [points, pickup?.lat, pickup?.lng, dropoff?.lat, dropoff?.lng]);
  return failed ? <p className="error">Trình duyệt này không mở được bản đồ.</p> : <div ref={holder} className="map map-route" />;
}
