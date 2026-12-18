from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_driver
from app.domains.incentives import service
from app.domains.incentives.programs import PROGRAMS
from app.domains.users.models import User

router = APIRouter(prefix="/incentives", tags=["incentives"])


class ProgramOut(BaseModel):
    code: str
    title: str
    description: str
    period: str  # "day" | "week"
    period_key: str
    ends_at: datetime
    target_trips: int
    trips: int
    min_rating: float | None
    rating: float | None
    reward: Decimal
    achieved: bool
    awarded: bool


class AwardOut(BaseModel):
    program_code: str
    title: str
    period_key: str
    amount: Decimal
    created_at: datetime


class IncentivesOut(BaseModel):
    programs: list[ProgramOut]
    history: list[AwardOut]


@router.get("/me", response_model=IncentivesOut)
async def my_incentives(
    driver: User = Depends(get_current_driver), db: AsyncSession = Depends(get_db)
) -> IncentivesOut:
    """Tiến độ các chương trình thưởng kỳ hiện tại và lịch sử thưởng đã nhận."""
    titles = {p.code: p.title for p in PROGRAMS}
    progress = await service.progress(db, driver.id)
    return IncentivesOut(
        programs=[
            ProgramOut(
                code=p.program.code,
                title=p.program.title,
                description=p.program.description,
                period="day" if p.program.kind == "daily_trips" else "week",
                period_key=p.period.key,
                ends_at=p.period.end,
                target_trips=p.program.target_trips,
                trips=p.trips,
                min_rating=p.program.min_rating,
                rating=round(p.rating, 2) if p.rating is not None else None,
                reward=p.program.reward,
                achieved=p.achieved,
                awarded=p.awarded,
            )
            for p in progress
        ],
        history=[
            AwardOut(
                program_code=a.program_code,
                title=titles.get(a.program_code, a.program_code),
                period_key=a.period_key,
                amount=a.amount,
                created_at=a.created_at,
            )
            for a in await service.history(db, driver.id)
        ],
    )
