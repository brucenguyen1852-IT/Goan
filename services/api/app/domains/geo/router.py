from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict

from app.deps import get_current_user
from app.domains.geo.index import Level, Spot, get_index
from app.domains.users.models import User

router = APIRouter(prefix="/geo", tags=["geo"])

CENTER = (16.0544, 108.2022)


class PlaceFound(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str
    address: str
    lat: float
    lng: float
    level: Level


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
    """Số nhà gần điểm này nhất trong 30 mét, không có thì trả `null`."""
    found = get_index().reverse(Spot(lat, lng))
    return PlaceFound.model_validate(found) if found else None
