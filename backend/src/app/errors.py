"""Failures the API reports to clients, all shaped as `{code, detail}`."""

from enum import StrEnum


class ErrorCode(StrEnum):
    NOT_FOUND = "not_found"
    VERSION_CONFLICT = "version_conflict"
    INVALID_TRANSITION = "invalid_transition"
    GENERATION_RUNNING = "generation_running"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    VALIDATION_ERROR = "validation_error"
    DATABASE_UNAVAILABLE = "database_unavailable"


STATUS = {
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.VERSION_CONFLICT: 409,
    ErrorCode.INVALID_TRANSITION: 409,
    ErrorCode.GENERATION_RUNNING: 409,
    ErrorCode.PROVIDER_UNAVAILABLE: 400,
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.DATABASE_UNAVAILABLE: 503,
}


class AppError(Exception):
    def __init__(self, code: ErrorCode, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail

    @property
    def status(self) -> int:
        return STATUS[self.code]
