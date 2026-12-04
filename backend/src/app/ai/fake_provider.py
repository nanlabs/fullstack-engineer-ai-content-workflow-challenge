"""An offline provider, so the whole workflow runs without an API key.

Its output is deterministic and visibly fake. Writing `[fail]` in the
instructions makes it fail, to demonstrate the error path.
"""

import asyncio
import json
import re
from collections import Counter

from pydantic import BaseModel

from app.ai.provider import AIError, AIErrorCode, Completion, parse_output
from app.ai.tasks import Draft, TextAnalysis, Translation

FAIL_MARKER = "[fail]"
_BLOCK = re.compile(r"<(\w+)>\n(.*?)\n</\1>", re.DOTALL)


class FakeProvider:
    name = "fake"
    model = "fake-1"

    def __init__(self, delay: float = 0.0) -> None:
        self._delay = delay

    async def complete[T: BaseModel](
        self, system: str, prompt: str, schema: type[T]
    ) -> Completion[T]:
        await asyncio.sleep(self._delay)
        blocks = dict(_BLOCK.findall(prompt))
        if FAIL_MARKER in blocks.get("reviewer_feedback", ""):
            raise AIError(AIErrorCode.UNAVAILABLE)
        output = json.dumps(self._answer(system, blocks, schema))
        return Completion(
            output=parse_output(output, schema),
            model=self.model,
            input_tokens=len(prompt.split()),
            output_tokens=len(output.split()),
            latency_ms=round(self._delay * 1000),
        )

    def _answer(
        self, system: str, blocks: dict[str, str], schema: type[BaseModel]
    ) -> dict[str, object]:
        if schema is TextAnalysis:
            words = re.findall(
                r"[^\W\d_]{4,}", f"{blocks['headline']} {blocks['body']}".lower()
            )
            return {
                "keywords": [word for word, _ in Counter(words).most_common(5)],
                "tone": "placeholder (fake provider)",
                "sentiment": "neutral",
            }
        feedback = blocks.get("reviewer_feedback")
        note = f" Revised for: {feedback}" if feedback else ""
        if schema is Translation:
            locale = re.search(r" to ([\w-]+)\. Localize", system)
            tag = f"[{locale.group(1) if locale else '??'}]"
            return {
                "headline": f"{tag} {blocks['source_headline']}"[:300],
                "body": f"{tag} {blocks['source_body']}{note}"[:10_000],
                "localization_notes": [
                    "Fake provider: the text is tagged, not translated."
                ],
                "back_translation": f"{blocks['source_headline']}\n{blocks['source_body']}",
            }
        assert schema is Draft
        return {
            "headline": f"Meet {blocks['content_name']} (fake draft)",
            "body": f"{blocks['content_brief']}\nPart of {blocks['campaign_name']}.{note}"[
                :10_000
            ],
        }
