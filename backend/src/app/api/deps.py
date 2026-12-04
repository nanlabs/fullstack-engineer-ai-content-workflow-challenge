from typing import Annotated

from fastapi import Depends, Request

from app.events.broker import EventBroker
from app.services.generation import GenerationRunner


def get_runner(request: Request) -> GenerationRunner:
    runner: GenerationRunner = request.app.state.runner
    return runner


Runner = Annotated[GenerationRunner, Depends(get_runner)]


def get_broker(request: Request) -> EventBroker:
    broker: EventBroker = request.app.state.broker
    return broker


Broker = Annotated[EventBroker, Depends(get_broker)]
