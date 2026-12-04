"""Fans Postgres notifications out to the connected browsers.

One `LISTEN` connection per API process. Events only say what changed; clients
refetch. That makes a lost event cheap to recover from: whenever events may have
been missed, subscribers get a single `resync`.
"""

import asyncio
import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field

import psycopg
from sqlalchemy.engine import make_url

from app.events.notify import CHANNEL

logger = logging.getLogger(__name__)

QUEUE_SIZE = 100
MAX_BACKOFF_SECONDS = 3.0


@dataclass(frozen=True)
class Event:
    name: str
    data: dict[str, str | None] = field(default_factory=dict)


RESYNC = Event("resync")


class EventBroker:
    def __init__(self, database_url: str, queue_size: int = QUEUE_SIZE) -> None:
        # psycopg wants a plain DSN, without SQLAlchemy's driver suffix.
        url = make_url(database_url).set(drivername="postgresql")
        self._dsn = url.render_as_string(hide_password=False)
        self._queue_size = queue_size
        self._subscribers: set[asyncio.Queue[Event]] = set()
        self._task: asyncio.Task[None] | None = None
        self.listening = asyncio.Event()

    def start(self) -> None:
        self._task = asyncio.create_task(self._listen())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task

    @contextmanager
    def subscribe(self) -> Iterator[asyncio.Queue[Event]]:
        queue: asyncio.Queue[Event] = asyncio.Queue(self._queue_size)
        self._subscribers.add(queue)
        try:
            yield queue
        finally:
            self._subscribers.discard(queue)

    def publish(self, event: Event) -> None:
        for queue in self._subscribers:
            if queue.full():
                # A client this far behind only needs to be told to refetch.
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(RESYNC)
            else:
                queue.put_nowait(event)

    async def _listen(self) -> None:
        backoff = 0.5
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(
                    self._dsn, autocommit=True, connect_timeout=5
                ) as connection:
                    await connection.execute(f"LISTEN {CHANNEL}")
                    self.listening.set()
                    backoff = 0.5
                    # Anything committed while we were not listening is gone.
                    self.publish(RESYNC)
                    async for notification in connection.notifies():
                        self.publish(Event("change", json.loads(notification.payload)))
            # Anything at all: if this task ends, live updates silently stop.
            except Exception:
                logger.warning("event listener failed; reconnecting", exc_info=True)
            self.listening.clear()
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, MAX_BACKOFF_SECONDS)
