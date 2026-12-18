"""Danh mục chương trình thưởng. Ngân sách nền tảng chi, KHÔNG lấy từ cước của khách.

Kỳ tính theo giờ Việt Nam (UTC+7): ngày 00:00–24:00, tuần thứ Hai–Chủ nhật. Đổi số tiền/mốc ở
đây; đổi mã chương trình thì coi như chương trình mới (mã là khoá chống thưởng trùng).
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

Kind = Literal["daily_trips", "weekly_trips", "weekly_rating"]


@dataclass(frozen=True)
class Program:
    code: str
    title: str
    description: str
    kind: Kind
    target_trips: int
    reward: Decimal
    min_rating: float | None = None


PROGRAMS: tuple[Program, ...] = (
    Program(
        code="DAY_5",
        title="Chạy 5 chuyến trong ngày",
        description="Hoàn thành 5 chuyến trong một ngày, thưởng cộng thẳng vào ví.",
        kind="daily_trips",
        target_trips=5,
        reward=Decimal("50000"),
    ),
    Program(
        code="DAY_10",
        title="Chạy 10 chuyến trong ngày",
        description="Mốc thứ hai trong ngày, cộng thêm ngoài thưởng 5 chuyến.",
        kind="daily_trips",
        target_trips=10,
        reward=Decimal("120000"),
    ),
    Program(
        code="WEEK_30",
        title="Chạy 30 chuyến trong tuần",
        description="Tính từ thứ Hai đến hết Chủ nhật.",
        kind="weekly_trips",
        target_trips=30,
        reward=Decimal("400000"),
    ),
    Program(
        code="WEEK_STAR",
        title="Tài xế 5 sao của tuần",
        description="Ít nhất 15 chuyến trong tuần và điểm đánh giá trung bình từ 4,8 trở lên.",
        kind="weekly_rating",
        target_trips=15,
        reward=Decimal("150000"),
        min_rating=4.8,
    ),
)
