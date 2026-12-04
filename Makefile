.PHONY: setup up down db migrate api web dev check lint format typecheck test build

# Full stack in Docker: http://localhost:8080
up:
	docker compose up --build

down:
	docker compose down

# Host development: Postgres in Docker, API and web with hot reload.
setup:
	cd backend && uv sync
	cd frontend && pnpm install

db:
	docker compose up -d --wait db

migrate: db
	cd backend && uv run alembic upgrade head

api:
	cd backend && uv run uvicorn app.main:app --reload --port 8000 --timeout-graceful-shutdown 3

web:
	cd frontend && pnpm dev

dev: migrate
	$(MAKE) -j2 api web

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && pnpm lint

format:
	cd backend && uv run ruff check --fix . && uv run ruff format .
	cd frontend && pnpm format

typecheck:
	cd backend && uv run mypy
	cd frontend && pnpm typecheck

test: db
	cd backend && uv run pytest -q
	cd frontend && pnpm test

build:
	cd frontend && pnpm build

check: lint typecheck test build
