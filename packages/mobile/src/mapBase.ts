/**
 * Nền bản đồ của GoAn cho app cài thật: dữ liệu vector OpenStreetMap (OpenFreeMap, không cần khoá),
 * tô theo màu logo. Có tên đường, số nhà, toà nhà và địa điểm — tài xế và khách phải đọc được
 * mình đang ở đường nào, không chỉ thấy các vệt xám.
 *
 * Đổi nhà cung cấp nền: chỉ cần thay TILES và GLYPHS (cùng chuẩn OpenMapTiles).
 */
const TILES = "https://tiles.openfreemap.org/planet";
const GLYPHS = "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf";

const LIGHT = {
  land: "#F1F3F1", green: "#DCEBDF", sand: "#F3EEDF", water: "#C5DBEB", building: "#E4E8E6", buildingLine: "#D7DCDA",
  road: "#FFFFFF", roadEdge: "#D8DEDB", main: "#FFFFFF", mainEdge: "#C7D0CC", high: "#FBEFD2", highEdge: "#E3CE9B",
  text: "#4C5663", strong: "#222B36", halo: "#FFFFFF", waterText: "#4F7C9C", poi: "#7B6A4F", rail: "#CBD2CF", num: "#8A939D",
};
const DARK: typeof LIGHT = {
  land: "#15191D", green: "#18251D", sand: "#211F1A", water: "#13273A", building: "#1D2227", buildingLine: "#252B31",
  road: "#2B3138", roadEdge: "#111417", main: "#363D46", mainEdge: "#111417", high: "#4A4333", highEdge: "#111417",
  text: "#A3ACB7", strong: "#DCE2E8", halo: "#15191D", waterText: "#6D93B3", poi: "#A8977A", rail: "#30363D", num: "#6F7883",
};

const REG = ["Noto Sans Regular"];
const BOLD = ["Noto Sans Bold"];
const width = (...stops: number[]) => ["interpolate", ["exponential", 1.5], ["zoom"], ...stops];
const cls = (...names: string[]) => ["match", ["get", "class"], names, true, false];
const NAME = ["coalesce", ["get", "name"], ["get", "name:latin"]];

