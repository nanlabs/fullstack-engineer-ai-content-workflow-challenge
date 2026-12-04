from collections.abc import AsyncIterable

from fastapi import APIRouter
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.api.deps import Broker

router = APIRouter(tags=["events"])


@router.get("/events", response_class=EventSourceResponse)
async def events(broker: Broker) -> AsyncIterable[ServerSentEvent]:
    """Server-sent events: `ready`, then `change` and `resync` as they happen."""
    with broker.subscribe() as queue:
        # Sent only once subscribed, so a client that refetches now misses nothing.
        yield ServerSentEvent(event="ready", data={})
        while True:
            event = await queue.get()
            yield ServerSentEvent(event=event.name, data=event.data)
