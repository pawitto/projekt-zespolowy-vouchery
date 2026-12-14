from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .offer_schemas import OfferId, OfferKind
from .persistence import Transaction, Voucher

VoucherStatus = Literal["ACTIVE", "USED", "EXPIRED", "CANCELLED"]
Version = Annotated[int, Field(ge=1, le=2**63 - 1)]


class WebPurchase(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    email: EmailStr = Field(
        min_length=1, max_length=320, examples=["klient@example.com"]
    )
    version: Version

    @field_validator("email", mode="before")
    @classmethod
    def plain_address(cls, value: str) -> str:
        if (
            not isinstance(value, str)
            or len(value) > 320
            or any(c in value for c in "<>\r\n")
        ):
            raise ValueError("Expected an email address.")
        return value


class OnsitePurchase(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    offer_id: OfferId
    version: Version


class PublicVoucher(BaseModel):
    code: str
    offer_id: int
    name: str
    partner_id: int
    status: VoucherStatus
    expires_at: datetime
    max_uses: int
    used_count: int
    remaining_uses: int

    @classmethod
    def from_voucher(cls, voucher: Voucher, instant: datetime) -> Self:
        return cls(
            code=voucher.code,
            offer_id=voucher.offer_id,
            name=voucher.service_name,
            partner_id=voucher.offer.service.partner_id,
            status=voucher.status_at(instant),
            expires_at=voucher.expires_at,
            max_uses=voucher.max_uses,
            used_count=voucher.used_count,
            remaining_uses=voucher.remaining_uses,
        )


class PartnerVoucher(PublicVoucher):
    external_service_id: str
    is_package: bool
    purchased_at: datetime

    @classmethod
    def from_voucher(cls, voucher: Voucher, instant: datetime) -> Self:
        return cls(
            **PublicVoucher.from_voucher(voucher, instant).model_dump(),
            external_service_id=voucher.offer.service.external_service_id,
            is_package=voucher.transaction.kind == "PACKAGE",
            purchased_at=voucher.transaction.purchased_at,
        )


class PartnerVoucherPage(BaseModel):
    items: list[PartnerVoucher]
    total: int


class TransactionView(BaseModel):
    transaction_id: int
    offer_id: int
    name: str
    kind: OfferKind
    channel: Literal["WWW", "ONSITE"]
    status: Literal["PAID", "REFUNDED"]
    purchased_at: datetime
    total_paid: str

    @classmethod
    def from_transaction(cls, transaction: Transaction) -> Self:
        return cls(
            transaction_id=transaction.id,
            offer_id=transaction.offer_id,
            name=transaction.offer_name,
            kind=transaction.kind,
            channel=transaction.channel,
            status=transaction.status,
            purchased_at=transaction.purchased_at,
            total_paid=f"{transaction.total_paid:.2f}",
        )


class Receipt(TransactionView):
    vouchers: list[PublicVoucher] = Field(min_length=1)

    @classmethod
    def from_transaction(
        cls, transaction: Transaction, *, instant: datetime | None = None
    ) -> Self:
        return cls(
            **TransactionView.from_transaction(transaction).model_dump(),
            vouchers=[
                PublicVoucher.from_voucher(voucher, instant or transaction.purchased_at)
                for voucher in transaction.vouchers
            ],
        )


class Redemption(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    external_service_id: str = Field(
        min_length=1, max_length=100, pattern=r"\S", examples=["2", "B-10"]
    )


class Cancelled(BaseModel):
    code: str
    status: Literal["CANCELLED"]
    scope: Literal["TRANSACTION"]
    refunded_at: datetime


class Use(BaseModel):
    use_no: int
    redeemed_at: datetime
    partner_id: int


class UsePage(BaseModel):
    items: list[Use]
    total: int
