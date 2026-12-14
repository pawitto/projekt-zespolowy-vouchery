from decimal import Decimal

from fastapi import APIRouter, Depends

from .dependencies import (
    CurrentOperator,
    CurrentPartner,
    DbSession,
    Limit,
    Offset,
    PartnerFilter,
    PathId,
    Write,
    current_operator,
    errors,
)
from .errors import ApplicationError
from .offer_schemas import (
    AdminOffer,
    AdminOfferPage,
    Markup,
    OfferChange,
    OfferKind,
    OfferPage,
    PackageCreate,
    PartnerOffer,
    PartnerOfferPage,
    PublicOffer,
)
from .offers import OfferManager
from .persistence.offers import OfferCatalog
from .schemas import PartnerProfile

router = APIRouter(prefix="/api/v2")


@router.get(
    "/offers",
    operation_id="listOffers",
    tags=["Publiczne"],
    summary="Katalog WWW",
    responses=errors(422),
)
def list_offers(
    session: DbSession,
    partner_id: PartnerFilter = None,
    kind: OfferKind | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> OfferPage:
    offers, total = OfferCatalog(session).page(
        limit, offset, partner_id=partner_id, kind=kind, public=True
    )
    return OfferPage(
        items=[PublicOffer.from_offer(item) for item in offers], total=total
    )


@router.get(
    "/offers/{offer_id}",
    operation_id="getOffer",
    tags=["Publiczne"],
    summary="Cena, skład i warunki oferty",
    responses=errors(404, 422),
)
def get_offer(session: DbSession, offer_id: PathId) -> PublicOffer:
    offer = OfferCatalog(session).get(offer_id)
    if offer is None or not offer.available:
        raise ApplicationError("OFFER_NOT_AVAILABLE")
    return PublicOffer.from_offer(offer)


@router.get(
    "/partner/offers",
    operation_id="listMyOffers",
    tags=["Partner"],
    summary="Własne oferty pojedyncze i karnety",
    responses=errors(401, 403, 422),
)
def list_my_offers(
    partner: CurrentPartner,
    session: DbSession,
    limit: Limit = 25,
    offset: Offset = 0,
) -> PartnerOfferPage:
    offers, total = OfferCatalog(session).page(
        limit, offset, kind="SINGLE", partner_id=partner.id
    )
    return PartnerOfferPage(
        items=[PartnerOffer.from_offer(item) for item in offers], total=total
    )


@router.get(
    "/operator/offers",
    operation_id="listAdminOffers",
    dependencies=[Depends(current_operator)],
    tags=["Operator"],
    summary="Oferty i pakiety z informacją o dostępności",
    responses=errors(401, 403, 422),
)
def list_admin_offers(
    session: DbSession,
    partner_id: PartnerFilter = None,
    kind: OfferKind | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> AdminOfferPage:
    offers, total = OfferCatalog(session).page(
        limit, offset, partner_id=partner_id, kind=kind
    )
    return AdminOfferPage(
        items=[AdminOffer.from_offer(item) for item in offers], total=total
    )


@router.patch(
    "/operator/offers/{offer_id}",
    operation_id="changeOffer",
    dependencies=[Depends(current_operator)],
    tags=["Operator"],
    summary="Zmiana warunków lub włączenie sprzedaży",
    description="Wyślij tylko zmieniane pola. Dla pakietu dozwolone jest wyłącznie enabled.",
    responses=errors(401, 403, 404, 409, 422),
)
def change_offer(
    offer_id: PathId,
    changes: OfferChange,
    session: DbSession,
) -> AdminOffer:
    offer = OfferManager(session).change_offer(offer_id, changes)
    return AdminOffer.from_offer(offer)


@router.patch(
    "/operator/partners/{partner_id}",
    operation_id="changeMarkup",
    dependencies=[Depends(current_operator)],
    tags=["Operator"],
    summary="Zmiana marży partnera",
    responses=errors(401, 403, 404, 422),
)
def change_markup(
    partner_id: PathId, data: Markup, session: DbSession
) -> PartnerProfile:
    partner = OfferManager(session).change_markup(
        partner_id, Decimal(data.markup_percent)
    )
    return PartnerProfile.from_partner(partner)


@router.post(
    "/operator/packages",
    operation_id="createPackage",
    tags=["Operator"],
    summary="Utworzenie pakietu z dostępnych ofert pojedynczych",
    status_code=201,
    response_model=AdminOffer,
    responses=errors(401, 403, 409, 422),
)
def create_package(
    data: PackageCreate,
    operator: CurrentOperator,
    session: DbSession,
    write: Write,
) -> dict:
    manager = OfferManager(session)
    return write.execute(operator.account(), lambda: manager.create_package(data), data)
