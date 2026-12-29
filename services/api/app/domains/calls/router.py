import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user, get_redis, require_permission
from app.domains.calls import service
from app.domains.calls.schemas import CallOut, EndCallIn, SdpIn
from app.domains.iam.models import StaffUser
from app.domains.trips import repository as trips_repo
from app.domains.users.models import User

router = APIRouter(prefix="/calls", tags=["calls"])
ops_router = APIRouter(prefix="/ops/calls", tags=["ops-calls"])
_caller = require_permission("driver:profile:approve")


def host_of(request: Request) -> str:
    return request.url.hostname or "localhost"


@router.post("/trips/{trip_id}", response_model=CallOut)
async def start_call(
    trip_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> CallOut:
    """Gọi người bên kia của chuyến. Bên kia cũng đang gọi mình thì trả về chính cuộc đó."""
    trip = await trips_repo.get_trip(db, trip_id)
    return await service.start(db, redis, trip, user, host_of(request))


@router.get("/incoming", response_model=CallOut | None)
async def incoming_call(
    request: Request,
    video: bool = Query(
        default=False,
        description="App nghe được cuộc gọi video; app cũ không gửi thì không đổ chuông",
    ),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> CallOut | None:
    return await service.incoming(db, redis, user, host_of(request), video)


@router.get("/{call_id}", response_model=CallOut)
async def get_call(
    call_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> CallOut:
    return await service.get(db, redis, call_id, user.id, host_of(request))


@router.post("/{call_id}/answer", response_model=CallOut)
async def answer_call(
    call_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> CallOut:
    return await service.answer(db, redis, call_id, user, host_of(request))


@router.post("/{call_id}/sdp", status_code=status.HTTP_204_NO_CONTENT)
async def send_call_sdp(
    call_id: uuid.UUID,
    payload: SdpIn,
    user: User = Depends(get_current_user),
    redis: Redis = Depends(get_redis),
) -> None:
    await service.set_sdp(redis, call_id, user.id, payload.sdp)


@router.post("/{call_id}/end", status_code=status.HTTP_204_NO_CONTENT)
async def end_call(
    call_id: uuid.UUID,
    payload: EndCallIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> None:
    """Gác máy, từ chối, hoặc báo không nối được. Gọi lại nhiều lần vẫn an toàn."""
    await service.end(db, redis, call_id, user.id, payload.failed)


@ops_router.get("/{call_id}", response_model=CallOut)
async def ops_get_call(
    call_id: uuid.UUID,
    request: Request,
    staff: StaffUser = Depends(_caller),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> CallOut:
    return await service.get(db, redis, call_id, staff.id, host_of(request))


@ops_router.post("/{call_id}/sdp", status_code=status.HTTP_204_NO_CONTENT)
async def ops_send_call_sdp(
    call_id: uuid.UUID,
    payload: SdpIn,
    staff: StaffUser = Depends(_caller),
    redis: Redis = Depends(get_redis),
) -> None:
    await service.set_sdp(redis, call_id, staff.id, payload.sdp)


@ops_router.post("/{call_id}/end", status_code=status.HTTP_204_NO_CONTENT)
async def ops_end_call(
    call_id: uuid.UUID,
    payload: EndCallIn,
    staff: StaffUser = Depends(_caller),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> None:
    """Nhân viên gác máy, hoặc trình duyệt báo không nối được."""
    await service.end(db, redis, call_id, staff.id, payload.failed)
