import logging
import time
from functools import cached_property

import anthropic
import httpx2
from pydantic import BaseModel

from app.ai.provider import (
    AIError,
    AIErrorCode,
    Completion,
    error_for_status,
    parse_output,
)

logger = logging.getLogger(__name__)

# Room for thinking, a long translation and its back-translation, while still
# short enough not to need streaming.
MAX_TOKENS = 16_000


class AnthropicProvider:
    name = "anthropic"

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
    def _client(self) -> anthropic.AsyncAnthropic:
        return anthropic.AsyncAnthropic(
            api_key=self._api_key,
            max_retries=self._max_retries,
            http_client=self._http_client,
        )

    async def complete[T: BaseModel](
        self, system: str, prompt: str, schema: type[T]
    ) -> Completion[T]:
        started = time.monotonic()
        try:
            # `create`, not `parse`: `parse` raises before we can read why a
            # response is unusable (refusal, truncation).
            message = await self._client.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "effort": "low",
                    "format": {
                        "type": "json_schema",
                        "schema": anthropic.transform_schema(schema),
                    },
                },
            )
        # Timeout first: it subclasses the connection error.
        except anthropic.APITimeoutError as error:
            raise AIError(AIErrorCode.TIMEOUT) from error
        except anthropic.APIConnectionError as error:
            raise AIError(AIErrorCode.UNAVAILABLE) from error
        except anthropic.APIStatusError as error:
            logger.warning(
                "anthropic returned %s: %s", error.status_code, error.message
            )
            raise AIError(error_for_status(error.status_code)) from error
        except anthropic.AnthropicError as error:
            logger.exception("anthropic client error")
            raise AIError(AIErrorCode.INTERNAL) from error

        if message.stop_reason == "refusal":
            raise AIError(AIErrorCode.REFUSAL)
        if message.stop_reason == "max_tokens":
            raise AIError(AIErrorCode.TRUNCATED)
        if message.stop_reason != "end_turn":
            logger.warning("anthropic stopped with %s", message.stop_reason)
            raise AIError(AIErrorCode.INVALID_OUTPUT)
        # The model thinks first, so the text is not necessarily the first block.
        text = "".join(block.text for block in message.content if block.type == "text")
        return Completion(
            output=parse_output(text, schema),
            model=message.model,
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
            latency_ms=round((time.monotonic() - started) * 1000),
        )
