import uuid

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_driver, get_current_rider, get_current_user
from app.domains.safety import service
from app.domains.safety.schemas import (
    HandoverOut,
    HandoverRespond,
    HandoverSubmit,
    Phase,
    PhotoUploadOut,
    ShareLinkOut,
    SosOut,
    SosRequest,
)
from app.domains.trips import service as trips_service
from app.domains.users.models import User

router = APIRouter(prefix="/trips", tags=["safety"])


@router.post(
    "/{trip_id}/handover/photos", response_model=PhotoUploadOut, status_code=status.HTTP_201_CREATED
)
async def upload_handover_photo(
    trip_id: uuid.UUID,
    file: UploadFile = File(...),
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> PhotoUploadOut:
    """Tải một ảnh biên bản (xe của khách). Lưu riêng tư, xem bằng link ký hạn 15 phút."""
    trip = await trips_service.get_trip_for_user(db, trip_id, driver)
    data = await file.read(10 * 1024 * 1024)
    key = await service.save_photo(trip, driver, file.content_type or "", data)
    return PhotoUploadOut(key=key, url=service.photo_url(key))


@router.post("/{trip_id}/handover", response_model=HandoverOut)
async def submit_handover(
    trip_id: uuid.UUID,
    payload: HandoverSubmit,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> HandoverOut:
    """Lập biên bản nhận xe trước khi bắt đầu. Lúc trả xe không bắt buộc nữa, còn nhận từ app cũ."""
    trip = await trips_service.get_trip_for_user(db, trip_id, driver)
    return await service.submit_handover(db, trip, driver, payload)


@router.get("/{trip_id}/handover", response_model=list[HandoverOut])
async def get_handovers(
    trip_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[HandoverOut]:
    trip = await trips_service.get_trip_for_user(db, trip_id, user)
    return await service.list_handovers(db, trip, user)


@router.post("/{trip_id}/handover/{phase}/respond", response_model=HandoverOut)
async def respond_handover(
    trip_id: uuid.UUID,
    phase: Phase,
    payload: HandoverRespond,
    rider: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> HandoverOut:
    """Khách xác nhận biên bản hoặc khiếu nại (mở phiếu hỗ trợ)."""
    trip = await trips_service.get_trip_for_user(db, trip_id, rider)
    return await service.respond_handover(db, trip, rider, phase, payload.agree, payload.note)


@router.post("/{trip_id}/sos", response_model=SosOut)
async def raise_sos(
    trip_id: uuid.UUID,
    payload: SosRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SosOut:
    """Bấm SOS: báo ngay về Console, mở phiếu khẩn, nhắn người liên hệ khẩn cấp kèm link theo dõi."""
    service.assert_rider_or_driver(user)
    trip = await trips_service.get_trip_for_user(db, trip_id, user)
    alert, link, notified = await service.raise_sos(
        db,
        trip,
        user,
        lat=payload.lat,
        lng=payload.lng,
        note=payload.note,
        emergency_phone=payload.emergency_phone,
    )
    return SosOut(
        alert_id=alert.id, status=alert.status, share_url=link, emergency_notified=notified
    )


@router.post("/{trip_id}/share-link", response_model=ShareLinkOut)
async def create_share_link(
    trip_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ShareLinkOut:
    """Link theo dõi chuyến trực tiếp cho người nhà (không cần cài app)."""
    trip = await trips_service.get_trip_for_user(db, trip_id, user)
    return ShareLinkOut(url=await service.create_share_link(db, trip, user))
