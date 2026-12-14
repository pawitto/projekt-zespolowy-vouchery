from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from .pricing import Price


class CatalogError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ServiceData:
    external_service_id: str
    name: str
    description: str
    base_price: Decimal
    active: bool
    voucher_enabled: bool

    def __post_init__(self) -> None:
        for text, limit in (
            (self.external_service_id, 100),
            (self.name, 200),
            (self.description, 5000),
        ):
            if (
                not isinstance(text, str)
                or not text.strip()
                or len(text) > limit
                or "\x00" in text
            ):
                raise CatalogError("Missing or invalid service field.")
        if type(self.active) is not bool or type(self.voucher_enabled) is not bool:
            raise CatalogError("Missing or invalid availability flag.")
        Price(self.base_price, Decimal("0.00"))

    @property
    def submitted(self) -> bool:
        return self.active and self.voucher_enabled


class Change(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    WITHDRAWN = "withdrawn"
    NONE = "none"
