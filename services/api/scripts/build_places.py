"""Dựng kho địa chỉ app/data/places.tsv.gz từ OpenStreetMap (ODbL) và Overture Maps (CDLA-Permissive-2.0).

Chạy: pip install duckdb && python -m scripts.build_places. Overture nhiều quán hơn nhưng ghim hay lệch, nên mỗi
địa điểm được đối chiếu với con đường ghi trong địa chỉ của nó, lệch thì bỏ. Dòng từ Overture có kind bắt đầu bằng "~".
"""

import gzip
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path
from statistics import median

import httpx

from app.domains.geo.index import Spot, fold, metres, split_address

BBOX = "15.86,107.95,16.22,108.40"
OUT = Path(__file__).resolve().parent.parent / "app/data/places.tsv.gz"
HOSTS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")
KINDS = [
    "amenity",
    "shop",
    "tourism",
    "leisure",
    "office",
    "healthcare",
    "building",
    "historic",
    "aeroway",
    "railway",
    "man_made",
    "landuse",
    "place",
    "craft",
    "natural",
]
SKIP = {"bus_stop", "bench", "parking_space", "vending_machine", "platform", "switch", "signal"}
OVERTURE = "s3://overturemaps-us-west-2/release/2026-12-16.0/theme=places/type=place/*"
SURE = 0.6
VERY_SURE = 0.8
OFF_ROAD_M = 250
HOUSE_OFF_ROAD_M = 60
SAME_PLACE_M = 500
QUERIES = {
    "addr": f'nwr["addr:housenumber"]["addr:street"]({BBOX});out center tags;',
    "poi": "(" + "".join(f'nwr["name"]["{k}"]({BBOX});' for k in KINDS) + ");out center tags;",
    "road": f'way["highway"]["name"]({BBOX});out geom;',
    "ward": f'rel["boundary"="administrative"]["admin_level"="6"]({BBOX});out geom;',
}


def fetch(name: str, cache: Path | None) -> list[dict]:
    if cache and (cache / f"{name}.json").exists():
        return json.loads((cache / f"{name}.json").read_text())["elements"]
    query = "[out:json][timeout:60];" + QUERIES[name]
    for turn in range(4):
        for host in HOSTS:
            try:
                r = httpx.post(
                    host, data={"data": query}, headers={"User-Agent": "places/1.0"}, timeout=60
                )
                r.raise_for_status()
                return r.json()["elements"]
            except httpx.HTTPError as exc:
                print(name, exc, file=sys.stderr)
        time.sleep(4 * (turn + 1))
    raise SystemExit(f"Không tải được {name}")


def spot(e: dict) -> tuple[float, float]:
    c = e if "lat" in e else e["center"]
    return c["lat"], c["lon"]


def overture(cache: Path | None) -> list[tuple]:
    if cache and (cache / "overture.json").exists():
        return json.loads((cache / "overture.json").read_text())
    import duckdb

    south, west, north, east = BBOX.split(",")
    db = duckdb.connect()
    db.execute("install httpfs; load httpfs; set s3_region='us-west-2'")
    return db.execute(
        f"""select "names"."primary", basic_category, confidence, addresses[1].freeform, bbox.ymin, bbox.xmin
        from read_parquet('{OVERTURE}') where bbox.xmin between {west} and {east}
        and bbox.ymin between {south} and {north} and confidence >= {SURE}
        and coalesce(operating_status, 'open') = 'open'"""
    ).fetchall()


def tidy(name: str) -> str:
    name = re.sub(r"[\u1100-\u11ff\u2e80-\uffff]+", " ", name)
    name = " ".join(re.sub(r"[^\w\s&'.,/()+!-]", " ", name).split()).strip(" -.,/")
    if len(re.findall(r"[a-zà-ỹđ][A-ZÀ-ỸĐ]", name)) > 1:
        name = " ".join(w[:1].upper() + w[1:].lower() for w in name.split())
    return name


class Roads:
    def __init__(self, ways: list[dict]) -> None:
        self.lines: dict[str, list[list[Spot]]] = defaultdict(list)
        for w in ways:
            trail, _, key = split_address(fold(w["tags"]["name"]))
            if key and not trail:
                self.lines[key].append([Spot(p["lat"], p["lon"]) for p in w["geometry"]])

    def off(self, key: str, at: Spot) -> float:
        best = 1e9
        for line in self.lines[key]:
            for a, b in zip(line, line[1:], strict=False):
                dy, dx = b.lat - a.lat, b.lng - a.lng
                size = dy * dy + dx * dx
                part = ((at.lat - a.lat) * dy + (at.lng - a.lng) * dx) / size if size else 0
                part = min(1, max(0, part))
                best = min(best, metres(at, Spot(a.lat + dy * part, a.lng + dx * part)))
        return best

    def read(self, text: str) -> tuple[str, str]:
        head = re.sub(r"\bĐ(?:\.|ường)\s*", "", text.split(",")[0]).strip()
        trail, _, rest = split_address(fold(head))
        words = rest.split()
        for n in range(len(words), 0, -1):
            if (key := " ".join(words[:n])) in self.lines:
                return key, "/".join(trail)
        return "", ""


