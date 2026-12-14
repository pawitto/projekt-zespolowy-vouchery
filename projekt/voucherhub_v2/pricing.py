from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext

CENT = Decimal("0.01")
MAX_AMOUNT = Decimal("999999999999.99")
MAX_RATE = Decimal("9999999.99")


class PriceError(ValueError):
    pass


def _validate(value: Decimal, minimum: Decimal, maximum: Decimal) -> None:
    if (
        not isinstance(value, Decimal)
        or not value.is_finite()
        or not minimum <= value <= maximum
        or value != value.quantize(CENT)
    ):
        raise PriceError("Invalid price or rate.")


@dataclass(frozen=True, slots=True)
class Price:
    base_price: Decimal
    markup_percent: Decimal

    def __post_init__(self) -> None:
        _validate(self.base_price, CENT, MAX_AMOUNT)
        _validate(self.markup_percent, Decimal(0), MAX_RATE)
        _validate(self.price_paid, CENT, MAX_AMOUNT)

    @property
    def markup_amount(self) -> Decimal:
        with localcontext() as context:
            context.prec = 32
            return (self.base_price * self.markup_percent / 100).quantize(
                CENT, rounding=ROUND_HALF_UP
            )

    @property
    def price_paid(self) -> Decimal:
        return self.base_price + self.markup_amount

    @staticmethod
    def total(lines: Iterable[Price]) -> Decimal:
        total = Decimal("0.00")
        for line in lines:
            total += line.price_paid
            if total > MAX_AMOUNT:
                raise PriceError("Total exceeds the transaction limit.")
        if total == 0:
            raise PriceError("An empty purchase is not allowed.")
        return total
