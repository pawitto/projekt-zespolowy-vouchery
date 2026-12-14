from __future__ import annotations

from datetime import datetime, timedelta
from secrets import choice
from typing import Self

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    case,
    text,
)
from sqlalchemy.ext.hybrid import hybrid_method
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..errors import ApplicationError
from ..pricing import Price
from .base import Amount, Base, Instant, Rate, RecordId, positive_amount, required_text
from .catalog import Offer

CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        required_text("offer_name"),
        CheckConstraint("kind IN ('SINGLE', 'PACKAGE')"),
        CheckConstraint("channel IN ('WWW', 'ONSITE')"),
        positive_amount("total_paid"),
        CheckConstraint(
            "(channel = 'WWW' AND customer_email IS NOT NULL AND btrim(customer_email) <> '') "
            "OR (channel = 'ONSITE' AND customer_email IS NULL AND kind = 'SINGLE')"
        ),
        Index("ix_sales_time", "purchased_at", "id"),
    )

    id: Mapped[RecordId]
    offer_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("v2.offers.id"))
    offer_name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(Text)
    customer_email: Mapped[str | None] = mapped_column(String(320))
    total_paid: Mapped[Amount]
    purchased_at: Mapped[Instant]

    offer: Mapped[Offer] = relationship()
    vouchers: Mapped[list[Voucher]] = relationship(
        back_populates="transaction",
        order_by="Voucher.id",
        passive_deletes="all",
    )
    refund: Mapped[Refund | None] = relationship(
        back_populates="transaction",
        passive_deletes="all",
    )

    @classmethod
    def issue(
        cls,
        offer: Offer,
        version: int,
        purchased_at: datetime,
        *,
        email: str | None,
        partner_id: int | None,
    ) -> Self:
        if (email is None) == (partner_id is None):
            raise ApplicationError("VALIDATION_ERROR")
        offer.check_sale(version, partner_id)
        parts = offer.components
        prices = [part.service.quote() for part in parts]
        return cls(
            offer=offer,
            offer_name=offer.name,
            kind=offer.kind,
            channel="WWW" if partner_id is None else "ONSITE",
            customer_email=email,
            purchased_at=purchased_at,
            total_paid=Price.total(prices),
            vouchers=[
                Voucher.issue(part, price, purchased_at)
                for part, price in zip(parts, prices, strict=True)
            ],
        )

    def cancel(self, trigger: Voucher, instant: datetime) -> Refund:
        if trigger not in self.vouchers:
            raise ApplicationError("VOUCHER_NOT_FOUND")
        if self.refund is not None or any(
            v.status == "CANCELLED" for v in self.vouchers
        ):
            raise ApplicationError("ALREADY_REFUNDED")
        if any(v.used_count > 0 for v in self.vouchers):
            raise ApplicationError("TRANSACTION_USED")
        if any(v.status_at(instant) == "EXPIRED" for v in self.vouchers):
            raise ApplicationError("TRANSACTION_EXPIRED")

        for voucher in self.vouchers:
            voucher.status = "CANCELLED"
        self.refund = Refund(trigger_voucher_id=trigger.id, refunded_at=instant)
        return self.refund

    @property
    def status(self) -> str:
        return "REFUNDED" if self.refund is not None else "PAID"


