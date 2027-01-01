import uuid
from dataclasses import dataclass
from decimal import Decimal

from app.core.constants import TimeBand


@dataclass(frozen=True)
class Tariff:
    a_km: Decimal
    a_price: Decimal
    b_price_per_km: Decimal
    b_until_km: Decimal | None = None
    b_factor: Decimal = Decimal("1")


@dataclass(frozen=True)
class FareRule:
    base_fee: Decimal
    per_km: Decimal
    per_minute: Decimal
    min_fare: Decimal
    tariff: Tariff | None = None
    table_id: uuid.UUID | None = None
    table_kind: str | None = None
    flat: bool = False


DEFAULT_FARE_RULES: dict[TimeBand, FareRule] = {
    TimeBand.NORMAL: FareRule(
        base_fee=Decimal("30000"),
        per_km=Decimal("20000"),
        per_minute=Decimal("500"),
        min_fare=Decimal("100000"),
    ),
    TimeBand.NIGHT: FareRule(
        base_fee=Decimal("30000"),
        per_km=Decimal("24000"),
        per_minute=Decimal("600"),
        min_fare=Decimal("110000"),
    ),
    TimeBand.PEAK: FareRule(
        base_fee=Decimal("30000"),
        per_km=Decimal("27000"),
        per_minute=Decimal("700"),
        min_fare=Decimal("120000"),
    ),
}

NORMAL_BAND_START_HOUR = 6
NORMAL_BAND_END_HOUR = 21
