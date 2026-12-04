# Onboarding

From a fresh clone to making a change.

## Run it

Whole stack in Docker (nothing else to install):

```bash
docker compose up --build
```

- Web: <http://localhost:8080>
- API docs: <http://localhost:8000/api/docs>

For development with reload you need [uv](https://docs.astral.sh/uv/), Node 24
or newer and [pnpm](https://pnpm.io):

```bash
make setup   # install dependencies
make dev     # Postgres in Docker, API on :8000, web on :5173
make check   # lint, typecheck, tests, build
make format
```

`make dev` and the Docker stack both use port 8000; run one at a time
(`make down` stops the containers).

## Configuration

Everything has a local default. To change something, copy `.env.example` to
`.env`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `AI_PROVIDER` | `auto` | `auto`, `anthropic`, `openai`, `openrouter`, `fake` |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY` | empty | Enable real providers |
| `ANTHROPIC_MODEL`, `OPENAI_MODEL`, `OPENROUTER_MODEL` | see `.env.example` | Model ids |
| `WEB_PORT`, `API_PORT`, `POSTGRES_PORT` | 8080, 8000, 5433 | Host ports |
| `DATABASE_URL` | local Postgres on 5433 | Used when the API and tests run on the host |

`API_PORT` and `WEB_PORT` apply to Docker only; `make dev` uses 8000 and 5173.
If you change `POSTGRES_PORT`, change the port in `DATABASE_URL` too.

Restart the API after changing `.env` (`docker compose up -d` recreates it).

## Try the workflow

1. **Create sample campaign** on the dashboard.
2. Open "Landing page hero" and **Generate draft**. Open the same page in a
   second window to watch it update.
3. **Mark reviewed**, **Approve**, **Reopen**, then **Reject** with a comment and
   **Regenerate**: the comment is already in the feedback box.
4. **Translate** to another language and open the translation: original,
   back-translation and notes sit next to it.
5. Edit the original and watch the translation say "Source changed".
6. With the fake provider, write `[fail]` in the instructions to see how a
   provider error looks.

## Read the code in this order

| # | File | What you learn |
| --- | --- | --- |
| 1 | `backend/src/app/domain/review.py` | Every workflow rule |
| 2 | `backend/src/app/models.py` | Tables and constraints |
| 3 | `backend/src/app/services/content.py` | The shape of a safe mutation |
| 4 | `backend/src/app/services/generation.py` | The AI run lifecycle |
| 5 | `backend/src/app/ai/provider.py`, `tasks.py` | Contract and prompts |
| 6 | `backend/src/app/ai/anthropic_provider.py` | Handling a real response |
| 7 | `backend/src/app/events/broker.py`, `api/events.py` | Live updates |
| 8 | `backend/src/app/api/`, `schemas.py` | Thin routes, request and response bodies, one error shape |
| 9 | `frontend/src/hooks/useLiveEvents.ts` | Reconnect and refetch |
| 10 | `frontend/src/components/Editor.tsx` | Not losing unsaved text |
| 11 | `backend/test/test_generation.py` | The edge cases, as examples |

## API

| Method and path (prefix `/api`) | Purpose |
| --- | --- |
| `GET /campaigns`, `POST /campaigns` | List with state counts; create |
| `GET /campaigns/{id}` | Campaign with its pieces |
| `POST /campaigns/{id}/content` | Create a piece |
| `GET /content/{id}` | Piece, allowed actions, history, translations |
| `PUT /content/{id}/text` | Human edit |
| `POST /content/{id}/transitions` | `mark_reviewed`, `approve`, `reject`, `reopen` |
| `POST /content/{id}/generations` | `generate`, `translate`, `analyze`; returns `202` |
| `GET /providers` | Configured providers |
| `GET /events` | Server-sent events |
| `GET /health` | Process and database check |

Errors are `{"code": "...", "detail": "..."}`: `404 not_found`, `409
version_conflict | invalid_transition | generation_running`, `422
validation_error`, `400 provider_unavailable`, `503 database_unavailable`.

## Tests

| Suite | Covers |
| --- | --- |
| `backend/test/test_review.py` | Every state and action pair |
| `backend/test/test_api.py` | CRUD, review flow, conflicts, error shape |
| `backend/test/test_generation.py` | Run lifecycle, races, failures, recovery |
| `backend/test/test_providers.py` | Real SDK clients against mock responses |
| `backend/test/test_events.py` | Broker, and SSE against a real server |
| `frontend/src/test/` | Allowed actions, unsaved edits, reconnect |

Backend tests need Postgres: `make test` starts it. They create and use a
separate `content_test` database, and force the fake provider, so a key in your
`.env` is never used.

```bash
cd backend && uv run pytest test/test_generation.py -q
cd frontend && pnpm vitest run src/test/ContentPage.test.tsx
```

## How to change things

### Add a provider

1. Write `ai/<name>_provider.py` with `name`, `model` and `complete()` as in
   `ai/provider.py`. Check the stop reason before parsing; raise `AIError`.
2. Add its key and model to `config.py`, `.env.example` and `compose.yml`.
3. Register it in `ai/registry.py`.
4. Add mock-transport cases to `test/test_providers.py`.

### Add a review state or action

1. Edit `domain/review.py`: `ReviewState`, `Action`, `TRANSITIONS`, and for an
   action also `PieceAction` and the tuple in `allowed_actions`.
2. For an action, add it to `ReviewAction` in `schemas.py`.
3. Update `LEGAL` in `test/test_review.py`.
4. Create a migration (states and actions are checked strings) and write it by
   hand: autogenerate does not detect changes to check constraints.
5. Mirror it in the frontend: `api/types.ts`, `labels.ts`,
   `components/ui.tsx` (`STATE_STYLES`), `components/ReviewActions.tsx` and
   `components/History.tsx`.

### Add a field

1. Column in `models.py`, then:
   ```bash
   make migrate
   cd backend && uv run alembic revision --autogenerate -m "add field"
   uv run alembic upgrade head && uv run alembic check
   ```
2. Add it to `schemas.py` and the service that writes it.
3. Mirror it in `frontend/src/api/types.ts`.

## Debugging

```bash
docker compose logs -f backend
docker compose exec db psql -U content -c \
  "select kind, status, error_code, model, latency_ms from ai_generations order by created_at desc limit 10"
curl -N http://localhost:8080/api/events     # watch live events
```

| Symptom | Likely cause |
| --- | --- |
| Port already in use | Change `WEB_PORT`, `API_PORT` or `POSTGRES_PORT` in `.env` |
| A second clone interferes with the first | The compose project name is fixed (`content-workflow`); stop one |
| Badge stays "reconnecting…" | API is down: check `docker compose logs backend` |
| "The provider 'x' is not configured" | `AI_PROVIDER` names a provider without a key |
| Run fails with `bad_request` | The model id or a request parameter was rejected |
| Piece stuck on "AI is writing" | A run older than 5 minutes expires when the piece is read; restarting the API also releases it |
| Start over | `docker compose down -v` deletes the database volume |

## Next

- [Architecture](architecture.md)
- [AI design](ai-design.md)
