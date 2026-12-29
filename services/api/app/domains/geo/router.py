from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict

from app.core.exceptions import AppError
from app.deps import get_current_user
from app.domains.geo.index import Level, Spot, get_index
from app.domains.users.models import User
from app.integrations import google_maps
from app.integrations.maps import RouteResult, get_drawing_provider

router = APIRouter(prefix="/geo", tags=["geo"])

CENTER = (16.0544, 108.2022)


class PlaceFound(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str
    address: str
    lat: float
    lng: float
    level: Level


class PlaceHint(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str
    address: str
    level: Level
    lat: float | None = None
    lng: float | None = None
    place_id: str | None = None
    distance_m: int | None = None


class PlaceSpot(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str
    lat: float
    lng: float
    level: Level


class RouteLine(BaseModel):
    distance_km: float
    duration_minutes: int
    polyline: str


SESSION = Query(pattern=r"^[A-Za-z0-9-]{16,64}$")
PLACE_ID = Query(pattern=r"^[A-Za-z0-9_-]{10,300}$")


async def find_hints(q: str, at: Spot, session: str, web: bool = False) -> list[PlaceHint]:
    own = get_index().search(q, at)
    wanted = google_maps.web_enabled() if web else google_maps.enabled()
    hints = (
        await google_maps.suggest(q, at.lat, at.lng, session, web)
        if wanted and len(q.strip()) >= 3
        else None
    )
    if not hints:
        return [PlaceHint.model_validate(f) for f in own]
    alleys = [f for f in own if f.level == "exact"] if google_maps.ALLEY.match(q) else []
    return [PlaceHint.model_validate(f) for f in [*alleys[:2], *hints]][:8]


async def find_spot(place_id: str, session: str, name: str, web: bool = False) -> PlaceSpot:
    found = await google_maps.place(place_id, session, name, web)
    if not found:
        raise AppError("Chưa lấy được vị trí này. Thử lại hoặc chọn trên bản đồ")
    return PlaceSpot.model_validate(found)


@router.get("/suggest", response_model=list[PlaceHint])
async def suggest_address(
    q: str = Query(min_length=1, max_length=160),
    session: str = SESSION,
    lat: float = Query(default=CENTER[0], ge=-90, le=90),
    lng: float = Query(default=CENTER[1], ge=-180, le=180),
    _: User = Depends(get_current_user),
) -> list[PlaceHint]:
    """Gợi ý địa chỉ khi đang gõ. Dòng có `place_id` chưa có toạ độ: lấy ở `/geo/place` với cùng `session`."""
    return await find_hints(q, Spot(lat, lng), session)


@router.get("/place", response_model=PlaceSpot)
async def place_spot(
    place_id: str = PLACE_ID,
    session: str = SESSION,
    name: str = Query(min_length=1, max_length=200),
    _: User = Depends(get_current_user),
) -> PlaceSpot:
    """Toạ độ của một gợi ý vừa chọn."""
    return await find_spot(place_id, session, name)


@router.get("/route", response_model=RouteLine)
async def route_line(
    from_lat: float = Query(ge=-90, le=90),
    from_lng: float = Query(ge=-180, le=180),
    to_lat: float = Query(ge=-90, le=90),
    to_lng: float = Query(ge=-180, le=180),
    _: User = Depends(get_current_user),
) -> RouteLine:
    """Đường đi để vẽ trên bản đồ và báo thời gian tới nơi, không dùng để tính tiền."""
    start, end = (from_lat, from_lng), (to_lat, to_lng)
    way: google_maps.Way | RouteResult | None = None
    if google_maps.enabled():
        way = await google_maps.route(start, end, "route")
    way = way or await get_drawing_provider().get_route(*start, *end)
    return RouteLine(
        distance_km=float(way.distance_km),
        duration_minutes=way.duration_minutes,
        polyline=way.polyline,
    )


@router.get("/search", response_model=list[PlaceFound])
async def search_address(
    q: str = Query(min_length=1, max_length=160),
    lat: float = Query(default=CENTER[0], ge=-90, le=90),
    lng: float = Query(default=CENTER[1], ge=-180, le=180),
    _: User = Depends(get_current_user),
) -> list[PlaceFound]:
    """Tìm địa chỉ, quán, toà nhà quanh Đà Nẵng. `level`: `exact` đúng số nhà, `near` suy từ nhà bên cạnh, `street` chỉ đúng tên đường."""
    return [PlaceFound.model_validate(f) for f in get_index().search(q, Spot(lat, lng))]


@router.get("/reverse", response_model=PlaceFound | None)
async def address_at(
    lat: float = Query(ge=-90, le=90),
    lng: float = Query(ge=-180, le=180),
    _: User = Depends(get_current_user),
) -> PlaceFound | None:
    """Số nhà gần điểm này nhất trong khoảng 40 mét, không có thì trả `null`."""
    if google_maps.enabled() and (hit := await google_maps.reverse(lat, lng)):
        return PlaceFound.model_validate(hit)
    found = get_index().reverse(Spot(lat, lng))
    return PlaceFound.model_validate(found) if found else None