def add_overture(rows: list[tuple], roads: Roads, known: list[tuple[str, Spot]], add) -> None:
    osm = defaultdict(list)
    for key, at in known:
        osm[key].append(at)
    kept: dict[str, list[tuple[float, Spot, str, str, str, str]]] = defaultdict(list)
    hints: dict[str, list[tuple[str, Spot]]] = defaultdict(list)
    for raw, kind, sure, where, lat, lng in rows:
        name, at = tidy(raw or ""), Spot(lat, lng)
        key, number = roads.read(where or "")
        far = roads.off(key, at) if key else 0
        if far > OFF_ROAD_M * (2 if sure >= VERY_SURE else 1):
            continue
        if key and number and far < HOUSE_OFF_ROAD_M:
            hints[key].append((number, at))
        folded = fold(name)
        if (
            not re.search(r"[a-z]{2}", folded)
            or len(name) > 60
            or re.search(r"\d{8}", re.sub(r"\W", "", name))
        ):
            continue
        if not key and sure < VERY_SURE:
            continue
        if any(metres(at, s) < SAME_PLACE_M for s in osm[folded]):
            continue
        kept[folded].append((sure, at, name, kind or "place", number, key))
    for group in kept.values():
        done: list[Spot] = []
        for _, at, name, kind, number, key in sorted(group, key=lambda g: (-g[0], g[1])):
            if all(metres(at, s) > SAME_PLACE_M for s in done):
                done.append(at)
                add("~" + kind, name, number, key, *at)
    for key, all_hints in hints.items():
        spots = [(int(re.match(r"\d+", n)[0]), n, at) for n, at in all_hints if "/" not in n]
        for number, text, at in spots:
            near = sorted(spots, key=lambda s: abs(s[0] - number))[:7]
            centre = Spot(median(s[2].lat for s in near), median(s[2].lng for s in near))
            if len(near) >= 3 and metres(at, centre) < 200:
                add("~house", "", text, key, *at)


def ward_finder(rels: list[dict]):
    wards = []
    for r in rels:
        edges = [
            (a["lat"], a["lon"], b["lat"], b["lon"])
            for m in r["members"]
            if m.get("role") != "inner" and m.get("geometry")
            for a, b in zip(m["geometry"], m["geometry"][1:], strict=False)
        ]
        wards.append((r["tags"]["name"], edges))

    def find(lat: float, lng: float) -> str:
        for name, edges in wards:
            inside = False
            for y1, x1, y2, x2 in edges:
                if (y1 > lat) != (y2 > lat) and lng < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                    inside = not inside
            if inside:
                return name
        return ""

    return find


def main() -> None:
    cache = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    raw = {k: fetch(k, cache) for k in QUERIES}
    places = overture(cache)
    ward = ward_finder(raw["ward"])
    rows: set[tuple[str, ...]] = set()

    def add(kind: str, name: str, house: str, street: str, lat: float, lng: float) -> None:
        clean = [" ".join(x.split()) for x in (name, house, street)]
        rows.add((kind, *clean, ward(lat, lng), f"{lat:.6f}", f"{lng:.6f}"))

    for e in raw["addr"]:
        t = e["tags"]
        if "addr:street" in t:
            add("house", "", t["addr:housenumber"], t["addr:street"], *spot(e))
    for e in raw["poi"]:
        t = e["tags"]
        kind = next(t[k] for k in KINDS if k in t)
        if kind not in SKIP and t.get("highway") != "bus_stop":
            name = t.get("name:vi") or t["name"]
            add(kind, name, t.get("addr:housenumber", ""), t.get("addr:street", ""), *spot(e))
    seen: set[tuple[str, str]] = set()
    for e in sorted(raw["road"], key=lambda e: -len(e["geometry"])):
        mid = e["geometry"][len(e["geometry"]) // 2]
        key = (e["tags"]["name"], ward(mid["lat"], mid["lon"]))
        if key not in seen:
            seen.add(key)
            add("street", e["tags"]["name"], "", "", mid["lat"], mid["lon"])
    titles = {
        key: e["tags"]["name"]
        for e in raw["road"]
        for trail, _, key in [split_address(fold(e["tags"]["name"]))]
        if key and not trail
    }
    known = [
        (fold(r[1]), Spot(float(r[5]), float(r[6]))) for r in rows if r[1] and r[0] != "street"
    ]

    def add_named(kind: str, name: str, house: str, key: str, lat: float, lng: float) -> None:
        add(kind, name, house, re.sub(r"^Đường\s+", "", titles.get(key, "")), lat, lng)

    add_overture(places, Roads(raw["road"]), known, add_named)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join("\t".join(r) for r in sorted(rows)) + "\n"
    OUT.write_bytes(gzip.compress(text.encode(), 9, mtime=0))
    print(len(rows), "dòng", OUT.stat().st_size, "byte")


if __name__ == "__main__":
    main()
