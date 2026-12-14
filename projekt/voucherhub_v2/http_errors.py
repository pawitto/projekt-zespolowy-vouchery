import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError, TimeoutError

from .errors import ApplicationError
from .schemas import Error

logger = logging.getLogger("uvicorn.error")


def response(error: ApplicationError) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if error.status == 401 else {}
    body = Error(code=error.code, detail=error.detail, field=error.field)
    return JSONResponse(
        body.model_dump(exclude_none=True), status_code=error.status, headers=headers
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApplicationError)
    async def application_error(_request: Request, error: ApplicationError):
        return response(error)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, error: RequestValidationError):
        location = error.errors()[0].get("loc", ())
        field = location[1] if len(location) >= 2 else None
        if field not in (
            "login",
            "password",
            "limit",
            "offset",
            "partner_id",
            "month",
            "transaction_id",
            "offer_id",
            "external_service_id",
            "version",
            "email",
            "code",
            "status",
            "kind",
            "enabled",
            "validity_days",
            "max_uses",
            "markup_percent",
            "offer_ids",
            "name",
            "description",
            "Idempotency-Key",
        ):
            field = None
        return response(ApplicationError("VALIDATION_ERROR", field))

    @app.middleware("http")
    async def handle_failure(request: Request, call_next):
        try:
            result = await call_next(request)
        except (OperationalError, InterfaceError, TimeoutError):
            result = response(ApplicationError("DATABASE_UNAVAILABLE"))
        except Exception as error:
            if isinstance(error, DBAPIError) and error.connection_invalidated:
                result = response(ApplicationError("DATABASE_UNAVAILABLE"))
            else:
                logger.error("Request failed (%s)", type(error).__name__)
                result = response(ApplicationError("INTERNAL_ERROR"))
        result.headers["Cache-Control"] = "no-store"
        return result
