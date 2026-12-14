from decimal import Decimal

from sqlalchemy.orm import Session

from .errors import ApplicationError
from .offer_schemas import AdminOffer, OfferChange, PackageCreate
from .persistence import Offer, PackageItem, Partner
from .persistence.offers import OfferCatalog
from .pricing import PriceError


class OfferManager:
    def __init__(self, session: Session):
        self.session = session
        self.catalog = OfferCatalog(session)

    def change_offer(self, offer_id: int, changes: OfferChange) -> Offer:
        self.catalog.lock_for_edit()
        offer = self.catalog.get(offer_id)
        if offer is None:
            raise ApplicationError("OFFER_NOT_FOUND")
        changed = offer.change_terms(**changes.model_dump(exclude_unset=True))
        if changed and offer.kind == "SINGLE":
            self.catalog.update_packages({offer.id})
        return offer

    def change_markup(self, partner_id: int, rate: Decimal) -> Partner:
        partner = self.catalog.partner_for_edit(partner_id)
        if partner.markup_percent == rate:
            return partner

        self.catalog.lock_for_edit()
        services = self.catalog.services_for_partner(partner.id)
        partner.markup_percent = rate
        changed_ids = set()
        try:
            for service in services:
                service.quote()
                if service.offer is not None:
                    service.offer.version += 1
                    changed_ids.add(service.offer.id)
            self.catalog.update_packages(changed_ids)
        except PriceError:
            raise self._amount_limit("markup_percent") from None
        return partner

    def create_package(self, data: PackageCreate) -> AdminOffer:
        self.catalog.lock_for_edit()
        parts = self.catalog.package_parts(data.offer_ids)
        if len(parts) != len(data.offer_ids) or not all(
            item.available for item in parts
        ):
            raise ApplicationError("PACKAGE_INVALID")

        package = Offer(
            kind="PACKAGE",
            name=data.name,
            description=data.description,
            enabled=True,
            items=[PackageItem(offer=item) for item in parts],
        )
        try:
            package.quote()
        except PriceError:
            raise self._amount_limit("offer_ids") from None
        self.session.add(package)
        self.session.flush()
        return AdminOffer.from_offer(package)

    @staticmethod
    def _amount_limit(field: str) -> ApplicationError:
        return ApplicationError(
            "VALIDATION_ERROR", field, detail="Przekroczono dopuszczalną kwotę."
        )
