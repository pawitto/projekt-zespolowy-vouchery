from datetime import UTC, datetime

from sqlalchemy.orm import Session

from .access import Account
from .persistence.vouchers import VoucherRegister
from .sale_schemas import Cancelled, PartnerVoucher


class VoucherService:
    def __init__(self, session: Session, partner: Account):
        self.session = session
        self.register = VoucherRegister(session)
        self.partner = partner

    def redeem(self, code: str, external_service_id: str) -> PartnerVoucher:
        _purchase, voucher = self.register.lock_purchase(code, self.partner)
        now = datetime.now(UTC)
        redemption = voucher.redeem(external_service_id, now)
        self.session.add(redemption)
        return PartnerVoucher.from_voucher(voucher, now)

    def cancel(self, code: str) -> Cancelled:
        purchase, voucher = self.register.lock_purchase(code, self.partner)
        refund = purchase.cancel(voucher, datetime.now(UTC))
        return Cancelled(
            code=voucher.code,
            status="CANCELLED",
            scope="TRANSACTION",
            refunded_at=refund.refunded_at,
        )
