import difflib
import gzip
import re
import sys
import unicodedata
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from math import cos, hypot, radians
from pathlib import Path
from statistics import median
from typing import Literal, NamedTuple

DATA = Path(__file__).resolve().parents[2] / "data" / "places.tsv.gz"
Level = Literal["exact", "near", "street"]
Trail = tuple[str, ...]

SAME_STREET_M = 1200
SAME_SPOT_M = 60
NEAR_GAP = 40
REVERSE_M = 30
REVERSE_EXACT_M = 4
CLOSE_NUMBERS = 10
LOOSE_HITS = 2
CROWD = 1500
CLOSE_M = 200

ALIASES = {
    "bv": "benh vien",
    "ks": "khach san",
    "tttm": "trung tam thuong mai",
    "dh": "dai hoc",
    "cv": "cong vien",
    "nh": "nha hang",
    "cf": "ca phe",
    "cafe": "ca phe",
    "coffee": "ca phe",
    "kcn": "khu cong nghiep",
}
BIG_KINDS = {
    "hospital", "mall", "marketplace", "aerodrome", "terminal", "station", "bridge", "attraction",
    "university", "supermarket", "stadium", "bus_station", "beach", "theme_park", "museum",
}  # fmt: skip
KIND_WORDS = {
    "hotel": "khach san",
    "resort": "khach san khu nghi duong",
    "lodging": "khach san nha nghi homestay",
    "private_lodging": "homestay can ho",
    "guest_house": "nha nghi homestay",
    "hostel": "nha nghi homestay",
    "restaurant": "nha hang quan an",
    "casual_eatery": "quan an nha hang",
    "bar": "quan bar bia nhau",
    "pub": "quan bar bia nhau",
    "coffee_shop": "quan ca phe",
    "cafe": "quan ca phe",
    "apartments": "chung cu can ho",
    "mall": "trung tam thuong mai",
    "shopping_mall": "trung tam thuong mai",
    "supermarket": "sieu thi",
    "hospital": "benh vien",
    "theme_park": "cong vien khu vui choi",
    "amusement_park": "cong vien khu vui choi",
    "park": "cong vien",
    "beach": "bai bien bai tam",
    "car_repair": "gara o to sua xe",
    "car_wash": "rua xe",
    "automotive_service": "gara o to sua xe",
    "vehicle_service": "gara o to sua xe",
    "music_venue": "karaoke",
}
ALSO_KNOWN = {
    "sieu thi go": "big c",
    "vincom plaza": "trung tam thuong mai",
}
GENERIC = {w for words in KIND_WORDS.values() for w in words.split()} | {
    "trung",
    "da",
    "nang",
    "duong",
}
ALLEY = r"(?:kiet|hem|ngo|ngach|k|h)"
NUMBER = r"\d+(?:[a-z]\d?)?"
GROUP = re.compile(
    rf"({ALLEY})?\s*({NUMBER}(?:\s*/\s*(?:{ALLEY}\s*)?{NUMBER})*)(?:-\d+[a-z]?)*(?=\s|$)"
)
LEAD = re.compile(r"^(?:so nha|nha so|so|nha)\s+(?=[kh]?\d\S*\s+[a-z])")
ROAD_WORD = re.compile(r"^(?:duong|pho|d)\s+")
DATE_ROAD = re.compile(r"^(\d{1,2})/(\d{1,2})(?=\s|$)")
DATE_ANY = re.compile(r"\b(\d{1,2})/(\d{1,2})\b")
DATE_WORDS = re.compile(r"^\d{1,2} thang \d{1,2}(?=\s|$)")
ROAD_ACCENT = re.compile(r"(?:^|(?<=\s))đường\s+(?=\S)")
TAIL = re.compile(r"\s+(?:viet nam|vn)$")


class Spot(NamedTuple):
    lat: float
    lng: float


@dataclass(frozen=True)
class Found:
    name: str
    address: str
    lat: float
    lng: float
    level: Level = "exact"


class House(NamedTuple):
    trail: Trail
    at: Spot
    ward: str
    is_alley: bool


class Poi(NamedTuple):
    name: str
    address: str
    key: str
    words: tuple[str, ...]
    at: Spot
    kind: str
    level: Level


