import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import TERMINAL_TRIP_STATUSES
from app.core.exceptions import NotFoundError
from app.database import get_db
from app.deps import (
    get_current_admin,
    get_current_driver,
    get_current_rider,
    get_current_user,
    get_login,
    get_redis,
)
from app.domains.fraud import private_deals
from app.domains.matching import service as matching_service
from app.domains.trips import errands, live_card
from app.domains.trips import events as trip_events
from app.domains.trips import repository as trips_repo
from app.domains.trips import service as trips_service
from app.domains.trips.models import Trip
from app.domains.trips.schemas import (
    ArrivedRequest,
    AssignDriverRequest,
    CancelTripRequest,
    CompleteTripRequest,
    CompleteTripResponse,
    GpsPing,
    GpsPointOut,
    LiveActivityRequest,
    MeetCodeOut,
    PassengerOut,
    PaymentDueRequest,
    PrivateDealReport,
    RateTripRequest,
    RateTripResponse,
    TripContactOut,
    TripCreate,
    TripCreateResponse,
    TripEventOut,
    TripOut,
    TripRatingOut,
    VerifyPinRequest,
    VerifyQrRequest,
)
from app.domains.users.models import User

logger = logging.getLogger("goan.trips")

router = APIRouter(prefix="/trips", tags=["trips"])

DRIVER_ONLY = {"driver_payout", "escrow_deducted"}


def _out(trip: Trip, viewer: User) -> TripOut:
    out = TripOut.model_validate(trip)
    if viewer.id == trip.rider_id:
        out.driver_payout = None
        out.platform_commission = None
    elif viewer.id != trip.driver_id or trip.status in TERMINAL_TRIP_STATUSES:
        out.passenger_phone = None
    if viewer.id != trip.rider_id and (
        viewer.id != trip.driver_id or trip.status not in trips_service.ACTIVE_TRIP_STATUSES
    ):
        out.key_spot = None
    return out


