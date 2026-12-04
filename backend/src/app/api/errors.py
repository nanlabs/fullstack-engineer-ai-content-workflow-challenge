"""Maps exceptions to the one error shape."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm.exc import StaleDataError

from app.domain.review import InvalidTransition
from app.errors import AppError, ErrorCode

logger = logging.getLogger(__name__)

UNIQUE_VIOLATION = "23505"
CHANGED = "This content changed while you were working. Reload and try again."


def _response(error: AppError) -> JSONResponse:
    return JSONResponse(
        {"code": error.code, "detail": error.detail}, status_code=error.status
    )


async def _app_error(_: Request, error: AppError) -> JSONResponse:
    return _response(error)


async def _invalid_transition(_: Request, error: InvalidTransition) -> JSONResponse:
    return _response(AppError(ErrorCode.INVALID_TRANSITION, str(error)))


async def _stale_data(_: Request, error: StaleDataError) -> JSONResponse:
    return _response(AppError(ErrorCode.VERSION_CONFLICT, CHANGED))


async def _integrity_error(_: Request, error: IntegrityError) -> JSONResponse:
    # Row locks should prevent these; the unique indexes are the backstop.
    if getattr(error.orig, "sqlstate", None) != UNIQUE_VIOLATION:
        raise error
    return _response(AppError(ErrorCode.VERSION_CONFLICT, CHANGED))


async def _database_down(_: Request, error: OperationalError) -> JSONResponse:
    logger.error("database error: %s", error.orig)
    return _response(
        AppError(ErrorCode.DATABASE_UNAVAILABLE, "The database is unavailable.")
    )


async def _validation(_: Request, error: RequestValidationError) -> JSONResponse:
    problems = "; ".join(
        f"{'.'.join(str(part) for part in item['loc'][1:]) or 'body'}: {item['msg']}"
        for item in error.errors()
    )
    return _response(AppError(ErrorCode.VALIDATION_ERROR, problems))


def register_error_handlers(app: FastAPI) -> None:
    app.exception_handler(AppError)(_app_error)
    app.exception_handler(InvalidTransition)(_invalid_transition)
    app.exception_handler(StaleDataError)(_stale_data)
    app.exception_handler(IntegrityError)(_integrity_error)
    app.exception_handler(OperationalError)(_database_down)
    app.exception_handler(RequestValidationError)(_validation)
