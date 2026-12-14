from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..access import Account, Role
from ..catalog import Change, ServiceData
from ..errors import ApplicationError
from ..pricing import Price
from .base import Amount, Base, Instant, Rate, RecordId, positive_amount, required_text


class Partner(Base):
    __tablename__ = "partners"
    __table_args__ = (
        required_text("login"),
        required_text("name"),
        CheckConstraint("password_hash <> ''"),
        CheckConstraint("markup_percent BETWEEN 0 AND 9999999.99"),
        CheckConstraint("mode IN ('MOCK', 'API')"),
    )

    id: Mapped[RecordId]
    login: Mapped[str] = mapped_column(String(100), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(server_default=false())
    markup_percent: Mapped[Rate]
    mode: Mapped[str] = mapped_column(Text)

    def account(self) -> Account:
        return Account(Role.PARTNER, self.id, self.active)


class Operator(Base):
    __tablename__ = "operators"
    __table_args__ = (required_text("login"), CheckConstraint("password_hash <> ''"))

    id: Mapped[RecordId]
    login: Mapped[str] = mapped_column(String(100), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(server_default=false())

    def account(self) -> Account:
        return Account(Role.OPERATOR, self.id, self.active)


class Service(Base):
    __tablename__ = "services"
    __table_args__ = (
        UniqueConstraint("partner_id", "external_service_id"),
        required_text("external_service_id"),
        required_text("name"),
        required_text("description"),
        positive_amount("base_price"),
    )

    id: Mapped[RecordId]
    partner_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("v2.partners.id"))
    external_service_id: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String(5000))
    base_price: Mapped[Amount]
    active: Mapped[bool]
    voucher_enabled: Mapped[bool]
    last_synced_at: Mapped[Instant]

    partner: Mapped[Partner] = relationship()
    offer: Mapped[Offer | None] = relationship(
        back_populates="service", passive_deletes="all"
    )

    def quote(self) -> Price:
        return Price(self.base_price, self.partner.markup_percent)

    def snapshot(self) -> ServiceData:
        return ServiceData(
            self.external_service_id,
            self.name,
            self.description,
            self.base_price,
            self.active,
            self.voucher_enabled,
        )

    def refresh(self, data: ServiceData, synced_at: datetime) -> Change:
        previous = self.snapshot() if self.id is not None else None
        self.last_synced_at = synced_at
        self.name = data.name
        self.description = data.description
        self.base_price = data.base_price
        self.active = data.active
        self.voucher_enabled = data.voucher_enabled

        if self.offer is None:
            if not data.submitted:
                return Change.NONE
            self.offer = Offer(
                kind="SINGLE",
                name=data.name,
                description=data.description,
                validity_days=90,
                max_uses=1,
                enabled=True,
            )
            return Change.CREATED

        if previous == data:
            return Change.NONE
        self.offer.name = data.name
        self.offer.description = data.description
        self.offer.version += 1
        if previous and previous.submitted and not data.submitted:
            return Change.WITHDRAWN
        return Change.UPDATED


class Offer(Base):
    __tablename__ = "offers"
    __table_args__ = (
        required_text("name"),
        required_text("description"),
        CheckConstraint("kind IN ('SINGLE', 'PACKAGE')"),
        CheckConstraint("version > 0"),
        CheckConstraint(
            "(kind = 'SINGLE' AND service_id IS NOT NULL AND validity_days IS NOT NULL "
            "AND validity_days BETWEEN 1 AND 3650 AND max_uses IS NOT NULL AND max_uses > 0) "
            "OR (kind = 'PACKAGE' AND service_id IS NULL AND validity_days IS NULL AND max_uses IS NULL)"
        ),
        Index("ix_offers_kind_enabled", "kind", "enabled"),
    )

    id: Mapped[RecordId]
    service_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("v2.services.id"), unique=True
    )
    kind: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String(5000))
    enabled: Mapped[bool] = mapped_column(server_default=true())
    validity_days: Mapped[int | None]
    max_uses: Mapped[int | None]
    version: Mapped[int] = mapped_column(BigInteger, server_default=text("1"))

    service: Mapped[Service | None] = relationship(back_populates="offer")
    items: Mapped[list[PackageItem]] = relationship(
        foreign_keys="PackageItem.package_id",
        order_by="PackageItem.offer_id",
        passive_deletes="all",
    )

    @property
    def components(self) -> list[Offer]:
        if self.kind == "SINGLE":
            return [self]
        return [item.offer for item in self.items]

    def quote(self) -> Decimal:
        return Price.total(part.service.quote() for part in self.components)

    def check_sale(self, version: int, partner_id: int | None) -> None:
        if not self.available:
            raise ApplicationError("OFFER_NOT_AVAILABLE")
        if partner_id is not None and (
            self.kind != "SINGLE" or self.service.partner_id != partner_id
        ):
            raise ApplicationError("OFFER_NOT_AVAILABLE")
        if version != self.version:
            raise ApplicationError("OFFER_CHANGED")

    def change_terms(
        self,
        *,
        enabled: bool | None = None,
        validity_days: int | None = None,
        max_uses: int | None = None,
    ) -> bool:
        if self.kind == "PACKAGE" and (
            validity_days is not None or max_uses is not None
        ):
            raise ApplicationError("PACKAGE_TERMS")
        previous = self.enabled, self.validity_days, self.max_uses
        if enabled is not None:
            self.enabled = enabled
        if validity_days is not None:
            self.validity_days = validity_days
        if max_uses is not None:
            self.max_uses = max_uses
        if previous == (self.enabled, self.validity_days, self.max_uses):
            return False
        self.version += 1
        return True

    @property
    def available(self) -> bool:
        if not self.enabled:
            return False
        if self.kind == "SINGLE":
            service = self.service
            return bool(
                service
                and service.active
                and service.voucher_enabled
                and service.partner.active
            )
        return (
            self.kind == "PACKAGE"
            and len(self.items) >= 2
            and all(
                item.offer.kind == "SINGLE" and item.offer.available
                for item in self.items
            )
        )


class PackageItem(Base):
    __tablename__ = "package_items"
    __table_args__ = (
        CheckConstraint("package_id <> offer_id"),
        Index("ix_package_offer", "offer_id"),
    )

    package_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("v2.offers.id"), primary_key=True
    )
    offer_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("v2.offers.id"), primary_key=True
    )

    offer: Mapped[Offer] = relationship(foreign_keys=[offer_id])
