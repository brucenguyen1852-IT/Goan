from decimal import ROUND_HALF_UP, Decimal

VND = Decimal("1")

MAX_VND = 100_000_000_000


def vnd(value: Decimal | int | float | str) -> Decimal:
    if isinstance(value, float):
        value = str(value)
    return Decimal(value).quantize(VND, rounding=ROUND_HALF_UP)


def round_to(value: Decimal, step: Decimal) -> Decimal:
    if step <= 1:
        return vnd(value)
    return vnd((Decimal(value) / step).quantize(VND, rounding=ROUND_HALF_UP) * step)
