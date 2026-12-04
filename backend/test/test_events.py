import asyncio
import json
import uuid
from collections.abc import AsyncIterator

import pytest
import uvicorn
from httpx import AsyncClient
from sqlalchemy import text

from app.config import get_settings
from app.db import get_sessionmaker
from app.events.broker import RESYNC, Event, EventBroker
from app.events.notify import notify
from app.main import create_app
from conftest import create_campaign

TIMEOUT = 10


async def next_event(queue: asyncio.Queue[Event]) -> Event:
    return await asyncio.wait_for(queue.get(), TIMEOUT)


@pytest.fixture
async def broker() -> AsyncIterator[EventBroker]:
    broker = EventBroker(get_settings().database_url)
    broker.start()
    await asyncio.wait_for(broker.listening.wait(), TIMEOUT)
    yield broker
    await broker.stop()


async def test_only_committed_changes_are_announced(broker: EventBroker) -> None:
    lost, kept = uuid.uuid4(), uuid.uuid4()
    with broker.subscribe() as queue:
        async with get_sessionmaker()() as session:
            await notify(session, lost)
            await session.rollback()
            await notify(session, kept)
            await session.commit()

        event = await next_event(queue)

    assert event == Event("change", {"campaign_id": str(kept), "piece_id": None})


async def test_losing_the_database_connection_ends_in_a_resync(
    broker: EventBroker,
) -> None:
    with broker.subscribe() as queue:
        async with get_sessionmaker()() as session:
            await session.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = current_database() AND query LIKE 'LISTEN %'"
                )
            )

        assert await next_event(queue) == RESYNC
        assert broker.listening.is_set()


async def test_a_garbled_notification_does_not_stop_the_listener(
    broker: EventBroker,
) -> None:
    with broker.subscribe() as queue:
        async with get_sessionmaker()() as session:
            await session.execute(
                text("SELECT pg_notify('content_events', 'not json')")
            )
            await session.commit()

        assert await next_event(queue) == RESYNC


def test_a_client_that_falls_behind_is_told_to_resync() -> None:
    broker = EventBroker(get_settings().database_url, queue_size=2)
    with broker.subscribe() as queue:
        for _ in range(3):
            broker.publish(Event("change"))

        assert (queue.qsize(), queue.get_nowait()) == (1, RESYNC)


async def test_the_broker_starts_while_the_database_is_down() -> None:
    broker = EventBroker("postgresql+psycopg://nobody@127.0.0.1:1/none")
    broker.start()
    await asyncio.sleep(0.1)

    assert not broker.listening.is_set()
    await broker.stop()


@pytest.fixture
async def server() -> AsyncIterator[str]:
    """A real server: streaming responses cannot be tested in-process."""
    config = uvicorn.Config(
        create_app(),
        host="127.0.0.1",
        port=0,
        log_level="warning",
        timeout_graceful_shutdown=1,
    )
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    async with asyncio.timeout(TIMEOUT):
        while not server.started:  # noqa: ASYNC110 - uvicorn offers no event
            await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    await task


async def test_a_change_reaches_a_connected_client(server: str) -> None:
    async with (
        AsyncClient(base_url=server, timeout=TIMEOUT) as client,
        client.stream("GET", "/api/events") as stream,
    ):
        assert stream.headers["content-type"].startswith("text/event-stream")
        lines = stream.aiter_lines()

        async def wait_for(name: str) -> dict[str, str]:
            async with asyncio.timeout(TIMEOUT):
                async for line in lines:
                    if line == f"event: {name}":
                        data: dict[str, str] = json.loads(
                            (await anext(lines)).removeprefix("data: ")
                        )
                        return data
            raise AssertionError(f"stream ended before {name}")

        await wait_for("ready")
        async with AsyncClient(base_url=server) as other:
            campaign = await create_campaign(other)
        change = await wait_for("change")

    assert change["campaign_id"] == campaign["id"]
