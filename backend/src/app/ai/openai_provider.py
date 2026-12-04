import logging
import time
from functools import cached_property

import httpx2
import openai
from openai.types.responses import Response
from pydantic import BaseModel

from app.ai.provider import (
    AIError,
    AIErrorCode,
    Completion,
    error_for_status,
    parse_output,
)

logger = logging.getLogger(__name__)

MAX_OUTPUT_TOKENS = 16_000


class OpenAIProvider:
    name = "openai"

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
            max_retries=self._max_retries,
            http_client=self._http_client,
        )

    async def complete[T: BaseModel](
        self, system: str, prompt: str, schema: type[T]
    ) -> Completion[T]:
        started = time.monotonic()
        try:
            response = await self._client.responses.create(
                model=self.model,
                instructions=system,
                input=prompt,
                max_output_tokens=MAX_OUTPUT_TOKENS,
                # Campaign briefs are not ours to leave stored at the vendor.
                store=False,
                text={
                    "format": {
                        "type": "json_schema",
                        "name": schema.__name__,
                        # AI schemas forbid extra keys and have no defaults,
                        # which is what strict mode requires.
                        "schema": schema.model_json_schema(),
                        "strict": True,
                    }
                },
            )
        except openai.APITimeoutError as error:
            raise AIError(AIErrorCode.TIMEOUT) from error
        except openai.APIConnectionError as error:
            raise AIError(AIErrorCode.UNAVAILABLE) from error
        except openai.APIStatusError as error:
            logger.warning("openai returned %s: %s", error.status_code, error.message)
            raise AIError(error_for_status(error.status_code)) from error
        except openai.OpenAIError as error:
            logger.exception("openai client error")
            raise AIError(AIErrorCode.INTERNAL) from error

        _check_status(response)
        usage = response.usage
        return Completion(
            output=parse_output(response.output_text, schema),
            model=response.model,
            input_tokens=usage.input_tokens if usage else 0,
            output_tokens=usage.output_tokens if usage else 0,
            latency_ms=round((time.monotonic() - started) * 1000),
        )


def _check_status(response: Response) -> None:
    """Rule out every way a 200 response can still hold no usable answer."""
    if response.status == "failed":
        code = response.error.code if response.error else None
        logger.warning("openai response failed: %s", code)
        if code == "rate_limit_exceeded":
            raise AIError(AIErrorCode.RATE_LIMITED)
        raise AIError(AIErrorCode.UNAVAILABLE)
    if response.status == "incomplete":
        reason = (
            response.incomplete_details.reason if response.incomplete_details else None
        )
        if reason == "max_output_tokens":
            raise AIError(AIErrorCode.TRUNCATED)
        if reason == "content_filter":
            raise AIError(AIErrorCode.REFUSAL)
        raise AIError(AIErrorCode.INVALID_OUTPUT)
    if any(
        part.type == "refusal"
        for item in response.output
        if item.type == "message"
        for part in item.content
    ):
        raise AIError(AIErrorCode.REFUSAL)
