import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal

from app.core import alerts
from app.core.geo import haversine_km
from app.integrations import google_maps

logger = logging.getLogger("goan.maps")

ROAD_DISTANCE_FACTOR = Decimal("1.30")
AVG_CITY_SPEED_KMH = Decimal("25")


@dataclass
class RouteResult:
    distance_km: Decimal
    duration_minutes: int
    polyline: str


class MapsProvider(ABC):
    @abstractmethod
    async def get_route(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> RouteResult: ...

    @abstractmethod
    async def distance_km(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> Decimal: ...


class HaversineMapsProvider(MapsProvider):
    async def get_route(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> RouteResult:
        straight = haversine_km(origin_lat, origin_lng, dest_lat, dest_lng)
        distance = (straight * ROAD_DISTANCE_FACTOR).quantize(Decimal("0.01"))
        minutes = max(int((distance / AVG_CITY_SPEED_KMH * Decimal("60")).to_integral_value()), 1)
        polyline = f"{origin_lat},{origin_lng};{dest_lat},{dest_lng}"
        return RouteResult(distance_km=distance, duration_minutes=minutes, polyline=polyline)

    async def distance_km(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> Decimal:
        return (
            haversine_km(origin_lat, origin_lng, dest_lat, dest_lng) * ROAD_DISTANCE_FACTOR
        ).quantize(Decimal("0.01"))


class OsrmMapsProvider(MapsProvider):
    def __init__(self, base_url: str, timeout: float = 3.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.fallback = HaversineMapsProvider()

    async def get_route(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> RouteResult:
        import httpx

        url = f"{self.base_url}/route/v1/driving/{origin_lng},{origin_lat};{dest_lng},{dest_lat}"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.get(url, params={"overview": "full", "geometries": "geojson"})
                r.raise_for_status()
                route = r.json()["routes"][0]
        except Exception as exc:
            logger.warning("osrm_fallback kind=%s", type(exc).__name__)
            alerts.report(exc, "tính đường đi: máy chủ bản đồ không trả lời, đang ước lượng")
            return await self.fallback.get_route(origin_lat, origin_lng, dest_lat, dest_lng)
        coords = route["geometry"]["coordinates"]
        step = max(1, len(coords) // 300)
        pts = coords[::step]
        if pts[-1] != coords[-1]:
            pts.append(coords[-1])
        polyline = ";".join(f"{lat:.5f},{lng:.5f}" for lng, lat in pts)
        distance = (Decimal(str(route["distance"])) / Decimal(1000)).quantize(Decimal("0.01"))
        minutes = max(int(route["duration"] * 1.25 / 60 + 0.5), 1)
        return RouteResult(distance_km=distance, duration_minutes=minutes, polyline=polyline)

    async def distance_km(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> Decimal:
        return (await self.get_route(origin_lat, origin_lng, dest_lat, dest_lng)).distance_km


class GoogleMapsProvider(MapsProvider):
    def __init__(self, fallback: MapsProvider) -> None:
        self.fallback = fallback

    async def get_route(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> RouteResult:
        start, end = (origin_lat, origin_lng), (dest_lat, dest_lng)
        if way := await google_maps.route(start, end, "quote"):
            return RouteResult(way.distance_km, way.duration_minutes, way.polyline)
        spare = await self.fallback.get_route(*start, *end)
        await google_maps.keep_fallback(
            start,
            end,
            google_maps.Way(spare.distance_km, spare.duration_minutes, spare.polyline),
        )
        return spare

    async def distance_km(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> Decimal:
        return (await self.get_route(origin_lat, origin_lng, dest_lat, dest_lng)).distance_km


_provider: MapsProvider | None = None


def get_maps_provider() -> MapsProvider:
    global _provider
    if _provider is None:
        from app.config import settings

        if settings.MAPS_PROVIDER == "osrm":
            _provider = OsrmMapsProvider(settings.OSRM_URL)
        elif google_maps.enabled():
            _provider = GoogleMapsProvider(OsrmMapsProvider(settings.OSRM_URL))
        else:
            _provider = HaversineMapsProvider()
    return _provider


def get_drawing_provider() -> MapsProvider:
    provider = get_maps_provider()
    return provider.fallback if isinstance(provider, GoogleMapsProvider) else provider
