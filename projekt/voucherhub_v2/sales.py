from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .persistence import Transaction
from .persistence.offers import OfferCatalog
from .sale_schemas import Receipt


class SaleService:
    def __init__(self, session: Session):
        self.session = session
        self.catalog = OfferCatalog(session)

    def sell(
        self,
        offer_id: int,
        version: int,
        *,
        email: str | None = None,
        partner_id: int | None = None,
    ) -> Receipt:
        offer = self.catalog.for_sale(offer_id)
        purchased_at = datetime.now(UTC)
        for attempt in range(3):
            try:
                # A code collision retries the whole set inside the original request.
                with self.session.begin_nested():
                    sale = Transaction.issue(
                        offer, version, purchased_at, email=email, partner_id=partner_id
                    )
                    self.session.add(sale)
                    self.session.flush()
                break
            except IntegrityError as error:
                constraint = getattr(
                    getattr(error.orig, "diag", None), "constraint_name", None
                )
                if constraint != "vouchers_code_key" or attempt == 2:
                    raise
        return Receipt.from_transaction(sale)
