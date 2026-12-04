"""Tests run against a real Postgres (the compose one), in their own database."""

import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.config import Settings, get_settings
from app.db import Base, get_engine, get_sessionmaker
from app.main import create_app

TEST_DATABASE = "content_test"
BACKEND = Path(__file__).parents[1]


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    base = make_url(os.environ.get("TEST_DATABASE_URL", Settings().database_url))
    admin = base.set(drivername="postgresql", database="postgres")
    with psycopg.connect(
        admin.render_as_string(hide_password=False), autocommit=True
    ) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {TEST_DATABASE}")
    url = base.set(database=TEST_DATABASE).render_as_string(hide_password=False)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", url)
        get_settings.cache_clear()
        command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
        yield url


@pytest.fixture(autouse=True)
def settings_env(database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """A developer's `.env` must never make the tests call a real provider."""
    # Blank variables do not override the file (`env_ignore_empty`), so the
    # file has to be switched off.
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("AI_PROVIDER", "fake")
    for name in (
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "OPENROUTER_API_KEY",
        "ANTHROPIC_MODEL",
        "OPENAI_MODEL",
        "OPENROUTER_MODEL",
    ):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
async def clean_database(settings_env: None) -> AsyncIterator[None]:
    # A fresh engine per test: connections belong to the test's event loop.
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    async with get_engine().begin() as connection:
        await connection.execute(text(f"TRUNCATE {tables} CASCADE"))
    yield
    await get_engine().dispose()


@pytest.fixture
def app() -> FastAPI:
    return create_app()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def create_campaign(client: AsyncClient) -> dict[str, Any]:
    response = await client.post(
        "/api/campaigns",
        json={
            "name": "Spring launch",
            "brief": "Launch the ACME bottle.",
            "source_locale": "en-US",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


async def create_piece(
    client: AsyncClient, *, with_text: bool = False
) -> dict[str, Any]:
    campaign = await create_campaign(client)
    body: dict[str, Any] = {
        "kind": "headline",
        "name": "Hero",
        "brief": "A steel water bottle.",
    }
    if with_text:
        body["initial_text"] = {
            "headline": "Stay cold",
            "body": "A bottle that keeps up.",
        }
    response = await client.post(f"/api/campaigns/{campaign['id']}/content", json=body)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]
