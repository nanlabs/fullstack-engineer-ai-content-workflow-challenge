# ACME content workflow

Fullstack challenge solution (requirements: `docs/challenge.md`): campaigns,
AI-generated and localized content, human review, live updates. FastAPI +
PostgreSQL in `backend/`, React + TypeScript + Vite in `frontend/`.

## Hard rules

- **Optimize for review.** Small, direct code. No abstraction without a second
  real use. No new infrastructure or dependency without a reason in the docs.
- **The server owns the workflow.** Review-state transitions live in one pure
  module; routes and UI never set a state directly.
- **Never hold a database transaction open across an AI call.**
- **AI output is untrusted.** Check the stop reason, validate against the
  schema, and never publish it without a human action. User content goes into
  prompts as delimited data, not instructions.
- **No secrets in git.** Keys come from the environment. The app must start and
  be usable with no key (fake provider, clearly labeled in the UI).
- **Public fork.** No personal notes or correspondence in commits.
- Python through `uv`, JavaScript through `pnpm`. Never `pip`, `npm`, `yarn`.
- Schema changes need an Alembic migration.

## Commands

```bash
make up         # whole stack in Docker, http://localhost:8080
make setup      # install dependencies
make dev        # Postgres in Docker; API :8000 and web :5173 with reload
make check      # lint, typecheck, test, build
make format
cd backend && uv run pytest test/test_health.py -q
cd backend && uv run alembic revision --autogenerate -m "message"
cd frontend && pnpm vitest run src/test/ContentPage.test.tsx
```

Postgres is published on host port 5433.

## Conventions

- Backend: ruff, mypy strict, async SQLAlchemy 2, psycopg 3, Pydantic at every
  boundary. Package root is `backend/src/app`, tests in `backend/test`.
- Frontend: Biome (tabs, double quotes), TanStack Query for server state,
  Tailwind. TypeScript strict, no `any`.
- Comments explain why. Commits are conventional (`feat:`, `fix:`, `docs:`,
  `chore:`), one reviewable step each.
- Docs: plain present tense, concrete paths and commands.

## Where things are

- Code tour, API and how-to-change checklists: `docs/onboarding.md`.
- Design and tradeoffs: `docs/architecture.md`, `docs/ai-design.md`.
- Workflows: `.claude/skills/implementation-plan` before a cross-cutting change,
  `.claude/skills/pr-review` before submitting.

## Git

`origin` is the fork, `upstream` is the challenge repo. Work on
`feat/ai-content-workflow`. Do not push to `upstream`, and do not open or
comment on anything there without the user's approval.
