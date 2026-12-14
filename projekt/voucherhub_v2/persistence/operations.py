from collections.abc import Callable
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import CheckConstraint, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..requests import RequestIdentity
from .base import Base, Instant


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (
        CheckConstraint("scope <> ''"),
        CheckConstraint("operation <> ''"),
        CheckConstraint("request_hash ~ '^[0-9a-f]{64}$'"),
        CheckConstraint("response_status IN (200, 201)"),
        CheckConstraint("jsonb_typeof(response_body) = 'object'"),
    )

    scope: Mapped[str] = mapped_column(String(100), primary_key=True)
    request_key: Mapped[UUID] = mapped_column(primary_key=True)
    operation: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    response_status: Mapped[int]
    response_body: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[Instant] = mapped_column(server_default=func.now())

    def identity(self) -> RequestIdentity:
        return RequestIdentity(
            self.scope, self.request_key, self.operation, self.request_hash
        )


class IdempotentWrites:
    def __init__(self, session: Session):
        self.session = session

    def execute(
        self,
        identity: RequestIdentity,
        action: Callable[[], BaseModel],
        *,
        status: int = 200,
    ) -> tuple[int, dict]:
        # Hold the lock through the commit of both the operation and its response.
        self.session.execute(
            text("SELECT pg_advisory_xact_lock(CAST(:key AS bigint))"),
            {"key": identity.lock_id},
        )
        previous = self.session.get(
            IdempotencyKey, (identity.scope, identity.request_key)
        )
        if previous is not None:
            identity.require_same_request(previous.identity())
            return previous.response_status, previous.response_body

        result = action().model_dump(mode="json")
        self.session.add(
            IdempotencyKey(
                scope=identity.scope,
                request_key=identity.request_key,
                operation=identity.operation,
                request_hash=identity.request_hash,
                response_status=status,
                response_body=result,
            )
        )
        self.session.flush()
        return status, result
