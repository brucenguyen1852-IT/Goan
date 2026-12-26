/** Lộ trình một chuyến trên bản đồ: đường tài xế đã chạy, điểm đón và điểm đến. */
import { useEffect, useRef } from "react";
import L from "leaflet";

export interface RoutePoint { lat: number; lng: number }

const dot = (color: string) => ({ radius: 8, color: "#fff", weight: 3, fillColor: color, fillOpacity: 1 });

export function RouteMap({ points, pickup, dropoff }: { points: RoutePoint[]; pickup: RoutePoint | null; dropoff: RoutePoint | null }) {
  const holder = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (!holder.current) return;
    const map = L.map(holder.current);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OpenStreetMap", maxZoom: 19 }).addTo(map);
    const all: [number, number][] = points.map((p) => [p.lat, p.lng]);
    if (all.length > 1) L.polyline(all, { color: "#1C8A44", weight: 5 }).addTo(map);
    if (pickup) { L.circleMarker([pickup.lat, pickup.lng], dot("#2F2B94")).addTo(map).bindTooltip("Điểm đón"); all.push([pickup.lat, pickup.lng]); }
    if (dropoff) { L.circleMarker([dropoff.lat, dropoff.lng], dot("#1C8A44")).addTo(map).bindTooltip("Điểm đến"); all.push([dropoff.lat, dropoff.lng]); }
    if (all.length > 1) map.fitBounds(L.latLngBounds(all), { padding: [32, 32] });
    else map.setView(all[0] ?? [16.0544, 108.2022], 14);
    return () => { map.remove(); };
  }, [points, pickup?.lat, pickup?.lng, dropoff?.lat, dropoff?.lng]); // eslint-disable-line react-hooks/exhaustive-deps
  return <div ref={holder} className="map map-route" />;
}
