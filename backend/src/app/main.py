from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.ai.registry import ProviderRegistry, build_registry
from app.api import campaigns, content, events, health, providers
from app.api.errors import register_error_handlers
from app.config import get_settings
from app.db import get_engine
from app.events.broker import EventBroker
from app.services.generation import GenerationRunner


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    runner: GenerationRunner = app.state.runner
    broker: EventBroker = app.state.broker
    broker.start()
    await runner.recover()
    yield
    await runner.shutdown()
    await broker.stop()
    await get_engine().dispose()


def create_app(registry: ProviderRegistry | None = None) -> FastAPI:
    app = FastAPI(
        title="ACME Content Workflow API",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.runner = GenerationRunner(registry or build_registry(get_settings()))
    app.state.broker = EventBroker(get_settings().database_url)
    register_error_handlers(app)
    for module in (health, campaigns, content, providers, events):
        app.include_router(module.router, prefix="/api")
    return app


app = create_app()
