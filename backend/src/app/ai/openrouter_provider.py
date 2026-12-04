"""OpenRouter, which offers free models behind an OpenAI-compatible API.

It uses Chat Completions through the OpenAI SDK. Free models are hosted by many
vendors, so the ways an answer can be unusable differ from OpenAI's own.
"""

import logging
import time
from functools import cached_property

import httpx2
import openai
from openai.types.chat import ChatCompletion
from pydantic import BaseModel

from app.ai.provider import (
    AIError,
    AIErrorCode,
    Completion,
    error_for_status,
    parse_output,
)

logger = logging.getLogger(__name__)

BASE_URL = "https://openrouter.ai/api/v1"
MAX_OUTPUT_TOKENS = 16_000


class OpenRouterProvider:
    name = "openrouter"

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        max_retries: int = 1,
        http_client: httpx2.AsyncClient | None = None,
    ) -> None:
        self.model = model
        self._api_key = api_key
        self._max_retries = max_retries
        self._http_client = http_client

    @cached_property
    def _client(self) -> openai.AsyncOpenAI:
        return openai.AsyncOpenAI(
            api_key=self._api_key,
            base_url=BASE_URL,
            max_retries=self._max_retries,
            http_client=self._http_client,
        )

    async def complete[T: BaseModel](
        self, system: str, prompt: str, schema: type[T]
    ) -> Completion[T]:
        started = time.monotonic()
        try:
            response = await self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=MAX_OUTPUT_TOKENS,
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema.__name__,
                        "schema": schema.model_json_schema(),
                        "strict": True,
                    },
                },
                # Only route to hosts that honor the schema instead of ignoring it.
                extra_body={"provider": {"require_parameters": True}},
            )
        except openai.APITimeoutError as error:
            raise AIError(AIErrorCode.TIMEOUT) from error
        except openai.APIConnectionError as error:
            raise AIError(AIErrorCode.UNAVAILABLE) from error
        except openai.APIStatusError as error:
            logger.warning(
                "openrouter returned %s: %s", error.status_code, error.message
            )
            raise AIError(_error_code(error.status_code)) from error
        except openai.OpenAIError as error:
            logger.exception("openrouter client error")
            raise AIError(AIErrorCode.INTERNAL) from error

        text = _answer(response)
        usage = response.usage
        return Completion(
            output=parse_output(text, schema),
            # With a router model, this names the model that actually answered.
            model=response.model,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            latency_ms=round((time.monotonic() - started) * 1000),
        )


def _error_code(status: int) -> AIErrorCode:
    # 402 is a spent allowance; 408 is the upstream model timing out.
    if status == 402:
        return AIErrorCode.RATE_LIMITED
    if status == 408:
        return AIErrorCode.TIMEOUT
    return error_for_status(status)


def _answer(response: ChatCompletion) -> str:
    """The text of a 200 response, after ruling out the ways it holds none."""
    if not response.choices:
        # An upstream failure can arrive as `{"error": ...}` with status 200.
        error = (response.model_extra or {}).get("error")
        logger.warning("openrouter returned no choices: %s", error)
        status = error.get("code") if isinstance(error, dict) else None
        raise AIError(
            _error_code(status) if isinstance(status, int) else AIErrorCode.UNAVAILABLE
        )
    choice = response.choices[0]
    # Compared as plain text: `error` is not one of OpenAI's finish reasons.
    reason = str(choice.finish_reason)
    if reason == "content_filter" or choice.message.refusal:
        raise AIError(AIErrorCode.REFUSAL)
    if reason == "length":
        raise AIError(AIErrorCode.TRUNCATED)
    if reason == "error":
        raise AIError(AIErrorCode.UNAVAILABLE)
    if reason != "stop":
        raise AIError(AIErrorCode.INVALID_OUTPUT)
    return choice.message.content or ""
