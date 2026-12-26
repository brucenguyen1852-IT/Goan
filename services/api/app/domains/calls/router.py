"""Gọi thoại trong app. Khách và tài xế dùng chung một bề mặt, quyền xét theo chuyến."""

import uuid

from fastapi import APIRouter, Depends, Request, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user, get_redis
from app.domains.calls import service
from app.domains.calls.schemas import CallOut, EndCallIn, SdpIn
from app.domains.trips import repository as trips_repo
from app.domains.users.models import User

router = APIRouter(prefix="/calls", tags=["calls"])


def _host(request: Request) -> str:
    """TURN chạy cùng máy với API, nên app đang gọi API ở đâu thì TURN ở đó (trừ khi đặt TURN_HOST)."""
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
    return await service.start(db, redis, trip, user, _host(request))


@router.get("/incoming", response_model=CallOut | None)
async def incoming_call(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> CallOut | None:
    return await service.incoming(db, redis, user, _host(request))


@router.get("/{call_id}", response_model=CallOut)
async def get_call(
    call_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> CallOut:
    return await service.get(db, redis, call_id, user, _host(request))


@router.post("/{call_id}/answer", response_model=CallOut)
async def answer_call(
    call_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> CallOut:
    return await service.answer(db, redis, call_id, user, _host(request))


@router.post("/{call_id}/sdp", status_code=status.HTTP_204_NO_CONTENT)
async def send_call_sdp(
    call_id: uuid.UUID,
    payload: SdpIn,
    user: User = Depends(get_current_user),
    redis: Redis = Depends(get_redis),
) -> None:
    await service.set_sdp(redis, call_id, user, payload.sdp)


@router.post("/{call_id}/end", status_code=status.HTTP_204_NO_CONTENT)
async def end_call(
    call_id: uuid.UUID,
    payload: EndCallIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> None:
    """Gác máy, từ chối, hoặc báo không nối được. Gọi lại nhiều lần vẫn an toàn."""
    await service.end(db, redis, call_id, user, payload.failed)
