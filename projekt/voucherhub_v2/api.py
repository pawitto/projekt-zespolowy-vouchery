from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .access import Role
from .authentication import Authentication, TokenService
from .dependencies import (
    CurrentOperator,
    CurrentPartner,
    DbSession,
    Limit,
    Offset,
    PathId,
    Write,
    current_operator,
    empty_body,
    errors,
)
from .http_errors import install_error_handlers
from .offer_routes import router as offer_router
from .persistence import Partner
from .persistence.database import Database
from .report_routes import router as report_router
from .sale_routes import router as sale_router
from .schemas import Health, Login, PartnerPage, PartnerProfile, Sync, Token
from .synchronization import CatalogSource, CatalogSync
from .voucher_routes import router as voucher_router

router = APIRouter()


@router.get(
    "/health",
    operation_id="getHealth",
    tags=["Publiczne"],
    summary="Stan usługi i bazy",
    responses=errors(),
)
def health(session: DbSession) -> Health:
    session.execute(text("SELECT 1"))
    return Health(status="ok", database="ok")


def login(request: Request, session: Session, role: Role, data: Login) -> Token:
    token, expiry = request.app.state.auth.login(
        session, role, data.login, data.password.get_secret_value()
    )
    return Token(access_token=token, token_type="bearer", expires_at=expiry)


@router.post(
    "/api/v2/partner/login",
    operation_id="loginPartner",
    tags=["Publiczne"],
    summary="Logowanie partnera",
    responses=errors(401, 403, 422),
)
def login_partner(data: Login, request: Request, session: DbSession) -> Token:
    return login(request, session, Role.PARTNER, data)


@router.post(
    "/api/v2/operator/login",
    operation_id="loginOperator",
    tags=["Publiczne"],
    summary="Logowanie operatora",
    responses=errors(401, 403, 422),
)
def login_operator(data: Login, request: Request, session: DbSession) -> Token:
    return login(request, session, Role.OPERATOR, data)


@router.get(
    "/api/v2/partner/me",
    operation_id="getMyProfile",
    tags=["Partner"],
    summary="Profil partnera",
    responses=errors(401, 403),
)
def my_profile(partner: CurrentPartner) -> PartnerProfile:
    return PartnerProfile.from_partner(partner)


@router.get(
    "/api/v2/operator/partners",
    operation_id="listPartners",
    dependencies=[Depends(current_operator)],
    tags=["Operator"],
    summary="Lista partnerów",
    responses=errors(401, 403, 422),
)
def list_partners(
    session: DbSession,
    limit: Limit = 25,
    offset: Offset = 0,
) -> PartnerPage:
    total = session.scalar(select(func.count()).select_from(Partner))
    partners = session.scalars(
        select(Partner).order_by(Partner.id).offset(offset).limit(limit)
    )
    return PartnerPage(
        items=[PartnerProfile.from_partner(item) for item in partners], total=total
    )


@router.post(
    "/api/v2/operator/partners/{partner_id}/sync",
    operation_id="syncCatalog",
    description=(
        "Import całego katalogu. Zmiana źródła wymaga wyłączenia brakujących ofert "
        "i zgodności nazw pod wspólnymi identyfikatorami. "
        "Błąd pozostawia poprzedni katalog i tryb."
    ),
    tags=["Operator"],
    summary="Synchronizacja katalogu partnera",
    dependencies=[Depends(empty_body)],
    response_model=Sync,
    responses=errors(401, 403, 404, 409, 422, 502),
)
def sync_catalog(
    partner_id: PathId,
    operator: CurrentOperator,
    session: DbSession,
    write: Write,
    request: Request,
) -> dict:
    sync = CatalogSync(session, request.app.state.catalog_source)
    return write.execute(operator.account(), lambda: sync.run(partner_id))


def create_app(database: Database, secret: str, source: CatalogSource) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            database.initialize()
            yield
        finally:
            database.close()

    app = FastAPI(title="VoucherHub – API grupy D", version="2.0.1", lifespan=lifespan)
    app.state.database = database
    app.state.auth = Authentication(TokenService(secret))
    app.state.catalog_source = source
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:8080", "http://localhost:8080"],
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        expose_headers=["WWW-Authenticate"],
    )
    app.include_router(router)
    app.include_router(offer_router)
    app.include_router(sale_router)
    app.include_router(voucher_router)
    app.include_router(report_router)
    return app
