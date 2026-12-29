import { useEffect, useRef } from "react";
import L from "leaflet";
import type { FleetDriver } from "@/pages/FleetPage";

const CENTER: [number, number] = [16.0544, 108.2022];

const ICONS: Record<string, L.DivIcon> = {
  online: L.divIcon({ className: "pin pin-online", iconSize: [14, 14] }),
  on_trip: L.divIcon({ className: "pin pin-ontrip", iconSize: [14, 14] }),
};

export function FleetMap({ drivers }: { drivers: FleetDriver[] }) {
  const holder = useRef<HTMLDivElement | null>(null);
  const map = useRef<L.Map | null>(null);
  const markers = useRef<Map<string, L.Marker>>(new Map());

  useEffect(() => {
    if (!holder.current || map.current) return;
    map.current = L.map(holder.current).setView(CENTER, 12);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap",
      maxZoom: 19,
    }).addTo(map.current);
    return () => {
      map.current?.remove();
      map.current = null;
      markers.current.clear();
    };
  }, []);

  useEffect(() => {
    if (!map.current) return;
    const seen = new Set<string>();

    for (const driver of drivers) {
      if (driver.lat == null || driver.lng == null) continue;
      seen.add(driver.driver_id);
      const position: [number, number] = [driver.lat, driver.lng];
      const existing = markers.current.get(driver.driver_id);
      const label = document.createElement("span");
      label.append(driver.full_name_masked ?? "Tài xế", document.createElement("br"), driver.online_status === "on_trip" ? "Đang chạy chuyến" : "Sẵn sàng nhận chuyến");
      if (existing) {
        existing.setPopupContent(label);
        existing.setLatLng(position);
        existing.setIcon(ICONS[driver.online_status] ?? ICONS.online);
      } else {
        const marker = L.marker(position, {
          icon: ICONS[driver.online_status] ?? ICONS.online,
        })
          .addTo(map.current)
          .bindPopup(label);
        markers.current.set(driver.driver_id, marker);
      }
    }

    for (const [id, marker] of markers.current) {
      if (!seen.has(id)) {
        marker.remove();
        markers.current.delete(id);
      }
    }
  }, [drivers]);

  return <div ref={holder} className="map" />;
}
