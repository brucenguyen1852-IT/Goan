import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Phase = Literal["pickup", "dropoff"]
FUEL_LEVELS = ("empty", "1/4", "1/2", "3/4", "full")


class HandoverSubmit(BaseModel):
    phase: Phase
    photo_keys: list[str] = Field(min_length=1, max_length=20)
    odometer_km: int | None = Field(default=None, ge=0, le=2_000_000)
    fuel_level: str | None = None
    belongings: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=500)

    @field_validator("fuel_level")
    @classmethod
    def _fuel(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        if v not in FUEL_LEVELS:
            raise ValueError("Mức xăng không hợp lệ")
        return v


class HandoverOut(BaseModel):
    phase: Phase
    photo_urls: list[str]
    odometer_km: int | None
    fuel_level: str | None
    belongings: str | None
    note: str | None
    submitted_at: datetime
    rider_status: str
    rider_note: str | None
    rider_responded_at: datetime | None


class HandoverRespond(BaseModel):
    agree: bool
    note: str | None = Field(default=None, max_length=500)


class PhotoUploadOut(BaseModel):
    key: str
    url: str


class SosRequest(BaseModel):
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    note: str | None = Field(default=None, max_length=500)
    emergency_phone: str | None = Field(default=None, max_length=20)


class SosOut(BaseModel):
    alert_id: uuid.UUID
    status: str
    share_url: str | None
    emergency_notified: bool


class ShareLinkOut(BaseModel):
    url: str
