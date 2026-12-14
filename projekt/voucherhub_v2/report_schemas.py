import csv
from datetime import UTC, datetime
from decimal import Decimal
from io import StringIO
from typing import Annotated, Self

from pydantic import BaseModel, Field, PlainSerializer
from pydantic.json_schema import SkipJsonSchema

from .persistence import Transaction
from .sale_schemas import Receipt, TransactionView

DecimalText = Annotated[
    Decimal, PlainSerializer(lambda value: f"{value:.2f}", return_type=str)
]


class TransactionPage(BaseModel):
    items: list[TransactionView]
    total: int


class Allocation(BaseModel):
    code: str
    base_price: DecimalText
    markup_percent: DecimalText
    markup_amount: DecimalText
    price_paid: DecimalText


class TransactionDetails(Receipt):
    allocations: list[Allocation] = Field(min_length=1)
    refunded_at: datetime | SkipJsonSchema[None] = None

    @classmethod
    def from_transaction(
        cls, transaction: Transaction, *, instant: datetime | None = None
    ) -> Self:
        receipt = Receipt.from_transaction(
            transaction, instant=instant or datetime.now(UTC)
        )
        return cls(
            **receipt.model_dump(),
            allocations=[
                Allocation.model_validate(voucher, from_attributes=True)
                for voucher in transaction.vouchers
            ],
            refunded_at=transaction.refund.refunded_at if transaction.refund else None,
        )


class Balance(BaseModel):
    partner_id: int
    sales: DecimalText
    refunds: DecimalText
    partner_net: DecimalText
    markup_net: DecimalText


class Report(BaseModel):
    month: str
    items: list[Balance]

    def to_csv(self) -> str:
        output = StringIO()
        writer = csv.DictWriter(
            output, fieldnames=["month", *Balance.model_fields], lineterminator="\n"
        )
        writer.writeheader()
        for item in self.items:
            writer.writerow({"month": self.month, **item.model_dump(mode="json")})
        return output.getvalue()
