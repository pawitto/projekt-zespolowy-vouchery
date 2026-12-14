from sqlalchemy import DateTime, and_, case, cast, func, literal, select, text
from sqlalchemy.orm import Session, defer, joinedload

from ..errors import ApplicationError
from .catalog import Offer, Service
from .sales import Refund, Transaction, Voucher


def in_month(column, month: str):
    if month.startswith("0000"):
        raise ApplicationError("VALIDATION_ERROR", "month")
    # Convert each local midnight separately so the UTC offset can change.
    start = cast(month + "-01", DateTime)
    end = start + text("INTERVAL '1 month'")
    return and_(
        column >= func.timezone("Europe/Warsaw", start),
        column < func.timezone("Europe/Warsaw", end),
    )


class SalesRegister:
    def __init__(self, session: Session):
        self.session = session

    def page(
        self, month: str, limit: int, offset: int
    ) -> tuple[list[Transaction], int]:
        period = in_month(Transaction.purchased_at, month)
        total = self.session.scalar(select(func.count(Transaction.id)).where(period))
        query = (
            select(Transaction)
            .where(period)
            .options(defer(Transaction.customer_email), joinedload(Transaction.refund))
            .order_by(Transaction.purchased_at.desc(), Transaction.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(query)), total

    def get(self, transaction_id: int) -> Transaction:
        query = (
            select(Transaction)
            .where(Transaction.id == transaction_id)
            .options(
                defer(Transaction.customer_email),
                joinedload(Transaction.refund),
                joinedload(Transaction.vouchers)
                .joinedload(Voucher.offer)
                .joinedload(Offer.service)
                .load_only(Service.partner_id),
            )
        )
        sale = self.session.scalars(query).unique().one_or_none()
        if sale is None:
            raise ApplicationError("TRANSACTION_NOT_FOUND")
        return sale

    def balances(self, month: str, partner_id: int | None):
        sales = select(
            Transaction.id.label("transaction_id"), literal(1).label("sign")
        ).where(in_month(Transaction.purchased_at, month))
        refunds = select(Refund.transaction_id, literal(-1)).where(
            in_month(Refund.refunded_at, month)
        )
        events = sales.union_all(refunds).subquery()
        sign = events.c.sign

        query = (
            select(
                Service.partner_id,
                func.sum(case((sign == 1, Voucher.price_paid), else_=0)).label("sales"),
                func.sum(case((sign == -1, Voucher.price_paid), else_=0)).label(
                    "refunds"
                ),
                func.sum(sign * Voucher.base_price).label("partner_net"),
                func.sum(sign * Voucher.markup_amount).label("markup_net"),
            )
            .select_from(events)
            .join(Voucher, Voucher.transaction_id == events.c.transaction_id)
            .join(Voucher.offer)
            .join(Offer.service)
            .group_by(Service.partner_id)
            .order_by(Service.partner_id)
        )
        if partner_id is not None:
            query = query.where(Service.partner_id == partner_id)
        return self.session.execute(query).mappings().all()