def fold(text: str) -> str:
    low = re.sub(r"(\d)\s*[-–]\s*(?=\d)", r"\1-", unicodedata.normalize("NFC", text.lower()))
    flat = unicodedata.normalize("NFD", ROAD_ACCENT.sub("", low).replace("đ", "d"))
    flat = "".join(c for c in flat if not unicodedata.combining(c))
    flat = re.sub(r"[^a-z0-9/\-]+", " ", flat)
    flat = re.sub(r"(?<!\d)-|-(?!\d)", " ", flat)
    return " ".join(flat.split())


def metres(a: Spot, b: Spot) -> float:
    return hypot((a.lat - b.lat) * 111_320, (a.lng - b.lng) * 111_320 * cos(radians(a.lat)))


def split_address(text: str) -> tuple[Trail, bool, str]:
    rest = LEAD.sub("", text)
    groups: list[list[str]] = []
    alley_only = False
    while (m := GROUP.match(rest)) and not DATE_WORDS.match(rest):
        if groups and not m[1]:
            break
        if not rest[m.end() :].strip():
            break
        parts = [p.lstrip("0") or "0" for p in re.findall(NUMBER, m[2])]
        alley_only = not groups and bool(m[1]) and len(parts) == 1
        groups.append(parts)
        rest = rest[m.end() :].strip()
    rest = DATE_ROAD.sub(r"\1 thang \2", rest)
    return tuple(p for g in reversed(groups) for p in g), alley_only, rest


