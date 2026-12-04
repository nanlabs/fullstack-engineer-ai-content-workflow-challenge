"""The AI run lifecycle against Postgres, with a provider the test can hold back."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from pydantic import BaseModel
from sqlalchemy import func, select, update

from app.ai.fake_provider import FakeProvider
from app.ai.provider import AIError, AIErrorCode, Completion
from app.ai.registry import ProviderRegistry
from app.ai.tasks import Draft, TextAnalysis, Translation
from app.db import get_sessionmaker
from app.main import create_app
from app.models import AIGeneration, ContentPiece
from app.services.generation import GenerationRunner
from conftest import create_piece


class ScriptedProvider(FakeProvider):
    """The fake, plus gates and failures per kind of task."""

    def __init__(self) -> None:
        super().__init__()
        self.gates: dict[type[BaseModel], asyncio.Event] = {}
        self.failures: dict[type[BaseModel], Exception] = {}
        self.prompts: list[str] = []
        self.started: dict[type[BaseModel], asyncio.Event] = {}

    def called(self, schema: type[BaseModel]) -> asyncio.Event:
        return self.started.setdefault(schema, asyncio.Event())

    def hold(self, schema: type[BaseModel]) -> asyncio.Event:
        return self.gates.setdefault(schema, asyncio.Event())

    async def complete[T: BaseModel](
        self, system: str, prompt: str, schema: type[T]
    ) -> Completion[T]:
        self.prompts.append(prompt)
        self.called(schema).set()
        if schema in self.gates:
            await self.gates[schema].wait()
        if schema in self.failures:
            raise self.failures[schema]
        return await super().complete(system, prompt, schema)


@pytest.fixture
def provider() -> ScriptedProvider:
    return ScriptedProvider()


@pytest.fixture
async def app(provider: ScriptedProvider) -> AsyncIterator[FastAPI]:
    app = create_app(ProviderRegistry({"fake": provider}, "fake"))
    yield app
    await app.state.runner.shutdown()


@pytest.fixture
def runner(app: FastAPI) -> GenerationRunner:
    runner: GenerationRunner = app.state.runner
    return runner


async def read(client: AsyncClient, piece_id: str) -> dict[str, Any]:
    response = await client.get(f"/api/content/{piece_id}")
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


async def start(
    client: AsyncClient, piece: dict[str, Any], kind: str, **extra: Any
) -> Response:
    return await client.post(
        f"/api/content/{piece['id']}/generations",
        json={"expected_version": piece["version"], "kind": kind, **extra},
    )


async def translate(
    client: AsyncClient,
    source: dict[str, Any],
    target_version: int | None = None,
    **extra: Any,
) -> Response:
    return await start(
        client,
        source,
        "translate",
        target_locale="es-ES",
        expected_target_version=target_version,
        **extra,
    )


def code(response: Response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


async def translated(
    client: AsyncClient, runner: GenerationRunner
) -> tuple[dict[str, Any], dict[str, Any]]:
    source = await create_piece(client, with_text=True)
    response = await translate(client, source)
    assert response.status_code == 202, response.text
    await runner.drain()
    return await read(client, source["id"]), await read(
        client, response.json()["piece_id"]
    )


async def test_a_draft_is_applied_then_analyzed(
    client: AsyncClient, runner: GenerationRunner, provider: ScriptedProvider
) -> None:
    piece = await create_piece(client)
    gate = provider.hold(Draft)

    accepted = await start(client, piece, "generate", instructions="Be bold")
    busy = await read(client, piece["id"])
    gate.set()
    await runner.drain()
    done = await read(client, piece["id"])

    assert accepted.status_code == 202
    assert (busy["busy"], busy["allowed_actions"]) == (True, [])
    assert done["review_state"] == "ai_suggested"
    assert done["versions"][0]["origin"] == "ai_generation"
    assert done["versions"][0]["analysis"]["sentiment"] == "neutral"
    assert [run["status"] for run in done["generations"]] == ["succeeded", "succeeded"]
    draft_run = next(run for run in done["generations"] if run["kind"] == "generate")
    assert (draft_run["provider"], draft_run["model"]) == ("fake", "fake-1")
    assert draft_run["input_tokens"] > 0
    assert done["review_events"][0]["action"] == "ai_result"


async def test_nothing_else_can_write_while_a_draft_is_running(
    client: AsyncClient, provider: ScriptedProvider
) -> None:
    piece = await create_piece(client, with_text=True)
    provider.hold(Draft)
    assert (await start(client, piece, "generate")).status_code == 202
    busy = await read(client, piece["id"])

    edit = await client.put(
        f"/api/content/{piece['id']}/text",
        json={"expected_version": busy["version"], "headline": "Mine", "body": "Mine"},
    )
    review = await client.post(
        f"/api/content/{piece['id']}/transitions",
        json={"expected_version": busy["version"], "action": "mark_reviewed"},
    )
    second = await start(client, busy, "generate")
    translation = await translate(client, busy)

    for response in (edit, review, second, translation):
        assert code(response) == (409, "generation_running")


async def test_two_simultaneous_requests_start_one_run(
    client: AsyncClient, provider: ScriptedProvider
) -> None:
    piece = await create_piece(client)
    provider.hold(Draft)

    async with get_sessionmaker()() as blocker:
        await blocker.execute(
            select(ContentPiece)
            .where(ContentPiece.id == uuid.UUID(piece["id"]))
            .with_for_update()
        )
        requests = [
            asyncio.create_task(start(client, piece, "generate")) for _ in range(2)
        ]
        await asyncio.sleep(0.2)
        await blocker.rollback()
    responses = await asyncio.gather(*requests)

    assert sorted(response.status_code for response in responses) == [202, 409]


async def test_two_first_translations_into_one_locale_create_one_piece(
    client: AsyncClient, provider: ScriptedProvider
) -> None:
    source = await create_piece(client, with_text=True)
    provider.hold(Translation)

    async with get_sessionmaker()() as blocker:
        await blocker.execute(
            select(ContentPiece)
            .where(ContentPiece.id == uuid.UUID(source["id"]))
            .with_for_update()
        )
        requests = [asyncio.create_task(translate(client, source)) for _ in range(2)]
        await asyncio.sleep(0.2)
        await blocker.rollback()
    responses = await asyncio.gather(*requests)

    assert sorted(response.status_code for response in responses) == [202, 409]
    assert len((await read(client, source["id"]))["translations"]) == 1


@pytest.mark.parametrize(
    ("failure", "error_code"),
    [
        (AIError(AIErrorCode.REFUSAL), "refusal"),
        (AIError(AIErrorCode.RATE_LIMITED), "rate_limited"),
        (RuntimeError("secret detail"), "internal"),
    ],
)
async def test_a_failed_run_is_readable_and_changes_no_content(
    client: AsyncClient,
    runner: GenerationRunner,
    provider: ScriptedProvider,
    failure: Exception,
    error_code: str,
) -> None:
    piece = await create_piece(client, with_text=True)
    provider.failures[Draft] = failure

    await start(client, piece, "generate")
    await runner.drain()
    after = await read(client, piece["id"])

    assert (after["review_state"], after["headline"]) == ("draft", "Stay cold")
    assert after["generations"][0]["error_code"] == error_code
    assert after["last_error"] and "secret" not in after["last_error"]
    assert "generate" in after["allowed_actions"]


async def test_a_slow_model_times_out(
    client: AsyncClient, runner: GenerationRunner, provider: ScriptedProvider
) -> None:
    piece = await create_piece(client)
    provider.hold(Draft)
    runner.timeout = 0.05

    await start(client, piece, "generate")
    await runner.drain()

    assert (await read(client, piece["id"]))["generations"][0][
        "error_code"
    ] == "timeout"


async def test_a_failed_analysis_keeps_the_draft(
    client: AsyncClient, runner: GenerationRunner, provider: ScriptedProvider
) -> None:
    piece = await create_piece(client)
    provider.failures[TextAnalysis] = AIError(AIErrorCode.UNAVAILABLE)

    await start(client, piece, "generate")
    await runner.drain()
    after = await read(client, piece["id"])

    assert after["review_state"] == "ai_suggested"
    assert after["versions"][0]["analysis"] is None
    assert after["last_error"] is None
    assert "analyze" in after["allowed_actions"]


async def test_editing_does_not_wait_for_analysis(
    client: AsyncClient, runner: GenerationRunner, provider: ScriptedProvider
) -> None:
    piece = await create_piece(client)
    gate = provider.hold(TextAnalysis)
    await start(client, piece, "generate")
    # Being asked to analyze means the draft has been applied.
    await provider.called(TextAnalysis).wait()
    draft = await read(client, piece["id"])

    edit = await client.put(
        f"/api/content/{piece['id']}/text",
        json={"expected_version": draft["version"], "headline": "Mine", "body": "Mine"},
    )
    gate.set()
    await runner.drain()
    after = await read(client, piece["id"])

    assert edit.status_code == 200
    # The analysis landed on the version it read, not on the newer one.
    assert after["versions"][0]["analysis"] is None
    assert after["versions"][1]["analysis"] is not None
    assert after["version"] == edit.json()["version"]


async def test_manual_analysis_annotates_approved_content_without_changing_it(
    client: AsyncClient, runner: GenerationRunner, provider: ScriptedProvider
) -> None:
    piece = await create_piece(client, with_text=True)
    for action in ("mark_reviewed", "approve"):
        piece = (
            await client.post(
                f"/api/content/{piece['id']}/transitions",
                json={"expected_version": piece["version"], "action": action},
            )
        ).json()
    gate = provider.hold(TextAnalysis)

    first = await start(client, piece, "analyze")
    second = await start(client, piece, "analyze")
    gate.set()
    await runner.drain()
    after = await read(client, piece["id"])

    assert first.status_code == 202
    assert code(second) == (409, "generation_running")
    assert after["versions"][0]["analysis"]["keywords"]
    assert (after["version"], after["review_state"]) == (piece["version"], "approved")


async def test_there_is_nothing_to_analyze_or_translate_without_text(
    client: AsyncClient,
) -> None:
    piece = await create_piece(client)

    assert code(await start(client, piece, "analyze")) == (409, "invalid_transition")
    assert code(await translate(client, piece)) == (409, "invalid_transition")


async def test_translation_creates_a_linked_piece(
    client: AsyncClient, runner: GenerationRunner
) -> None:
    source, target = await translated(client, runner)

    assert (target["locale"], target["review_state"]) == ("es-ES", "ai_suggested")
    assert target["source"]["headline"] == source["headline"]
    assert target["versions"][0]["source_version_id"] == source["versions"][0]["id"]
    assert target["versions"][0]["localization"]["back_translation"]
    assert [item["id"] for item in source["translations"]] == [target["id"]]
    assert "generate" not in target["allowed_actions"]
    assert code(await start(client, target, "generate")) == (409, "invalid_transition")


async def test_translating_again_reuses_the_piece_and_checks_its_version(
    client: AsyncClient, runner: GenerationRunner
) -> None:
    source, target = await translated(client, runner)

    unseen = await translate(client, source)
    stale = await translate(client, source, target["version"] - 1)
    again = await translate(client, source, target["version"])
    await runner.drain()
    after = await read(client, target["id"])

    assert code(unseen) == code(stale) == (409, "version_conflict")
    assert again.json()["piece_id"] == target["id"]
    assert [version["number"] for version in after["versions"]] == [2, 1]


async def test_an_approved_translation_is_not_overwritten(
    client: AsyncClient, runner: GenerationRunner
) -> None:
    source, target = await translated(client, runner)
    for action in ("mark_reviewed", "approve"):
        target = (
            await client.post(
                f"/api/content/{target['id']}/transitions",
                json={"expected_version": target["version"], "action": action},
            )
        ).json()

    assert code(await translate(client, source, target["version"])) == (
        409,
        "invalid_transition",
    )
    same = await start(client, source, "translate", target_locale="en-US")
    assert code(same) == (422, "validation_error")


async def test_a_changed_source_marks_its_translations(
    client: AsyncClient, runner: GenerationRunner
) -> None:
    source, target = await translated(client, runner)
    fixed = await client.put(
        f"/api/content/{target['id']}/text",
        json={
            "expected_version": target["version"],
            "headline": "Frío",
            "body": "Todo el día.",
        },
    )
    assert fixed.json()["source_changed"] is False

    await client.put(
        f"/api/content/{source['id']}/text",
        json={"expected_version": source["version"], "headline": "New", "body": "New"},
    )

    assert (await read(client, target["id"]))["source_changed"] is True


async def test_regenerating_rejected_text_shows_the_model_both(
    client: AsyncClient, runner: GenerationRunner, provider: ScriptedProvider
) -> None:
    piece = await create_piece(client, with_text=True)
    await start(client, piece, "generate")
    await runner.drain()
    piece = await read(client, piece["id"])
    rejected = (
        await client.post(
            f"/api/content/{piece['id']}/transitions",
            json={
                "expected_version": piece["version"],
                "action": "reject",
                "comment": "Too long",
            },
        )
    ).json()
    provider.prompts.clear()

    await start(client, rejected, "generate", instructions="Too long")
    await runner.drain()

    assert rejected["headline"] in provider.prompts[0]
    assert "<reviewer_feedback>\nToo long" in provider.prompts[0]


async def test_shutdown_marks_running_work_as_interrupted(
    client: AsyncClient, runner: GenerationRunner, provider: ScriptedProvider
) -> None:
    piece = await create_piece(client)
    provider.hold(Draft)
    await start(client, piece, "generate")
    await provider.called(Draft).wait()

    await runner.shutdown()

    assert (await read(client, piece["id"]))["generations"][0][
        "error_code"
    ] == "interrupted"


async def orphan_run(client: AsyncClient, runner: GenerationRunner) -> str:
    """A `running` row with no task behind it, as a killed process leaves."""
    piece = await create_piece(client)
    original, runner.start = runner.start, lambda run_id: None  # type: ignore[method-assign]
    await start(client, piece, "generate")
    runner.start = original  # type: ignore[method-assign]
    return str(piece["id"])


async def test_startup_recovery_releases_orphaned_runs(
    client: AsyncClient, runner: GenerationRunner
) -> None:
    piece_id = await orphan_run(client, runner)

    await runner.recover()
    after = await read(client, piece_id)

    assert after["busy"] is False
    assert after["generations"][0]["error_code"] == "interrupted"


async def test_reading_a_piece_expires_a_stale_run_and_ignores_its_late_result(
    client: AsyncClient, runner: GenerationRunner
) -> None:
    piece_id = await orphan_run(client, runner)
    assert (await read(client, piece_id))["busy"] is True
    async with get_sessionmaker()() as session:
        run_id = await session.scalar(
            update(AIGeneration)
            .values(created_at=func.now() - timedelta(minutes=6))
            .returning(AIGeneration.id)
        )
        await session.commit()
    assert run_id is not None

    expired = await read(client, piece_id)
    runner.start(run_id)
    await runner.drain()

    assert expired["generations"][0]["error_code"] == "interrupted"
    assert (await read(client, piece_id))["versions"] == []


async def test_a_failure_is_forgotten_once_someone_writes_newer_text(
    client: AsyncClient, runner: GenerationRunner, provider: ScriptedProvider
) -> None:
    piece = await create_piece(client, with_text=True)
    provider.failures[Draft] = AIError(AIErrorCode.UNAVAILABLE)
    await start(client, piece, "generate")
    await runner.drain()
    failed = await read(client, piece["id"])

    edited = await client.put(
        f"/api/content/{piece['id']}/text",
        json={
            "expected_version": failed["version"],
            "headline": "Mine",
            "body": "Mine",
        },
    )

    assert failed["last_error"]
    assert edited.json()["last_error"] is None


async def test_a_result_for_an_expired_run_is_dropped(
    client: AsyncClient, runner: GenerationRunner, provider: ScriptedProvider
) -> None:
    piece = await create_piece(client)
    gate = provider.hold(Draft)
    await start(client, piece, "generate")
    await provider.called(Draft).wait()
    async with get_sessionmaker()() as session:
        await session.execute(
            update(AIGeneration).values(created_at=func.now() - timedelta(minutes=6))
        )
        await session.commit()
    expired = await read(client, piece["id"])

    gate.set()
    await runner.drain()
    after = await read(client, piece["id"])

    assert expired["busy"] is False
    assert (after["versions"], after["version"]) == ([], expired["version"])
    assert after["generations"][0]["error_code"] == "interrupted"


async def test_two_simultaneous_analyses_are_serialized_by_the_row_lock(
    client: AsyncClient, provider: ScriptedProvider
) -> None:
    piece = await create_piece(client, with_text=True)
    provider.hold(TextAnalysis)

    async with get_sessionmaker()() as blocker:
        await blocker.execute(
            select(ContentPiece)
            .where(ContentPiece.id == uuid.UUID(piece["id"]))
            .with_for_update()
        )
        requests = [
            asyncio.create_task(start(client, piece, "analyze")) for _ in range(2)
        ]
        await asyncio.sleep(0.2)
        await blocker.rollback()
    accepted, refused = sorted(
        await asyncio.gather(*requests), key=lambda r: r.status_code
    )

    # Analysis bumps no version, so without the lock both would pass the check
    # and the loser would surface as a database conflict instead.
    assert accepted.status_code == 202
    assert code(refused) == (409, "generation_running")


async def test_a_first_translation_written_by_hand_tracks_its_source(
    client: AsyncClient, runner: GenerationRunner, provider: ScriptedProvider
) -> None:
    source = await create_piece(client, with_text=True)
    provider.failures[Translation] = AIError(AIErrorCode.UNAVAILABLE)
    target_id = (await translate(client, source)).json()["piece_id"]
    await runner.drain()
    target = await read(client, target_id)

    written = await client.put(
        f"/api/content/{target_id}/text",
        json={
            "expected_version": target["version"],
            "headline": "Frío",
            "body": "Todo.",
        },
    )
    await client.put(
        f"/api/content/{source['id']}/text",
        json={"expected_version": source["version"], "headline": "New", "body": "New"},
    )

    assert written.json()["source_changed"] is False
    assert (await read(client, target_id))["source_changed"] is True


async def test_an_odd_provider_name_is_a_validation_error(client: AsyncClient) -> None:
    piece = await create_piece(client)

    response = await client.post(
        f"/api/content/{piece['id']}/generations",
        content=rb'{"expected_version":1,"kind":"generate","provider":"\ud800"}',
        headers={"content-type": "application/json"},
    )

    assert code(response) == (422, "validation_error")
