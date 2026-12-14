from collections.abc import Iterable, Sequence

from sqlalchemy import Select, func, or_, select, text
from sqlalchemy.orm import Session, joinedload

from ..errors import ApplicationError
from .catalog import Offer, PackageItem, Partner, Service

SERVICE_DETAILS = (
    joinedload(Offer.service).joinedload(Service.partner).defer(Partner.password_hash)
)
OFFER_DETAILS = (
    SERVICE_DETAILS,
    joinedload(Offer.items)
    .joinedload(PackageItem.offer)
    .joinedload(Offer.service)
    .joinedload(Service.partner)
    .defer(Partner.password_hash),
)


class OfferCatalog:
    def __init__(self, session: Session):
        self.session = session

    def partner_for_edit(self, partner_id: int) -> Partner:
        partner = self.session.get(Partner, partner_id, with_for_update=True)
        if partner is None:
            raise ApplicationError("PARTNER_NOT_FOUND")
        return partner

    def services_for_partner(self, partner_id: int) -> Iterable[Service]:
        return self.session.scalars(
            select(Service)
            .where(Service.partner_id == partner_id)
            .options(joinedload(Service.offer))
        )

    def package_parts(self, offer_ids: list[int]) -> Sequence[Offer]:
        query = (
            select(Offer)
            .where(Offer.id.in_(offer_ids), Offer.kind == "SINGLE")
            .options(SERVICE_DETAILS)
            .order_by(Offer.id)
        )
        return self.session.scalars(query).all()

    def lock_for_edit(self) -> None:
        # Keep component changes and package versions together without blocking readers.
        self.session.execute(text("LOCK TABLE v2.offers IN SHARE ROW EXCLUSIVE MODE"))

    def for_sale(self, offer_id: int) -> Offer:
        # Parallel purchases may share the catalog until their transactions finish.
        self.session.execute(text("LOCK TABLE v2.offers IN SHARE MODE"))
        offer = self.get(offer_id)
        if offer is None:
            raise ApplicationError("OFFER_NOT_AVAILABLE")
        return offer

    def get(self, offer_id: int) -> Offer | None:
        query = select(Offer).where(Offer.id == offer_id).options(*OFFER_DETAILS)
        return (
            self.session.scalars(query.execution_options(populate_existing=True))
            .unique()
            .one_or_none()
        )

    def page(
        self,
        limit: int,
        offset: int,
        *,
        kind: str | None = None,
        partner_id: int | None = None,
        public: bool = False,
    ) -> tuple[list[Offer], int]:
        query = select(Offer)
        if kind is not None:
            query = query.where(Offer.kind == kind)
        if partner_id is not None:
            singles = (
                select(Offer.id)
                .join(Offer.service)
                .where(Service.partner_id == partner_id)
                .cte("partner_offers")
            )
            packages = select(PackageItem.package_id).where(
                PackageItem.offer_id.in_(select(singles.c.id))
            )
            query = query.where(
                or_(Offer.id.in_(select(singles.c.id)), Offer.id.in_(packages))
            )
        if public:
            query = self._available(query)

        total = self.session.scalar(select(func.count()).select_from(query.subquery()))
        page = query.order_by(Offer.id.desc()).limit(limit).offset(offset)
        offers = self.session.scalars(page.options(*OFFER_DETAILS)).unique().all()
        return list(offers), total

    @staticmethod
    def _available(query: Select) -> Select:
        singles = (
            select(Offer.id)
            .join(Offer.service)
            .join(Service.partner)
            .where(
                Offer.enabled, Service.active, Service.voucher_enabled, Partner.active
            )
            .cte("available_singles")
        )
        packages = (
            select(PackageItem.package_id)
            .group_by(PackageItem.package_id)
            .having(
                func.count() >= 2,
                func.bool_and(PackageItem.offer_id.in_(select(singles.c.id))),
            )
        )
        return query.where(
            Offer.enabled,
            or_(Offer.id.in_(select(singles.c.id)), Offer.id.in_(packages)),
        )

    def update_packages(self, changed_ids: set[int]) -> None:
        if not changed_ids:
            return
        affected = select(PackageItem.package_id).where(
            PackageItem.offer_id.in_(changed_ids)
        )
        query = select(Offer).where(Offer.id.in_(affected)).options(*OFFER_DETAILS)
        for package in self.session.scalars(query).unique():
            package.quote()
            package.version += 1