class Index:
    def __init__(self) -> None:
        self.houses: dict[str, list[House]] = defaultdict(list)
        self.roads: dict[str, list[tuple[Spot, str]]] = defaultdict(list)
        self.label: dict[str, str] = {}
        self.hints: dict[str, list[House]] = defaultdict(list)
        self.pois: list[Poi] = []
        for line in gzip.decompress(DATA.read_bytes()).decode().splitlines():
            kind, name, house, street, ward, lat, lng = map(sys.intern, line.split("\t"))
            self._add(kind, name, house, street, ward, Spot(float(lat), float(lng)))
        self.street_names = sorted(self.label)
        self.wards = {
            re.sub(r"^(?:phuong|xa) ", "", fold(w)) for r in self.roads.values() for _, w in r
        }
        self.landmarks = {p.key for p in self.pois if p.kind in BIG_KINDS and p.level == "exact"}
        vocab: dict[str, set[int]] = defaultdict(set)
        for i, p in enumerate(self.pois):
            for w in p.words:
                vocab[w].add(i)
        self.vocab = dict(vocab)
        self.words = sorted(vocab)

    def _add(self, kind: str, name: str, house: str, street: str, ward: str, at: Spot) -> None:
        hint = kind.startswith("~")
        kind = kind.removeprefix("~")
        if kind in ("house", "street"):
            full = f"{house} {street}" if kind == "house" else name
            trail, alley_only, key = split_address(fold(full))
            if not key:
                return
            plain = re.sub(
                r"^(?:(?:Kiệt|Hẻm|Ngõ|K|H)\s*[\d/]+\w?\s+)+", "", street or name, flags=re.I
            )
            plain = re.sub(r"^(?:Đường|đường)\s+", "", plain)
            self.label.setdefault(key, plain)
            if hint and trail:
                self.hints[key].append(House(trail, at, ward, False))
            elif trail:
                self.houses[key].append(House(trail, at, ward, alley_only or kind == "street"))
            else:
                self.roads[key].append((at, ward))
            return
        line = " ".join(x for x in (house, street) if x)
        address = ", ".join(x for x in (line, ward) if x)
        key = expand(fold(name))
        extra = f"{KIND_WORDS.get(kind, '')} {ALSO_KNOWN.get(key, '')}"
        words = tuple(map(sys.intern, dict.fromkeys(f"{key} {fold(address)} {extra}".split())))
        level: Level = "near" if hint else "exact"
        self.pois.append(Poi(name, address, key, words, at, kind, level))

    @lru_cache(maxsize=512)  # noqa: B019
    def _areas(self, key: str) -> list[tuple[list[House], list[tuple[Spot, str]]]]:
        areas: list[tuple[list[House], list[tuple[Spot, str]]]] = []
        todo: list[House | tuple[Spot, str]] = [*self.houses.get(key, []), *self.roads.get(key, [])]
        while todo:
            group = [todo.pop()]
            for member in group:
                at = spot_of(member)
                near = [x for x in todo if metres(at, spot_of(x)) < SAME_STREET_M]
                todo = [x for x in todo if metres(at, spot_of(x)) >= SAME_STREET_M]
                group.extend(near)
            houses = [x for x in group if isinstance(x, House)]
            areas.append((houses, [x for x in group if not isinstance(x, House)]))
        return areas

    def _street(self, asked: str, fuzzy: bool) -> list[tuple[str, str]]:
        forms = list(dict.fromkeys((asked, ROAD_WORD.sub("", asked))))
        for rest in forms:
            words = rest.split()
            for n in range(len(words), 0, -1):
                key = DATE_ROAD.sub(r"\1 thang \2", " ".join(words[:n]))
                if key in self.label:
                    return [(key, " ".join(words[n:]))]
        for rest in forms:
            i = bisect_left(self.street_names, rest)
            starts = []
            while i < len(self.street_names) and self.street_names[i].startswith(rest):
                starts.append((self.street_names[i], ""))
                i += 1
            if starts and len(rest) >= 3:
                return starts[:12]
        if not fuzzy:
            return []
        head = " ".join(forms[-1].split()[:4])
        close = difflib.get_close_matches(head, self.street_names, 2, 0.84) if len(head) > 5 else []
        return [(k, "") for k in close]

    def _named_road(self, text: str) -> list[tuple[str, str]]:
        for form in (text, ROAD_WORD.sub("", text)):
            if form in self.label:
                return [(form, "")]
            bare = re.sub(r"\s+da nang$", "", form)
            m = DATE_ROAD.match(bare)
            key = f"{m[1]} thang {m[2]}" if m else bare
            area = bare[m.end() :].strip() if m else ""
            if key in self.label and re.sub(r"^(?:phuong|quan) ", "", area) in {"", *self.wards}:
                return [(key, area)]
        return []

    def addresses(self, query: str, near: Spot, fuzzy: bool = True) -> list[Found]:
        text = TAIL.sub("", query)
        trail, alley_only, rest = split_address(text)
        rest = re.sub(r"\s+da nang$", "", rest)
        whole = self._named_road(text)
        ranked: list[tuple[float, Found]] = []
        for key, area in whole or self._street(rest, fuzzy):
            for houses, roads in self._areas(key):
                hit = (
                    self._place((), False, key, houses, roads)
                    if whole
                    else self._place(trail, alley_only, key, houses, roads)
                )
                if trail and not whole and not alley_only and hit[0].level == "street":
                    hit = self._hinted(trail, key, houses, roads) or hit
                for found in hit:
                    cost = metres(near, Spot(found.lat, found.lng)) / 1000
                    asked = [w for w in area.split() if w not in ("phuong", "quan", "p", "q", "xa")]
                    if asked and all(w in fold(found.address).split() for w in asked):
                        cost -= 100
                    cost += {"exact": 0, "near": 2, "street": 4}[found.level] if trail else 0
                    ranked.append((cost, found))
        return [f for _, f in sorted(ranked, key=lambda x: x[0])]

    def _hinted(
        self, trail: Trail, key: str, houses: list[House], roads: list[tuple[Spot, str]]
    ) -> list[Found]:
        area = [h.at for h in houses] + [r[0] for r in roads]
        row = [
            h for h in self.hints.get(key, []) if any(metres(h.at, s) < SAME_STREET_M for s in area)
        ]
        name = title(trail, False, self.label[key])
        same = [h for h in row if h.trail == trail]
        if same:
            mid = Spot(median(h.at.lat for h in same), median(h.at.lng for h in same))
            best = min(same, key=lambda h: metres(mid, h.at))
            return [Found(name, best.ward, best.at.lat, best.at.lng, "near")]
        number = digits(trail[0])
        close = sorted(
            (h for h in row if len(h.trail) == 1 and abs(digits(h.trail[0]) - number) <= NEAR_GAP),
            key=lambda h: abs(digits(h.trail[0]) - number),
        )[:5]
        if len(close) < 2:
            return []
        at = Spot(median(h.at.lat for h in close), median(h.at.lng for h in close))
        return [Found(name, close[0].ward, at.lat, at.lng, "street")]

    def _place(
        self,
        trail: Trail,
        alley_only: bool,
        key: str,
        houses: list[House],
        roads: list[tuple[Spot, str]],
    ) -> list[Found]:
        road = self.label[key]
        if not trail:
            if not roads:
                return []
            mid = middle([r[0] for r in roads])
            at, ward = min(roads, key=lambda r: metres(mid, r[0]))
            return [Found(road, ward, at.lat, at.lng, "street")]
        name = title(trail, alley_only, road)
        same = [h for h in houses if h.trail == trail and h.is_alley == alley_only]
        if same:
            spots: list[House] = []
            for h in same:
                if all(metres(h.at, s.at) > SAME_SPOT_M for s in spots):
                    spots.append(h)
            level: Level = "near" if alley_only or len(spots) > 1 else "exact"
            return [Found(name, h.ward, h.at.lat, h.at.lng, level) for h in spots[:3]]
        for depth in range(len(trail) - 1, -1, -1):
            row = [
                h
                for h in houses
                if len(h.trail) == depth + 1 and h.trail[:depth] == trail[:depth] and not h.is_alley
            ]
            if guess := between(row, trail[depth], depth):
                return [Found(name, guess[1], guess[0].lat, guess[0].lng, guess[2])]
            alley = [h for h in houses if h.is_alley and h.trail == trail[:depth]]
            if depth and alley:
                return [Found(name, alley[0].ward, alley[0].at.lat, alley[0].at.lng, "near")]
        spots_all = [r[0] for r in roads] or [h.at for h in houses]
        mid = middle(spots_all)
        at = min(spots_all, key=lambda s: metres(mid, s))
        ward = roads[0][1] if roads else houses[0].ward
        return [Found(name, ward, at.lat, at.lng, "street")]

    def named(self, query: str, near: Spot, limit: int) -> list[Found]:
        words_only = DATE_ANY.sub(r"\1 thang \2", query)
        tries = [query, words_only, re.sub(r"\s+da nang$", "", query), self._respaced(query)]
        tries.append(" ".join(w for w in query.split() if w not in GENERIC))
        for text in dict.fromkeys(tries):
            words = list(dict.fromkeys(text.split()))
            sets = [self._starting(w) for w in words]
            hits = set.intersection(*sets) if sets else set()
            loose = not hits
            if not hits and len(words) >= 3:
                for i in (i for i, w in enumerate(words) if not w[0].isdigit()):
                    if len({*words[:i], *words[i + 1 :]} - GENERIC) < 2:
                        continue
                    hits |= set.intersection(*sets[:i], *sets[i + 1 :])
            if len(hits) > CROWD:
                hits = {i for i in hits if self.pois[i].key.startswith(text)} or hits
            if hits:
                top = sorted((self._cost(self.pois[i], text, words, near), i) for i in hits)
                top = top[:LOOSE_HITS] if loose else top[:limit]
                return [
                    Found(p.name, p.address, p.at.lat, p.at.lng, "near" if loose else p.level)
                    for p in (self.pois[i] for _, i in top)
                ]
        return []

    def _respaced(self, query: str) -> str:
        out = []
        for w in query.split():
            cut = next(
                (
                    i
                    for i in range(3, len(w) - 2)
                    if not self._starting(w) and w[:i] in self.vocab and w[i:] in self.vocab
                ),
                0,
            )
            out += [w[:cut], w[cut:]] if cut else [w]
        return " ".join(out)

    def _starting(self, word: str) -> set[int]:
        if word[0].isdigit():
            return self.vocab.get(word, set())
        out: set[int] = set()
        i = bisect_left(self.words, word)
        while i < len(self.words) and self.words[i].startswith(word):
            out |= self.vocab[self.words[i]]
            i += 1
        return out

    @staticmethod
    def _cost(p: Poi, text: str, words: list[str], near: Spot) -> float:
        cost = min(metres(near, p.at) / 1000, 15) * 0.25
        padded = f" {p.key} "
        if p.key == text:
            cost -= 8
        elif p.key.startswith(text):
            cost -= 5
        elif f" {text}" in padded:
            cost -= 3
        if p.kind in BIG_KINDS:
            cost -= 2.5
        if p.level == "exact":
            cost -= 1.5
        if all(w in p.words for w in words):
            cost -= 1.5
        return cost + 0.25 * abs(len(p.key.split()) - len(words))

    def search(self, query: str, near: Spot, limit: int = 8) -> list[Found]:
        text = expand(fold(query))
        if not re.search(r"[a-z0-9]", text):
            return []
        places = self.named(text, near, limit)
        streets = self.addresses(text, near, fuzzy=not places)
        numbered = bool(split_address(text)[0]) and bool(streets)
        strong = [p for p in places if expand(fold(p.name)).startswith(text)]
        if self._named_road(text) and text not in self.landmarks:
            order = [*streets[:1], *strong[:3], *streets[1:3], *places]
        elif numbered:
            sure = [p for p in strong[:1] if p.level == "exact" or streets[0].level != "exact"]
            order = [*sure, *streets[:4], *places]
        else:
            order = [*strong[:3], *streets[:3], *places, *streets[3:]]
        out: list[Found] = []
        for f in order:
            at = Spot(f.lat, f.lng)
            if not any(
                fold(f.name) == fold(o.name)
                and (metres(at, Spot(o.lat, o.lng)) < 300 or (f.address and f.address == o.address))
                for o in out
            ):
                out.append(f)
        return out[:limit]

    def reverse(self, at: Spot) -> Found | None:
        best: tuple[float, Found] | None = None
        for key, houses in self.houses.items():
            for h in houses:
                if h.is_alley or abs(h.at.lat - at.lat) > 0.0004 or abs(h.at.lng - at.lng) > 0.0004:
                    continue
                far = metres(at, h.at)
                if far <= REVERSE_M and (best is None or far < best[0]):
                    level: Level = "exact" if far <= REVERSE_EXACT_M else "near"
                    name = title(h.trail, False, self.label[key])
                    best = (far, Found(name, h.ward, h.at.lat, h.at.lng, level))
        return best[1] if best else None


