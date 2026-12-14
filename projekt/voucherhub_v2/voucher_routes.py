from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path

from .dependencies import (
    CurrentPartner,
    DbSession,
    Limit,
    Offset,
    PartnerFilter,
    Write,
    current_operator,
    empty_body,
    errors,
)
from .persistence.vouchers import VoucherRegister
from .sale_schemas import (
    Cancelled,
    PartnerVoucher,
    PartnerVoucherPage,
    PublicVoucher,
    Redemption,
    Use,
    UsePage,
    VoucherStatus,
)
from .vouchers import VoucherService

router = APIRouter(prefix="/api/v2")
VoucherCode = Annotated[
    str,
    Path(
        min_length=1,
        max_length=17,
        pattern=r"^[Vv][Hh](-[A-HJ-KM-NP-Za-hj-km-np-z2-9]{4}){3}$",
        examples=["VH-7KQ2-M9XA-P4TR"],
    ),
]


@router.get(
    "/vouchers/{code}",
    operation_id="checkPublicVoucher",
    tags=["Publiczne"],
    summary="Stan i ważność jednego kodu",
    responses=errors(404, 422),
)
def check_public_voucher(code: VoucherCode, session: DbSession) -> PublicVoucher:
    voucher = VoucherRegister(session).get(code)
    return PublicVoucher.from_voucher(voucher, datetime.now(UTC))


@router.get(
    "/partner/vouchers",
    operation_id="listMyVouchers",
    tags=["Partner"],
    summary="Kody partnera z obu kanałów sprzedaży",
    responses=errors(401, 403, 422),
)
def list_my_vouchers(
    partner: CurrentPartner,
    session: DbSession,
    status: VoucherStatus | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> PartnerVoucherPage:
    return voucher_page(session, partner.id, status, limit, offset)


@router.get(
    "/operator/vouchers",
    operation_id="listAdminVouchers",
    dependencies=[Depends(current_operator)],
    tags=["Operator"],
    summary="Kody według partnera i stanu",
    responses=errors(401, 403, 422),
)
def list_admin_vouchers(
    session: DbSession,
    partner_id: PartnerFilter = None,
    status: VoucherStatus | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> PartnerVoucherPage:
    return voucher_page(session, partner_id, status, limit, offset)


def voucher_page(
    session: DbSession,
    partner_id: int | None,
    status: VoucherStatus | None,
    limit: int,
    offset: int,
) -> PartnerVoucherPage:
    now = datetime.now(UTC)
    vouchers, total = VoucherRegister(session).page(
        partner_id, now, status, limit, offset
    )
    return PartnerVoucherPage(
        items=[PartnerVoucher.from_voucher(voucher, now) for voucher in vouchers],
        total=total,
    )


@router.get(
    "/operator/vouchers/{code}/redemptions",
    operation_id="listRedemptions",
    dependencies=[Depends(current_operator)],
    tags=["Operator"],
    summary="Historia wykorzystania kodu",
    responses=errors(401, 403, 404, 422),
)
def list_redemptions(
    code: VoucherCode,
    session: DbSession,
    limit: Limit = 25,
    offset: Offset = 0,
) -> UsePage:
    register = VoucherRegister(session)
    voucher = register.get(code)
    return UsePage(
        items=[
            Use(
                use_no=entry.use_no,
                redeemed_at=entry.redeemed_at,
                partner_id=voucher.offer.service.partner_id,
            )
            for entry in register.history(voucher, limit, offset)
        ],
        total=voucher.used_count,
    )


@router.get(
    "/partner/vouchers/{code}",
    operation_id="checkMyVoucher",
    tags=["Partner"],
    summary="Sprawdzenie własnego kodu bez zużycia wejścia",
    responses=errors(401, 403, 404, 422),
)
def check_my_voucher(
    code: VoucherCode,
    partner: CurrentPartner,
    session: DbSession,
) -> PartnerVoucher:
    voucher = VoucherRegister(session).get(code, partner_id=partner.id)
    return PartnerVoucher.from_voucher(voucher, datetime.now(UTC))


@router.post(
    "/partner/vouchers/{code}/redeem",
    operation_id="redeemVoucher",
    tags=["Partner"],
    summary="Potwierdzenie jednego wykonania usługi",
    description="Podaj external_service_id wykonanej usługi. Każde kolejne wejście wymaga nowego UUID.",
    response_model=PartnerVoucher,
    responses=errors(401, 403, 404, 409, 422),
)
def redeem_voucher(
    code: VoucherCode,
    data: Redemption,
    partner: CurrentPartner,
    session: DbSession,
    write: Write,
) -> dict:
    account = partner.account()
    vouchers = VoucherService(session, account)
    return write.execute(
        account, lambda: vouchers.redeem(code, data.external_service_id), data
    )


@router.post(
    "/partner/vouchers/{code}/cancel",
    operation_id="cancelPurchase",
    tags=["Partner"],
    summary="Anulowanie całego zakupu i pełny zwrot",
    description="Podaj własny kod bez treści żądania. Wszystkie kody zakupu muszą być ważne i niewykorzystane.",
    dependencies=[Depends(empty_body)],
    response_model=Cancelled,
    responses=errors(401, 403, 404, 409, 422),
)
def cancel_purchase(
    code: VoucherCode,
    partner: CurrentPartner,
    session: DbSession,
    write: Write,
) -> dict:
    account = partner.account()
    vouchers = VoucherService(session, account)
    return write.execute(account, lambda: vouchers.cancel(code))
