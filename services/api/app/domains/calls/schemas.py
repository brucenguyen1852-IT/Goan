import uuid
from typing import Literal

from pydantic import BaseModel, Field


class IceServer(BaseModel):
    urls: list[str]
    username: str | None = None
    credential: str | None = None


class CallOut(BaseModel):
    id: uuid.UUID
    trip_id: uuid.UUID | None
    video: bool
    status: Literal["ringing", "active", "ended"]
    role: Literal["caller", "callee"]
    peer_name: str | None
    offer: str | None
    answer: str | None
    end_reason: str | None
    ring_seconds: int
    ice_servers: list[IceServer]


class SdpIn(BaseModel):
    sdp: str = Field(min_length=10, max_length=60_000)


class EndCallIn(BaseModel):
    failed: bool = Field(
        default=False, description="Không nối được (mất mạng, chưa cho dùng micro)"
    )
