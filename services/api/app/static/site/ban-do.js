const PIN = "M16 1C7.7 1 1 7.6 1 15.8 1 26.6 16 41 16 41s15-14.4 15-25.2C31 7.6 24.3 1 16 1Z";
const LOCALE = {
  "CooperativeGesturesHandler.WindowsHelpText": "Giữ Ctrl rồi cuộn để phóng to bản đồ",
  "CooperativeGesturesHandler.MacHelpText": "Giữ ⌘ rồi cuộn để phóng to bản đồ",
  "CooperativeGesturesHandler.MobileHelpText": "Dùng hai ngón tay để di chuyển bản đồ",
  "NavigationControl.ZoomIn": "Phóng to",
  "NavigationControl.ZoomOut": "Thu nhỏ",
  "AttributionControl.ToggleAttribution": "Nguồn bản đồ",
  "Map.Title": "Bản đồ",
  "Marker.Title": "Ghim",
};

function pin(tone) {
  const el = document.createElement("div");
  el.className = `pin ${tone}`;
  el.innerHTML = `<svg viewBox="0 0 32 42" width="38" height="50" aria-hidden="true"><path d="${PIN}" fill="currentColor" stroke="#fff" stroke-width="2"/><circle cx="16" cy="15.5" r="5.5" fill="#fff"/></svg>`;
  return el;
}

export async function openMap(el, { lib, worker, style, onMove, onFail }) {
  const gl = await import(lib);
  gl.setWorkerUrl(new URL(worker, location.href).href);
  const map = new gl.Map({
    container: el,
    style,
    center: [108.2122, 16.0544],
    zoom: 13,
    maxZoom: 19,
    cooperativeGestures: true,
    dragRotate: false,
    pitchWithRotate: false,
    attributionControl: { compact: true },
    locale: LOCALE,
  });
  map.touchZoomRotate.disableRotation();
  map.addControl(new gl.NavigationControl({ showCompass: false }), "top-right");
  const pins = {};
  let line = [];
  const ready = new Promise((done) => {
    map.once("load", () => {
      map.addSource("route", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      const layout = { "line-cap": "round", "line-join": "round" };
      map.addLayer({ id: "route-edge", type: "line", source: "route", layout, paint: { "line-color": "#fff", "line-width": 9 } });
      map.addLayer({ id: "route", type: "line", source: "route", layout, paint: { "line-color": "#F87121", "line-width": 5 } });
      done();
    });
  });
  let drawn = false;
  map.on("data", (e) => {
    drawn ||= e.sourceId === "osm" && e.tile?.state === "loaded";
  });
  map.once("error", () => setTimeout(() => drawn || onFail(), 2500));

  const fit = () => {
    const spots = [...line, ...Object.values(pins).map((m) => m.getLngLat().toArray())];
    if (!spots.length) return;
    const box = new gl.LngLatBounds(spots[0], spots[0]);
    spots.forEach((s) => box.extend(s));
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    map.fitBounds(box, { padding: { top: 126, bottom: 56, left: 40, right: 76 }, maxZoom: 16.5, duration: calm ? 0 : 500 });
  };

  return {
    put(key, place) {
      if (!place) {
        pins[key]?.remove();
        delete pins[key];
        return fit();
      }
      if (!pins[key]) {
        pins[key] = new gl.Marker({ element: pin(key), draggable: true, anchor: "bottom" });
        pins[key].on("dragend", () => {
          const { lat, lng } = pins[key].getLngLat();
          onMove(key, { lat, lng });
        });
        pins[key].setLngLat([place.lng, place.lat]).addTo(map);
      }
      pins[key].setLngLat([place.lng, place.lat]);
      fit();
    },
    route(points) {
      line = points;
      ready.then(() => {
        const shape = { type: "LineString", coordinates: points };
        map.getSource("route").setData(points.length > 1 ? { type: "Feature", properties: {}, geometry: shape } : { type: "FeatureCollection", features: [] });
      });
      if (points.length) fit();
    },
  };
}
