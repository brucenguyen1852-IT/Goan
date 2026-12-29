const PIN = "M16 1C7.7 1 1 7.6 1 15.8 1 26.6 16 41 16 41s15-14.4 15-25.2C31 7.6 24.3 1 16 1Z";
const TONES = { from: "#1770B6", to: "#F87121" };
const LOOK = [
  { featureType: "poi.business", elementType: "labels.icon", stylers: [{ visibility: "off" }] },
  { featureType: "transit", stylers: [{ visibility: "off" }] },
];

const load = (key) =>
  new Promise((done, stop) => {
    if (window.google?.maps?.Map) return done(window.google.maps);
    const tag = document.createElement("script");
    window.goanMapReady = () => done(window.google.maps);
    tag.onerror = () => {
      tag.remove();
      stop(new Error("maps"));
    };
    tag.src = `https://maps.googleapis.com/maps/api/js?${new URLSearchParams({ key, language: "vi", region: "VN", loading: "async", callback: "goanMapReady" })}`;
    document.head.append(tag);
  });

export async function openMap(el, { key, onMove, onFail }) {
  window.gm_authFailure = onFail;
  const gm = await load(key);
  const map = new gm.Map(el, {
    center: { lat: 16.0544, lng: 108.2122 },
    zoom: 13,
    maxZoom: 20,
    styles: LOOK,
    gestureHandling: "cooperative",
    disableDefaultUI: true,
    zoomControl: true,
    zoomControlOptions: { position: gm.ControlPosition.RIGHT_TOP },
    clickableIcons: false,
  });
  const icon = (tone) => ({
    url: `data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 42" width="38" height="50"><path d="${PIN}" fill="${TONES[tone]}" stroke="#fff" stroke-width="2"/><circle cx="16" cy="15.5" r="5.5" fill="#fff"/></svg>`)}`,
    scaledSize: new gm.Size(38, 50),
    anchor: new gm.Point(19, 49),
  });
  const edge = new gm.Polyline({ map, strokeColor: "#fff", strokeWeight: 9, zIndex: 1 });
  const road = new gm.Polyline({ map, strokeColor: "#F87121", strokeWeight: 5, zIndex: 2 });
  const pins = {};
  let line = [];

  const fit = () => {
    const spots = [...line, ...Object.values(pins).map((p) => p.getPosition())];
    if (!spots.length) return;
    const box = new gm.LatLngBounds();
    spots.forEach((s) => box.extend(s));
    if (box.getNorthEast().equals(box.getSouthWest())) {
      map.setCenter(box.getCenter());
      map.setZoom(17);
      return;
    }
    map.fitBounds(box, { top: 126, bottom: 56, left: 40, right: 76 });
  };

  return {
    put(name, place) {
      if (!place) {
        pins[name]?.setMap(null);
        delete pins[name];
        return fit();
      }
      const at = { lat: place.lat, lng: place.lng };
      if (!pins[name]) {
        pins[name] = new gm.Marker({ map, position: at, draggable: true, icon: icon(name), title: name === "from" ? "Điểm đón" : "Điểm đến" });
        pins[name].addListener("dragend", () => onMove(name, pins[name].getPosition().toJSON()));
      }
      pins[name].setPosition(at);
      fit();
    },
    route(points) {
      line = points.map(([lng, lat]) => ({ lat, lng }));
      edge.setPath(line);
      road.setPath(line);
      if (line.length) fit();
    },
  };
}