export function goanMapStyle(dark: boolean) {
  const c = dark ? DARK : LIGHT;
  const road = (id: string, names: string[], color: string, w: unknown, minzoom: number) => ({
    id, type: "line", source: "osm", "source-layer": "transportation", minzoom, filter: cls(...names),
    layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": color, "line-width": w },
  });
  const label = (id: string, layer: string, extra: Record<string, unknown>, layout: Record<string, unknown>, paint: Record<string, unknown>) => ({
    id, type: "symbol", source: "osm", "source-layer": layer, ...extra,
    layout: { "text-field": NAME, "text-font": REG, ...layout }, paint: { "text-color": c.text, "text-halo-color": c.halo, "text-halo-width": 1.4, ...paint },
  });
  return {
    version: 8,
    glyphs: GLYPHS,
    sources: { osm: { type: "vector", url: TILES, attribution: "OpenFreeMap © OpenMapTiles, dữ liệu OpenStreetMap" } },
    layers: [
      { id: "land", type: "background", paint: { "background-color": c.land } },
      { id: "sand", type: "fill", source: "osm", "source-layer": "landcover", filter: cls("sand"), paint: { "fill-color": c.sand } },
      { id: "wood", type: "fill", source: "osm", "source-layer": "landcover", filter: cls("wood", "grass"), paint: { "fill-color": c.green, "fill-opacity": 0.75 } },
      { id: "park", type: "fill", source: "osm", "source-layer": "park", paint: { "fill-color": c.green } },
      { id: "water", type: "fill", source: "osm", "source-layer": "water", paint: { "fill-color": c.water } },
      { id: "waterway", type: "line", source: "osm", "source-layer": "waterway", paint: { "line-color": c.water, "line-width": width(10, 0.6, 16, 4) } },
      { id: "runway", type: "line", source: "osm", "source-layer": "aeroway", minzoom: 11, filter: ["==", ["geometry-type"], "LineString"], paint: { "line-color": c.rail, "line-width": width(11, 1, 16, 24) } },
      { id: "building", type: "fill", source: "osm", "source-layer": "building", minzoom: 14.5, paint: { "fill-color": c.building, "fill-outline-color": c.buildingLine, "fill-opacity": ["interpolate", ["linear"], ["zoom"], 14.5, 0, 15.3, 1] } },
      { id: "rail", type: "line", source: "osm", "source-layer": "transportation", minzoom: 12, filter: cls("rail"), paint: { "line-color": c.rail, "line-width": 1.4 } },
      road("small-edge", ["minor", "service", "track"], c.roadEdge, width(13, 1, 16, 10, 19, 32), 13),
      road("mid-edge", ["secondary", "tertiary"], c.roadEdge, width(11, 1.4, 16, 15, 19, 46), 11),
      road("main-edge", ["primary", "trunk"], c.mainEdge, width(9, 1.6, 16, 18, 19, 54), 9),
      road("high-edge", ["motorway"], c.highEdge, width(7, 1.6, 16, 20, 19, 58), 7),
      road("path", ["path"], c.roadEdge, width(15, 0.8, 19, 4), 15),
      road("small", ["minor", "service", "track"], c.road, width(13, 0.6, 16, 8, 19, 28), 13),
      road("mid", ["secondary", "tertiary"], c.road, width(11, 0.8, 16, 12.5, 19, 42), 11),
      road("main", ["primary", "trunk"], c.main, width(9, 0.9, 16, 15, 19, 49), 9),
      road("high", ["motorway"], c.high, width(7, 0.9, 16, 17, 19, 53), 7),
      { ...label("number", "housenumber", { minzoom: 17.3 }, { "text-size": 10.5 }, { "text-color": c.num }), layout: { "text-field": ["get", "housenumber"], "text-font": REG, "text-size": 10.5 } },
      label("water-name", "water_name", { minzoom: 11 }, { "text-size": 12.5, "text-max-width": 7 }, { "text-color": c.waterText, "text-halo-width": 0 }),
      label("river-name", "waterway", { minzoom: 12 }, { "symbol-placement": "line", "text-size": 12 }, { "text-color": c.waterText, "text-halo-width": 0 }),
      { id: "poi-dot", type: "circle", source: "osm", "source-layer": "poi", minzoom: 15.6, filter: ["<=", ["coalesce", ["get", "rank"], 99], 14], paint: { "circle-radius": 2.6, "circle-color": c.poi, "circle-stroke-color": c.halo, "circle-stroke-width": 1 } },
      label("poi", "poi", { minzoom: 15.6, filter: ["<=", ["coalesce", ["get", "rank"], 99], 14] }, { "text-size": 11.5, "text-anchor": "top", "text-offset": [0, 0.45], "text-max-width": 8, "text-padding": 8 }, { "text-color": c.poi }),
      label("road-small", "transportation_name", { minzoom: 14.6, filter: cls("minor", "service", "track") }, { "symbol-placement": "line", "text-size": 11.5, "text-max-angle": 32 }, {}),
      label("road-main", "transportation_name", { minzoom: 12.2, filter: cls("motorway", "trunk", "primary", "secondary", "tertiary") }, { "symbol-placement": "line", "text-size": ["interpolate", ["linear"], ["zoom"], 12, 11, 17, 14], "text-max-angle": 32 }, { "text-color": c.strong }),
      label("place", "place", { filter: cls("suburb", "quarter", "neighbourhood", "village"), minzoom: 11.5, maxzoom: 15.5 }, { "text-size": 12.5, "text-max-width": 8 }, {}),
      label("city", "place", { filter: cls("city", "town"), maxzoom: 13.5 }, { "text-font": BOLD, "text-size": ["interpolate", ["linear"], ["zoom"], 6, 12, 12, 17] }, { "text-color": c.strong }),
    ],
  };
}
