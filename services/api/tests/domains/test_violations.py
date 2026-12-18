"""Tài xế xem vi phạm của mình và khiếu nại: mở ticket CSKH, không khiếu nại hai lần."""

from decimal import Decimal

import pytest

from app.core.constants import FraudDetectedBy, FraudSeverity, FraudType
from app.core.exceptions import ConflictError, NotFoundError
from app.domains.fraud import driver_router
from app.domains.fraud.models import FraudIncident
from tests.conftest import create_driver


async def test_xem_va_khieu_nai_vi_pham(db):
    driver, profile = await create_driver(db)
    other, _ = await create_driver(db, phone="0900000099")
    incident = FraudIncident(
        driver_id=driver.id,
        fraud_type=FraudType.ROUTE_DEVIATION,
        detected_by=FraudDetectedBy.SYSTEM,
        severity=FraudSeverity.WARNING,
        penalty_amount=Decimal("50000"),
        details={},
    )
    db.add(incident)
    await db.commit()

    listing = await driver_router.my_violations(driver=driver, profile=profile, db=db)
    assert listing.items[0].title.startswith("Chạy vòng") and listing.items[0].appeal_status is None

    with pytest.raises(NotFoundError):
        await driver_router.appeal_violation(
            incident.id,
            driver_router.AppealRequest(reason="Khách yêu cầu đi đường khác"),
            driver=other,
            db=db,
        )

    out = await driver_router.appeal_violation(
        incident.id,
        driver_router.AppealRequest(reason="Khách yêu cầu đi đường khác vì kẹt xe"),
        driver=driver,
        db=db,
    )
    assert out.appeal_status == "submitted" and out.appeal_ticket_code
    with pytest.raises(ConflictError):
        await driver_router.appeal_violation(
            incident.id,
            driver_router.AppealRequest(reason="Gửi lại lần nữa cho chắc"),
            driver=driver,
            db=db,
        )
