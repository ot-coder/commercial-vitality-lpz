from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Change:
    absolute: int | None
    percentage: Decimal | None
    status: str


def annual_change(previous: int | None, current: int | None) -> Change:
    if previous is None or current is None:
        return Change(None, None, "unavailable")

    absolute = current - previous
    if previous == 0:
        return Change(absolute, None, "undefined")
    if previous < 20:
        return Change(absolute, None, "withheld")

    percentage = Decimal(absolute * 100) / previous
    return Change(absolute, percentage, "available")
