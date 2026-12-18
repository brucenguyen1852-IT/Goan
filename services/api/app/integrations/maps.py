"""Maps Directions / Distance Matrix (SPEC 4.3, 7.2) — interface chuẩn + fallback Haversine cho MVP."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal

from app.core.geo import haversine_km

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
    """Fallback MVP: đường chim bay × hệ số đường bộ. polyline chỉ gồm 2 điểm đầu-cuối."""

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
    """Đường bộ thật qua OSRM (dữ liệu OpenStreetMap). Lỗi mạng hay hết giờ → rơi về Haversine.

    Mặc định trỏ tới máy chủ demo công cộng của OSRM — đủ cho chạy thử, KHÔNG dùng cho vận hành thật
    (giới hạn lượt gọi, không cam kết). Vận hành thật: tự dựng OSRM với bản đồ Việt Nam hoặc dùng Goong.
    """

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
        except Exception:
            return await self.fallback.get_route(origin_lat, origin_lng, dest_lat, dest_lng)
        coords = route["geometry"]["coordinates"]  # [lng, lat]
        step = max(1, len(coords) // 300)
        pts = coords[::step]
        if pts[-1] != coords[-1]:
            pts.append(coords[-1])
        polyline = ";".join(f"{lat:.5f},{lng:.5f}" for lng, lat in pts)
        distance = (Decimal(str(route["distance"])) / Decimal(1000)).quantize(Decimal("0.01"))
        # OSRM tính theo tốc độ ô tô thông thoáng; cộng 25% cho đèn đỏ, giờ tối nội đô.
        minutes = max(int(route["duration"] * 1.25 / 60 + 0.5), 1)
        return RouteResult(distance_km=distance, duration_minutes=minutes, polyline=polyline)

    async def distance_km(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> Decimal:
        return (await self.get_route(origin_lat, origin_lng, dest_lat, dest_lng)).distance_km


class GoogleMapsProvider(MapsProvider):
    """TODO: tích hợp Google Directions + Distance Matrix khi có ngân sách (SPEC 4.3)."""

    async def get_route(self, *args, **kwargs) -> RouteResult:
        raise NotImplementedError("Chưa tích hợp Google Maps")

    async def distance_km(self, *args, **kwargs) -> Decimal:
        raise NotImplementedError("Chưa tích hợp Google Maps")


_provider: MapsProvider | None = None


def get_maps_provider() -> MapsProvider:
    """MAPS_PROVIDER=osrm bật đường bộ thật; mặc định Haversine (test chạy không cần mạng)."""
    global _provider
    if _provider is None:
        from app.config import settings

        if settings.MAPS_PROVIDER == "osrm":
            _provider = OsrmMapsProvider(settings.OSRM_URL)
        else:
            _provider = HaversineMapsProvider()
    return _provider


def set_maps_provider(provider: MapsProvider) -> None:
    global _provider
    _provider = provider
