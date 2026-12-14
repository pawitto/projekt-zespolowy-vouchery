from datetime import datetime
from decimal import Decimal
from typing import Annotated

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Identity,
    MetaData,
    Numeric,
)
from sqlalchemy.orm import DeclarativeBase, mapped_column

SCHEMA = "v2"

RecordId = Annotated[
    int, mapped_column(BigInteger, Identity(always=True), primary_key=True)
]
Amount = Annotated[Decimal, mapped_column(Numeric(14, 2))]
Rate = Annotated[Decimal, mapped_column(Numeric(9, 2))]
Instant = Annotated[datetime, mapped_column(DateTime(timezone=True))]


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)


def required_text(column: str) -> CheckConstraint:
    return CheckConstraint(f"btrim({column}) <> ''")


def positive_amount(column: str) -> CheckConstraint:
    return CheckConstraint(f"{column} BETWEEN 0.01 AND 999999999999.99")
