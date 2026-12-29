"""Dựng kho địa chỉ app/data/places.tsv.gz từ OpenStreetMap (ODbL). Chạy: python -m scripts.build_places"""

import gzip
import json
import sys
import time
from pathlib import Path

import httpx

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
    OUT.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join("\t".join(r) for r in sorted(rows)) + "\n"
    OUT.write_bytes(gzip.compress(text.encode(), 9, mtime=0))
    print(len(rows), "dòng", OUT.stat().st_size, "byte")


if __name__ == "__main__":
    main()
