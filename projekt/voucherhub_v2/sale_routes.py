from fastapi import APIRouter

from .dependencies import (
    CurrentPartner,
    DbSession,
    PathId,
    Write,
    errors,
)
from .sale_schemas import (
    OnsitePurchase,
    Receipt,
    WebPurchase,
)
from .sales import SaleService

router = APIRouter(prefix="/api/v2")


@router.post(
    "/offers/{offer_id}/purchase",
    operation_id="purchaseOnline",
    tags=["Publiczne"],
    summary="Zakup vouchera lub pakietu przez WWW",
    description="Podaj wersję z oferty. Płatność i wysyłka wiadomości są symulowane.",
    status_code=201,
    response_model=Receipt,
    responses=errors(404, 409, 422),
)
def purchase_online(
    offer_id: PathId,
    data: WebPurchase,
    session: DbSession,
    write: Write,
) -> dict:
    sales = SaleService(session)
    return write.execute(
        None, lambda: sales.sell(offer_id, data.version, email=data.email), data
    )


@router.post(
    "/partner/sales",
    operation_id="sellOnsite",
    tags=["Partner"],
    summary="Sprzedaż własnej usługi lub karnetu na miejscu",
    status_code=201,
    response_model=Receipt,
    responses=errors(401, 403, 404, 409, 422),
)
def sell_onsite(
    data: OnsitePurchase,
    partner: CurrentPartner,
    session: DbSession,
    write: Write,
) -> dict:
    sales = SaleService(session)
    return write.execute(
        partner.account(),
        lambda: sales.sell(data.offer_id, data.version, partner_id=partner.id),
        data,
    )