class Voucher(Base):
    __tablename__ = "vouchers"
    __table_args__ = (
        UniqueConstraint("transaction_id", "offer_id"),
        UniqueConstraint("transaction_id", "id"),
        CheckConstraint("code ~ '^VH(-[A-HJKMNP-Z2-9]{4}){3}$'"),
        required_text("service_name"),
        positive_amount("base_price"),
        positive_amount("price_paid"),
        CheckConstraint("markup_percent BETWEEN 0 AND 9999999.99"),
        CheckConstraint("markup_amount BETWEEN 0 AND 999999999999.99"),
        CheckConstraint("markup_amount = round(base_price * markup_percent / 100, 2)"),
        CheckConstraint("price_paid = base_price + markup_amount"),
        CheckConstraint("max_uses > 0"),
        CheckConstraint("used_count BETWEEN 0 AND max_uses"),
        CheckConstraint(
            "(status = 'USED' AND used_count = max_uses) "
            "OR (status = 'ACTIVE' AND used_count < max_uses) "
            "OR (status = 'CANCELLED' AND used_count = 0)"
        ),
        Index("ix_voucher_offer", "offer_id"),
        Index("ix_voucher_expiry", "expires_at"),
    )

    id: Mapped[RecordId]
    transaction_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("v2.transactions.id")
    )
    offer_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("v2.offers.id"))
    code: Mapped[str] = mapped_column(String(17), unique=True)
    service_name: Mapped[str] = mapped_column(String(200))
    base_price: Mapped[Amount]
    markup_percent: Mapped[Rate]
    markup_amount: Mapped[Amount]
    price_paid: Mapped[Amount]
    max_uses: Mapped[int]
    used_count: Mapped[int] = mapped_column(server_default=text("0"))
    expires_at: Mapped[Instant]
    status: Mapped[str] = mapped_column(Text, server_default=text("'ACTIVE'"))

    transaction: Mapped[Transaction] = relationship(back_populates="vouchers")
    offer: Mapped[Offer] = relationship()

    @classmethod
    def issue(cls, part: Offer, price: Price, purchased_at: datetime) -> Self:
        groups = ["".join(choice(CODE_ALPHABET) for _ in range(4)) for _ in range(3)]
        return cls(
            offer=part,
            code="VH-" + "-".join(groups),
            service_name=part.name,
            base_price=price.base_price,
            markup_percent=price.markup_percent,
            markup_amount=price.markup_amount,
            price_paid=price.price_paid,
            max_uses=part.max_uses,
            used_count=0,
            expires_at=purchased_at + timedelta(days=part.validity_days),
            status="ACTIVE",
        )

    def redeem(self, external_service_id: str, instant: datetime) -> Redemption:
        if self.offer.service.external_service_id != external_service_id:
            raise ApplicationError("SERVICE_MISMATCH")
        state = self.status_at(instant)
        if state == "CANCELLED":
            raise ApplicationError("VOUCHER_CANCELLED")
        if state == "USED" or self.remaining_uses == 0:
            raise ApplicationError("VOUCHER_ALREADY_USED")
        if state == "EXPIRED":
            raise ApplicationError("VOUCHER_EXPIRED")

        self.used_count += 1
        if self.remaining_uses == 0:
            self.status = "USED"
        return Redemption(voucher=self, use_no=self.used_count, redeemed_at=instant)

    @property
    def remaining_uses(self) -> int:
        return self.max_uses - self.used_count

    @hybrid_method
    def status_at(self, instant: datetime) -> str:
        if self.status == "ACTIVE" and instant >= self.expires_at:
            return "EXPIRED"
        return self.status

    @status_at.expression
    def status_at(self, instant: datetime):
        return case(
            ((self.status == "ACTIVE") & (self.expires_at <= instant), "EXPIRED"),
            else_=self.status,
        )


class Redemption(Base):
    __tablename__ = "redemptions"
    __table_args__ = (
        UniqueConstraint("voucher_id", "use_no"),
        CheckConstraint("use_no > 0"),
    )

    id: Mapped[RecordId]
    voucher_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("v2.vouchers.id"))
    use_no: Mapped[int]
    redeemed_at: Mapped[Instant]
    voucher: Mapped[Voucher] = relationship()


class Refund(Base):
    __tablename__ = "refunds"
    __table_args__ = (
        ForeignKeyConstraint(
            ["transaction_id", "trigger_voucher_id"],
            ["v2.vouchers.transaction_id", "v2.vouchers.id"],
        ),
        Index("ix_refund_time", "refunded_at"),
    )

    transaction_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("v2.transactions.id"),
        primary_key=True,
        autoincrement=False,
    )
    trigger_voucher_id: Mapped[int] = mapped_column(BigInteger)
    refunded_at: Mapped[Instant]

    transaction: Mapped[Transaction] = relationship(back_populates="refund")
