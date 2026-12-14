from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.json_schema import SkipJsonSchema

from .persistence import Offer

OfferKind = Literal["SINGLE", "PACKAGE"]
OfferId = Annotated[int, Field(ge=1, le=2**63 - 1)]


class Markup(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    markup_percent: str = Field(
        examples=["12.00"], max_length=10, pattern=r"^(0|[1-9][0-9]{0,6})\.[0-9]{2}$"
    )


class OfferChange(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        json_schema_extra={"minProperties": 1, "examples": [{"enabled": True}]},
    )
    enabled: bool | SkipJsonSchema[None] = None
    validity_days: int | SkipJsonSchema[None] = Field(default=None, ge=1, le=3650)
    max_uses: int | SkipJsonSchema[None] = Field(default=None, ge=1, le=2**31 - 1)

    @field_validator("enabled", "validity_days", "max_uses")
    @classmethod
    def require_value(cls, value: bool | int | None) -> bool | int:
        if value is None:
            raise ValueError("Null is not a change.")
        return value

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("No changes supplied.")
        return self


class PackageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=200, examples=["Masaż i trening"])
    description: str = Field(
        min_length=1, max_length=5000, examples=["Masaż i karnet na 10 wejść."]
    )
    offer_ids: list[OfferId] = Field(
        min_length=2, examples=[[1, 2]], json_schema_extra={"uniqueItems": True}
    )

    @field_validator("name", "description")
    @classmethod
    def require_text(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("Invalid text.")
        return value

    @field_validator("offer_ids")
    @classmethod
    def require_unique(cls, ids: list[int]) -> list[int]:
        if len(set(ids)) != len(ids):
            raise ValueError("Repeated offer.")
        return ids


class Component(BaseModel):
    offer_id: int
    partner_id: int
    partner_name: str
    name: str
    price: str
    validity_days: int
    max_uses: int

    @classmethod
    def from_offer(cls, offer: Offer) -> Self:
        partner = offer.service.partner
        return cls(
            offer_id=offer.id,
            partner_id=partner.id,
            partner_name=partner.name,
            name=offer.name,
            price=f"{offer.quote():.2f}",
            validity_days=offer.validity_days,
            max_uses=offer.max_uses,
        )


class PublicOffer(BaseModel):
    id: int
    version: int
    kind: OfferKind
    name: str
    description: str
    price: str
    components: list[Component]

    @classmethod
    def from_offer(cls, offer: Offer) -> Self:
        return cls(
            id=offer.id,
            version=offer.version,
            kind=offer.kind,
            name=offer.name,
            description=offer.description,
            price=f"{offer.quote():.2f}",
            components=[Component.from_offer(item) for item in offer.components],
        )


class AdminOffer(PublicOffer):
    enabled: bool
    available: bool

    @classmethod
    def from_offer(cls, offer: Offer) -> Self:
        return cls(
            **PublicOffer.from_offer(offer).model_dump(),
            enabled=offer.enabled,
            available=offer.available,
        )


class PartnerOffer(BaseModel):
    id: int
    version: int
    external_service_id: str
    name: str
    available: bool
    base_price: str
    price: str
    max_uses: int
    validity_days: int

    @classmethod
    def from_offer(cls, offer: Offer) -> Self:
        return cls(
            id=offer.id,
            version=offer.version,
            external_service_id=offer.service.external_service_id,
            name=offer.name,
            available=offer.available,
            base_price=f"{offer.service.base_price:.2f}",
            price=f"{offer.quote():.2f}",
            max_uses=offer.max_uses,
            validity_days=offer.validity_days,
        )


class OfferPage(BaseModel):
    items: list[PublicOffer]
    total: int


class AdminOfferPage(BaseModel):
    items: list[AdminOffer]
    total: int


class PartnerOfferPage(BaseModel):
    items: list[PartnerOffer]
    total: int
