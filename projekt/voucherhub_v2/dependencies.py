from collections.abc import Callable, Iterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Path, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .access import Account, Role
from .errors import ApplicationError
from .persistence import Operator, Partner
from .persistence.operations import IdempotentWrites
from .requests import RequestIdentity
from .schemas import Error

partner_token = HTTPBearer(
    scheme_name="partnerToken", bearerFormat="JWT", auto_error=False
)
operator_token = HTTPBearer(
    scheme_name="operatorToken", bearerFormat="JWT", auto_error=False
)


def errors(*statuses: int) -> dict:
    return {status: {"model": Error} for status in (*statuses, 500, 503)}


def session_scope(request: Request) -> Iterator[Session]:
    with request.app.state.database.transaction() as session:
        yield session


DbSession = Annotated[Session, Depends(session_scope, scope="function")]
PathId = Annotated[int, Path(ge=1, le=2**63 - 1)]
PartnerFilter = Annotated[int | None, Query(ge=1, le=2**63 - 1)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=2**63 - 1)]


async def empty_body(request: Request) -> None:
    if await request.body():
        raise ApplicationError("VALIDATION_ERROR")


def request_key(
    request: Request,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> UUID:
    if len(request.headers.getlist("Idempotency-Key")) != 1:
        raise ApplicationError("VALIDATION_ERROR", "Idempotency-Key")
    return key


class PostOperation:
    def __init__(
        self,
        request: Request,
        response: Response,
        session: DbSession,
        key: Annotated[UUID, Depends(request_key)],
    ):
        self.request = request
        self.response = response
        self.writes = IdempotentWrites(session)
        self.key = key

    def execute(
        self,
        account: Account | None,
        action: Callable[[], BaseModel],
        data: BaseModel | None = None,
    ) -> dict:
        route = self.request.scope["route"]
        identity = RequestIdentity.for_post(
            account,
            self.key,
            route.operation_id,
            self.request.url.path,
            data.model_dump(mode="json") if data is not None else None,
        )
        status, body = self.writes.execute(
            identity, action, status=route.status_code or 200
        )
        self.response.status_code = status
        return body


Write = Annotated[PostOperation, Depends(PostOperation)]


def bearer(request: Request, credentials: HTTPAuthorizationCredentials | None) -> str:
    if "authorization" not in request.headers:
        raise ApplicationError("NOT_AUTHENTICATED")
    if credentials is None or len(request.headers.getlist("authorization")) != 1:
        raise ApplicationError("INVALID_TOKEN")
    return credentials.credentials


def current_partner(
    request: Request,
    session: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(partner_token)],
) -> Partner:
    return request.app.state.auth.authenticate(
        session, bearer(request, credentials), Role.PARTNER
    )


def current_operator(
    request: Request,
    session: DbSession,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(operator_token)
    ],
) -> Operator:
    return request.app.state.auth.authenticate(
        session, bearer(request, credentials), Role.OPERATOR
    )


CurrentPartner = Annotated[Partner, Depends(current_partner)]
CurrentOperator = Annotated[Operator, Depends(current_operator)]
