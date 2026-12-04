"""The whole contract a model vendor has to satisfy: one structured call."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ValidationError


class AIErrorCode(StrEnum):
    REFUSAL = "refusal"
    TRUNCATED = "truncated"
    INVALID_OUTPUT = "invalid_output"
    RATE_LIMITED = "rate_limited"
    TIMEOUT = "timeout"
    AUTH = "auth"
    BAD_REQUEST = "bad_request"
    UNAVAILABLE = "unavailable"
    INTERRUPTED = "interrupted"
    INTERNAL = "internal"


# Shown to users, so they never carry vendor error bodies.
MESSAGES = {
    AIErrorCode.REFUSAL: "The model declined to write this. Adjust the brief and try again.",
    AIErrorCode.TRUNCATED: "The model ran out of output space before finishing.",
    AIErrorCode.INVALID_OUTPUT: "The model returned an answer in an unexpected shape.",
    AIErrorCode.RATE_LIMITED: "The AI provider is rate limiting requests. Try again shortly.",
    AIErrorCode.TIMEOUT: "The AI provider took too long to answer.",
    AIErrorCode.AUTH: "The AI provider rejected the API key.",
    AIErrorCode.BAD_REQUEST: "The AI provider rejected the request. Check the model name.",
    AIErrorCode.UNAVAILABLE: "The AI provider is unavailable. Try again shortly.",
    AIErrorCode.INTERRUPTED: "The run was interrupted before it finished. Try again.",
    AIErrorCode.INTERNAL: "Something went wrong while running the AI task.",
}


class AIError(Exception):
    def __init__(self, code: AIErrorCode) -> None:
        super().__init__(MESSAGES[code])
        self.code = code
        self.message = MESSAGES[code]


@dataclass(frozen=True)
class Completion[T: BaseModel]:
    output: T
    # As reported by the response, which can be more specific than what we asked for.
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


class Provider(Protocol):
    name: str
    model: str

    async def complete[T: BaseModel](
        self, system: str, prompt: str, schema: type[T]
    ) -> Completion[T]: ...


def parse_output[T: BaseModel](text: str, schema: type[T]) -> T:
    """Schema-constrained output is still untrusted: validate it ourselves."""
    try:
        return schema.model_validate_json(text)
    except ValidationError as error:
        raise AIError(AIErrorCode.INVALID_OUTPUT) from error


def error_for_status(status: int) -> AIErrorCode:
    if status in (401, 403):
        return AIErrorCode.AUTH
    if status in (400, 404, 413, 422):
        return AIErrorCode.BAD_REQUEST
    if status == 429:
        return AIErrorCode.RATE_LIMITED
    if status >= 500:
        return AIErrorCode.UNAVAILABLE
    return AIErrorCode.INTERNAL