def spot_of(x: House | tuple[Spot, str]) -> Spot:
    return x.at if isinstance(x, House) else x[0]


def middle(spots: list[Spot]) -> Spot:
    return Spot(sum(s.lat for s in spots) / len(spots), sum(s.lng for s in spots) / len(spots))


def digits(part: str) -> int:
    m = re.match(r"\d+", part)
    return int(m[0]) if m else 0


def between(row: list[House], number: str, depth: int) -> tuple[Spot, str, Level] | None:
    n = digits(number)
    level: Level = "near"
    side = sorted((digits(h.trail[depth]), h) for h in row if (digits(h.trail[depth]) - n) % 2 == 0)
    low = next((x for x in reversed(side) if x[0] <= n), None)
    high = next((x for x in side if x[0] >= n), None)
    if low and high:
        gap = high[0] - low[0]
        part = (n - low[0]) / gap if gap else 0.0
        a, b = low[1].at, high[1].at
        if gap and (gap > NEAR_GAP or metres(a, b) > CLOSE_M):
            level = "street"
        ward = (low if part < 0.5 else high)[1].ward
        return Spot(a.lat + (b.lat - a.lat) * part, a.lng + (b.lng - a.lng) * part), ward, level
    one = low or high
    if one and abs(one[0] - n) <= NEAR_GAP:
        return one[1].at, one[1].ward, "near" if abs(one[0] - n) <= CLOSE_NUMBERS else "street"
    return None


def title(trail: Trail, alley_only: bool, road: str) -> str:
    parts = [p.upper() for p in trail]
    if alley_only:
        return f"Kiệt {'/'.join(parts)} {road}"
    return f"{'K' if len(parts) > 1 else ''}{'/'.join(parts)} {road}"


def expand(text: str) -> str:
    return " ".join(ALIASES.get(w, w) for w in text.split())


@lru_cache(maxsize=1)
def get_index() -> Index:
    return Index()
