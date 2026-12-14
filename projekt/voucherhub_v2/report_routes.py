from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from .dependencies import (
    DbSession,
    Limit,
    Offset,
    PartnerFilter,
    PathId,
    current_operator,
    errors,
)
from .persistence.reports import SalesRegister
from .report_schemas import Report, TransactionDetails, TransactionPage
from .sale_schemas import TransactionView

router = APIRouter(
    prefix="/api/v2/operator",
    tags=["Operator"],
    dependencies=[Depends(current_operator)],
)
Month = Annotated[
    str,
    Query(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$", max_length=7, examples=["2026-12"]),
]


@router.get(
    "/transactions",
    operation_id="listTransactions",
    summary="Transakcje według miesiąca sprzedaży",
    responses=errors(401, 403, 422),
)
def list_transactions(
    month: Month,
    session: DbSession,
    limit: Limit = 25,
    offset: Offset = 0,
) -> TransactionPage:
    sales, total = SalesRegister(session).page(month, limit, offset)
    return TransactionPage(
        items=[TransactionView.from_transaction(sale) for sale in sales],
        total=total,
    )


@router.get(
    "/transactions/{transaction_id}",
    operation_id="getTransaction",
    summary="Kody, kwoty i zwrot dla jednego zakupu",
    response_model_exclude_none=True,
    responses=errors(401, 403, 404, 422),
)
def get_transaction(
    transaction_id: PathId,
    session: DbSession,
) -> TransactionDetails:
    sale = SalesRegister(session).get(transaction_id)
    return TransactionDetails.from_transaction(sale)


@router.get(
    "/settlements",
    operation_id="getSettlements",
    summary="Miesięczne rozliczenie partnerów",
    description="Miesiąc według czasu polskiego. Nagłówek Accept: text/csv wybiera eksport CSV.",
    response_model=Report,
    responses={
        **errors(401, 403, 422),
        200: {"content": {"text/csv": {"schema": {"type": "string"}}}},
    },
)
def get_settlements(
    month: Month,
    session: DbSession,
    request: Request,
    response: Response,
    partner_id: PartnerFilter = None,
) -> Report | Response:
    rows = SalesRegister(session).balances(month, partner_id)
    report = Report(month=month, items=rows)
    accept = request.headers.get("accept", "").lower()
    if accept.split(";", 1)[0].strip() == "text/csv":
        return Response(
            report.to_csv(),
            media_type="text/csv",
            headers={
                "Vary": "Accept",
                "Content-Disposition": f'attachment; filename="rozliczenia-{month}.csv"',
            },
        )
    response.headers["Vary"] = "Accept"
    return report