@router.post("", response_model=TripCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_trip(
    payload: TripCreate,
    rider: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> TripCreateResponse:
    trip, estimate = await trips_service.create_trip(db, rider, payload)
    if not trips_service.is_future_scheduled(trip):
        await matching_service.start_matching(db, redis, trip)
    return TripCreateResponse(trip=TripOut.model_validate(trip), estimate=estimate)


@router.get("", response_model=list[TripOut])
async def list_my_trips(
    limit: int = Query(20, ge=1, le=100),
    before: datetime | None = Query(
        None, description="Chỉ lấy chuyến đặt trước mốc này (phân trang)"
    ),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TripOut]:
    """Lịch sử chuyến của chính người gọi — khách thấy chuyến mình đặt, tài xế thấy chuyến mình chạy."""
    trips = await trips_repo.list_trips_for_user(db, user.id, limit=limit, before=before)
    return [_out(t, user) for t in trips]


@router.get("/driving", response_model=TripOut | None)
async def my_driving_trip(
    driver: User = Depends(get_current_driver), db: AsyncSession = Depends(get_db)
) -> TripOut | None:
    """Chuyến tài xế đang chạy, hoặc null. App hỏi mỗi lần mở lại để đưa tài xế về đúng chuyến.

    Không dò trong lịch sử: chuyến hẹn trước có thể đặt từ cả tuần, nằm sau nhiều chuyến mới hơn.
    """
    trip = await trips_repo.get_driving_trip(db, driver.id)
    return _out(trip, driver) if trip is not None else None


@router.get("/queued", response_model=TripOut | None)
async def my_queued_trip(
    driver: User = Depends(get_current_driver), db: AsyncSession = Depends(get_db)
) -> TripOut | None:
    """Chuyến tài xế đã nhận trước, chờ xong chuyến đang chạy mới đi đón. Không có thì null."""
    trip = await trips_repo.get_queued_trip(db, driver.id)
    return _out(trip, driver) if trip is not None else None


@router.get("/{trip_id}", response_model=TripOut)
async def get_trip(
    trip_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TripOut:
    trip = await trips_service.get_trip_for_user(db, trip_id, user)
    return _out(trip, user)


@router.get("/{trip_id}/contact", response_model=TripContactOut)
async def trip_contact(
    trip_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TripContactOut:
    """Người ở đầu bên kia: khách xem tài xế, tài xế xem khách. Số điện thoại chỉ có khi đang đi."""
    trip = await trips_service.get_trip_for_user(db, trip_id, user)
    return await trips_service.contact_card(db, trip, user)


@router.get("/{trip_id}/driver-location")
async def trip_driver_location(
    trip_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Vị trí mới nhất của tài xế chuyến này (fallback HTTP cho event `driver_location`).

    Tài xế còn đang chở khách khác thì chỉ trả số phút ước tính, không trả vị trí."""
    from app.domains.users import repository as users_repo

    trip = await trips_service.get_trip_for_user(db, trip_id, user)
    if trip.driver_id is None or trip.status not in trips_service.ACTIVE_TRIP_STATUSES:
        return {"lat": None, "lng": None}
    profile = await users_repo.get_driver_profile_by_user(db, trip.driver_id)
    if profile is None:
        return {"lat": None, "lng": None}
    if trip.queued:
        running = await trips_repo.get_driving_trip(db, trip.driver_id)
        eta = (
            matching_service.queued_eta_minutes(profile, running, trip)
            if running is not None and running.id != trip.id
            else None
        )
        return {"lat": None, "lng": None, "eta_minutes": eta}
    card = await live_card.peek(trip.id) if user.id == trip.rider_id else None
    return {"lat": profile.current_lat, "lng": profile.current_lng, **live_card.eta_of(card)}


@router.post("/{trip_id}/live-activity", response_model=dict[str, str] | None)
async def open_live_activity(
    trip_id: uuid.UUID,
    payload: LiveActivityRequest,
    rider: User = Depends(get_current_rider),
    login: str | None = Depends(get_login),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str] | None:
    """Nội dung thẻ chuyến cho Live Activity trên iPhone; `token` để máy chủ tự cập nhật. `null` là chưa có gì để hiện."""
    trip = await trips_service.get_trip_for_user(db, trip_id, rider)
    return await live_card.open_activity(db, trip, payload.token, login)


@router.post("/{trip_id}/cancel", response_model=TripOut)
async def cancel_trip(
    trip_id: uuid.UUID,
    payload: CancelTripRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> TripOut:
    """Khách huỷ thì chuyến dừng. Tài xế huỷ khi chưa tới nơi thì chuyến được chuyển cho người khác."""
    trip = await trips_service.get_trip_for_user(db, trip_id, user)
    if trips_service.can_rematch_after_driver_cancel(trip, user):
        trip = await matching_service.release_by_driver(db, redis, trip, user.id, payload.reason)
    else:
        trip = await trips_service.cancel_trip(db, trip, user, payload.reason, redis=redis)
        if trip.driver_id is not None:
            await matching_service.wake_next(db, redis, trip.driver_id)
    return _out(trip, user)


@router.post("/{trip_id}/report-private-deal", status_code=204, response_model=None)
async def report_private_deal(
    trip_id: uuid.UUID,
    payload: PrivateDealReport,
    rider: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Khách báo tài xế rủ huỷ app để đi riêng. Vào hàng chờ người xem, không tự phạt."""
    trip = await trips_service.get_trip_for_user(db, trip_id, rider)
    await private_deals.report_by_rider(db, trip, rider, payload.note)


@router.post("/{trip_id}/verify-qr", response_model=TripOut)
async def verify_qr(
    trip_id: uuid.UUID,
    payload: VerifyQrRequest,
    rider: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> TripOut:
    """Khách quét mã của tài xế ngay khi gặp. Đúng mã thì tài xế mới chụp ảnh xe và chạy được."""
    trip = await trips_service.get_trip_for_user(db, trip_id, rider)
    trip = await trips_service.verify_qr(
        db, trip, rider, payload.qr_token, rider_lat=payload.lat, rider_lng=payload.lng
    )
    return TripOut.model_validate(trip)


@router.post("/{trip_id}/verify-pin", response_model=TripOut)
async def verify_passenger_pin(
    trip_id: uuid.UUID,
    payload: VerifyPinRequest,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> TripOut:
    """Chuyến đặt hộ: tài xế nhập mã PIN người đi đọc cho, xong mới chụp ảnh xe và chạy được."""
    trip = await trips_service.get_trip_for_user(db, trip_id, driver)
    trip = await trips_service.verify_passenger_pin(
        db, trip, driver, payload.pin, lat=payload.lat, lng=payload.lng
    )
    return TripOut.model_validate(trip)


@router.get("/{trip_id}/passenger", response_model=PassengerOut)
async def trip_passenger(
    trip_id: uuid.UUID,
    rider: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> PassengerOut:
    """Người đặt hộ xem lại người đi và mã PIN (để đọc qua điện thoại nếu người đi không nhận SMS)."""
    trip = await trips_service.get_trip_for_user(db, trip_id, rider)
    if trip.rider_id != rider.id:
        raise NotFoundError("Không tìm thấy chuyến")
    active = trip.status in trips_service.ACTIVE_TRIP_STATUSES
    return PassengerOut(
        passenger_name=trip.passenger_name,
        passenger_phone=trip.passenger_phone,
        pin=trip.passenger_pin if active else None,
    )


@router.post("/{trip_id}/payment-due", response_model=TripOut)
async def payment_due(
    trip_id: uuid.UUID,
    payload: PaymentDueRequest,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> TripOut:
    """Đã tới nơi: chốt số tiền khách phải trả (`amount_due`). Kết thúc chuyến sẽ tính đúng số này."""
    trip = await trips_service.get_trip_for_user(db, trip_id, driver)
    trip = await trips_service.payment_due(
        db, trip, driver, lat=payload.lat, lng=payload.lng, far_reason=payload.far_reason
    )
    return TripOut.model_validate(trip)


@router.delete("/{trip_id}/payment-due", response_model=TripOut)
async def resume_trip(
    trip_id: uuid.UUID,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> TripOut:
    """Chưa tới nơi, chạy tiếp: bỏ số tiền đã chốt."""
    trip = await trips_service.get_trip_for_user(db, trip_id, driver)
    return TripOut.model_validate(await trips_service.resume_trip(db, trip, driver))


@router.post("/{trip_id}/complete", response_model=CompleteTripResponse)
async def complete_trip(
    trip_id: uuid.UUID,
    payload: CompleteTripRequest,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> CompleteTripResponse:
    trip = await trips_service.get_trip_for_user(db, trip_id, driver)
    result = await trips_service.complete_trip(
        db,
        trip,
        driver,
        lat=payload.lat,
        lng=payload.lng,
        far_reason=payload.far_reason,
        idempotency_key=payload.idempotency_key,
    )
    response = CompleteTripResponse(
        trip=_out(result.trip, driver),
        fare=result.fare,
        driver_actual_payout=result.driver_actual_payout,
        escrow_deducted=result.escrow_deducted,
        route_deviation_detected=result.route_deviation_detected,
    )
    try:
        await matching_service.wake_next(db, redis, driver.id)
    except Exception:
        logger.exception("chain_wake_failed")
    return response


@router.get("/{trip_id}/meet-code", response_model=MeetCodeOut)
async def trip_meet_code(
    trip_id: uuid.UUID,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> MeetCodeOut:
    """Mã QR của chuyến đang đón. Máy tài xế mất mã (cài lại app, đổi máy) thì lấy lại ở đây."""
    trip = await trips_service.get_trip_for_user(db, trip_id, driver)
    return MeetCodeOut(qr_token=await trips_service.meet_code(db, trip, driver))


@router.get("/{trip_id}/gps-history", response_model=list[GpsPointOut])
async def gps_history(
    trip_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[GpsPointOut]:
    trip = await trips_service.get_trip_for_user(db, trip_id, user)
    points = await trips_repo.list_gps_logs(db, trip.id)
    return [GpsPointOut.model_validate(p) for p in points]


@router.post("/{trip_id}/gps-ping", status_code=status.HTTP_204_NO_CONTENT)
async def gps_ping(
    trip_id: uuid.UUID,
    payload: GpsPing,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> None:
    trip = await trips_service.get_trip_for_user(db, trip_id, driver)
    await trips_service.record_gps_ping(
        db, trip, driver, payload.lat, payload.lng, payload.recorded_at, payload.sent_at
    )


@router.post("/{trip_id}/arrived", response_model=TripOut)
async def driver_arrived(
    trip_id: uuid.UUID,
    payload: ArrivedRequest,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> TripOut:
    """Tài xế báo đã tới điểm đón.

    Không có mốc này thì app khách hiển thị "tài xế đã đến" ngay lúc tài xế mới nhận chuyến
    và còn cách vài km.
    """
    trip = await trips_service.get_trip_for_user(db, trip_id, driver)
    trip = await trips_service.mark_driver_arrived(db, trip, driver, payload.lat, payload.lng)
    return TripOut.model_validate(trip)


@router.post("/{trip_id}/errand/arrived", response_model=TripOut)
async def errand_arrived(
    trip_id: uuid.UUID,
    payload: ArrivedRequest,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> TripOut:
    """Đưa xe đi việc: tài xế báo đã tới nơi làm việc, bắt đầu tính phút chờ."""
    trip = await trips_service.get_trip_for_user(db, trip_id, driver)
    trip = await errands.mark_arrived(db, trip, driver, payload.lat, payload.lng)
    return TripOut.model_validate(trip)


@router.post("/{trip_id}/errand/done", response_model=TripOut)
async def errand_done(
    trip_id: uuid.UUID,
    payload: ArrivedRequest,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> TripOut:
    """Đưa xe đi việc: xong việc, chốt phí chờ và đưa xe về."""
    trip = await trips_service.get_trip_for_user(db, trip_id, driver)
    trip = await errands.mark_done(db, trip, driver, payload.lat, payload.lng)
    return TripOut.model_validate(trip)


@router.post("/{trip_id}/prepaid", response_model=TripOut)
async def trip_prepaid(
    trip_id: uuid.UUID,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> TripOut:
    """Sạc qua đêm: tài xế xác nhận đã nhận đủ tiền của khách trước khi lấy xe đi."""
    trip = await trips_service.get_trip_for_user(db, trip_id, driver)
    return _out(await errands.mark_prepaid(db, trip, driver), driver)


@router.post("/{trip_id}/rate", response_model=RateTripResponse)
async def rate_trip(
    trip_id: uuid.UUID,
    payload: RateTripRequest,
    rider: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> RateTripResponse:
    """Khách đánh giá tài xế — bước cuối vòng đời chuyến, đưa chuyến sang trạng thái `rated`."""
    trip = await trips_service.get_trip_for_user(db, trip_id, rider)
    rating, profile = await trips_service.rate_trip(db, trip, rider, payload.stars, payload.comment)
    _, total = await trips_repo.driver_rating_stats(db, rating.driver_id)
    return RateTripResponse(
        rating=TripRatingOut.model_validate(rating),
        driver_rating_avg=profile.rating_avg,
        driver_total_ratings=total,
    )


@router.post("/{trip_id}/retry-matching", response_model=TripOut)
async def retry_matching(
    trip_id: uuid.UUID,
    rider: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> TripOut:
    """Tìm lại tài xế cho chuyến `no_driver_found`, giữ nguyên chuyến cũ.

    Đặt lại từ đầu sẽ tạo chuyến mới và mất liên kết với đối tác (QR nhà hàng) của lần đặt đầu.
    """
    trip = await trips_service.get_trip_for_user(db, trip_id, rider)
    trip = await matching_service.retry_matching(db, redis, trip, rider.id)
    return TripOut.model_validate(trip)


@router.get("/{trip_id}/events", response_model=list[TripEventOut])
async def trip_timeline(
    trip_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TripEventOut]:
    """Dòng thời gian đầy đủ của chuyến — thứ CSKH mở ra khi khách khiếu nại."""
    trip = await trips_service.get_trip_for_user(db, trip_id, user)
    rows = await trip_events.list_for_trip(db, trip.id)
    events = [TripEventOut.model_validate(r) for r in rows]
    if user.id == trip.rider_id:
        for e in events:
            e.payload = {k: v for k, v in e.payload.items() if k not in DRIVER_ONLY}
    return events


ops_router = APIRouter(prefix="/ops/trips", tags=["ops"])


@ops_router.post("/{trip_id}/assign-driver", response_model=TripOut)
async def ops_assign_driver(
    trip_id: uuid.UUID,
    payload: AssignDriverRequest,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> TripOut:
    """Gán tài xế thủ công khi matching tự động không ra kết quả.

    Bỏ qua bước gửi offer nhưng vẫn đi đúng state machine, và ghi rõ người thao tác cùng
    lý do vào dòng thời gian của chuyến.
    """
    trip = await trips_repo.get_trip(db, trip_id)
    if trip is None:
        raise NotFoundError("Không tìm thấy chuyến")
    trip = await matching_service.assign_driver_manually(
        db, redis, trip, payload.driver_id, admin.id, payload.reason
    )
    return _out(trip, admin)


@ops_router.post("/{trip_id}/cancel", response_model=TripOut)
async def ops_cancel_trip(
    trip_id: uuid.UUID,
    payload: CancelTripRequest,
    admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> TripOut:
    """CSKH huỷ hộ khi khách gọi tổng đài hoặc tài xế mất liên lạc.

    Bắt buộc có lý do. Không tính phí huỷ cho khách — nếu tính thì mọi cuộc gọi tổng đài
    đều thành một khoản tranh chấp.
    """
    trip = await trips_repo.get_trip(db, trip_id)
    if trip is None:
        raise NotFoundError("Không tìm thấy chuyến")
    trip = await trips_service.cancel_trip(db, trip, admin, payload.reason, on_behalf_of_ops=True)
    return _out(trip, admin)
