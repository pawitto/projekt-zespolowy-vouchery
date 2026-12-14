from datetime import datetime

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, contains_eager, defer, joinedload

from ..access import Account, Role
from ..errors import ApplicationError
from .catalog import Offer, Service
from .sales import Redemption, Transaction, Voucher


class VoucherRegister:
    def __init__(self, session: Session):
        self.session = session

    @staticmethod
    def _query(partner_id: int | None) -> Select:
        query = (
            select(Voucher)
            .join(Voucher.offer)
            .join(Offer.service)
            .options(
                contains_eager(Voucher.offer)
                .contains_eager(Offer.service)
                .load_only(Service.partner_id, Service.external_service_id)
            )
        )
        if partner_id is not None:
            query = query.where(Service.partner_id == partner_id)
        return query.join(Voucher.transaction).options(
            contains_eager(Voucher.transaction).load_only(
                Transaction.kind, Transaction.purchased_at
            )
        )

    def get(self, code: str, *, partner_id: int | None = None) -> Voucher:
        query = self._query(partner_id).where(Voucher.code == code.upper())
        voucher = self.session.scalar(query)
        if voucher is None:
            raise ApplicationError("VOUCHER_NOT_FOUND")
        return voucher

    def lock_purchase(self, code: str, partner: Account) -> tuple[Transaction, Voucher]:
        partner.require(Role.PARTNER)
        code = code.upper()
        # All partners lock the same purchase before any of its vouchers.
        purchase_id = self.session.scalar(
            select(Transaction.id)
            .join(Transaction.vouchers)
            .join(Voucher.offer)
            .join(Offer.service)
            .where(Voucher.code == code, Service.partner_id == partner.account_id)
            .with_for_update(of=Transaction)
        )
        if purchase_id is None:
            raise ApplicationError("VOUCHER_NOT_FOUND")

        query = (
            select(Transaction)
            .join(Transaction.vouchers)
            .where(Transaction.id == purchase_id)
            .options(
                defer(Transaction.customer_email),
                joinedload(Transaction.refund),
                contains_eager(Transaction.vouchers)
                .joinedload(Voucher.offer)
                .joinedload(Offer.service)
                .load_only(Service.partner_id, Service.external_service_id),
            )
            .order_by(Voucher.id)
            .with_for_update(of=Voucher)
            .execution_options(populate_existing=True)
        )
        purchase = self.session.scalars(query).unique().one()
        for voucher in purchase.vouchers:
            if voucher.code == code:
                partner.require_own_voucher(voucher.offer.service.partner_id)
                return purchase, voucher
        raise ApplicationError("VOUCHER_NOT_FOUND")

    def page(
        self,
        partner_id: int | None,
        instant: datetime,
        status: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Voucher], int]:
        query = self._query(partner_id)
        if status is not None:
            query = query.where(Voucher.status_at(instant) == status)
        total = self.session.scalar(select(func.count()).select_from(query.subquery()))
        page = (
            query.order_by(Transaction.purchased_at.desc(), Voucher.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(page)), total

    def history(self, voucher: Voucher, limit: int, offset: int) -> list[Redemption]:
        query = (
            select(Redemption)
            .where(
                Redemption.voucher_id == voucher.id,
                Redemption.use_no <= voucher.used_count,
            )
            .order_by(Redemption.redeemed_at.desc(), Redemption.use_no.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(query))
