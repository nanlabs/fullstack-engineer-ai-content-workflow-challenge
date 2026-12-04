# ACME Global Media: AI content workflow

Solution to the [NaNLABS fullstack challenge](docs/challenge.md). Teams create
campaigns, let a model draft and localize content, and review every suggestion
before it is approved. All open browsers update live.

FastAPI + PostgreSQL + React (Vite), Anthropic and OpenAI SDKs (plus OpenRouter free models), Docker.

![Reviewing an AI draft](docs/screenshots/review.png)

## Run it

```bash
docker compose up --build
```

- Web: <http://localhost:8080> (click **Create sample campaign**)
- API docs: <http://localhost:8000/api/docs>

No API key is needed: without one the app uses an offline **fake provider**,
labeled as such in the UI. For real drafts:

```bash
cp .env.example .env     # set ANTHROPIC_API_KEY, OPENAI_API_KEY or OPENROUTER_API_KEY
docker compose up --build
```

### Develop on the host

Requires Docker, [uv](https://docs.astral.sh/uv/), Node 24+ and
[pnpm](https://pnpm.io).

```bash
make setup   # install backend and frontend dependencies
make dev     # Postgres in Docker, API on :8000, web on :5173
make check   # lint, typecheck, tests, build
```

## What it does

| Requirement | Where |
| --- | --- |
| Campaigns with content pieces | Dashboard and campaign page; `/api/campaigns` |
| AI drafts (headline, body) | **Generate draft** / **Regenerate** with instructions |
| Translation and localization | **Translate**: a linked piece per locale, with notes and back-translation |
| Keywords, tone, sentiment | Automatic after each AI version; **Analyze** for human text |
| Review workflow | Draft → Suggested by AI → Reviewed → Approved / Rejected, plus reopen |
| Accept, edit, reject | **Mark reviewed**, edit in place, **Approve**, **Reject** with a reason |
| Real-time updates | Server-sent events fed by Postgres `LISTEN/NOTIFY` |
| Model vendors | Anthropic, OpenAI and OpenRouter behind one protocol; pick per draft or translation when several are configured |

![Reviewing a translation](docs/screenshots/translation.png)

## Documentation

- [Architecture](docs/architecture.md): diagrams, data model, workflow,
  concurrency, tradeoffs.
- [AI design](docs/ai-design.md): prompts, structured output, failure modes,
  prompt injection, what is not verified.
- [Onboarding](docs/onboarding.md): code tour, API, tests, how to extend it.

## Layout

| Path | Contents |
| --- | --- |
| `backend/src/app/` | `domain` (rules), `services`, `ai`, `events`, `api` |
| `backend/migrations/` | Alembic |
| `backend/test/` | pytest against a real Postgres |
| `frontend/src/` | `pages`, `components`, `hooks`, `api`, `test` |
| `compose.yml` | Postgres, API, nginx serving the web app and proxying `/api` |
| `.github/workflows/ci.yml` | Lint, types, tests, build, and a compose smoke test |

Biome replaces the `.prettierrc.js` and `eslint.config.mjs` of the suggested
layout: one tool for formatting and linting. The backend uses ruff and mypy
(strict).

## Decisions and tradeoffs

| Decision | Reason | Tradeoff |
| --- | --- | --- |
| Python + FastAPI | Typed request and response models; async suits slow model calls | Background work needs care without a job queue |
| **REST** rather than GraphQL | The domain is resources plus a few commands, with one client. Status codes carry conflicts well, and OpenAPI comes free | The detail endpoint returns more than some views need |
| **SSE** rather than WebSockets | Only the server pushes | A second channel would be needed for presence or co-editing |
| Postgres `LISTEN/NOTIFY` | Events are delivered only on commit, with no extra service | Not durable; clients refetch after any gap |
| `202` + in-process tasks | Nobody waits on a request, everyone sees progress | Assumes one API process; a job queue is the next step |
| Server-owned state machine | One pure module; the UI renders `allowed_actions` | The UI waits for the server to know what is possible |
| Versioned text, optimistic lock and row lock | No lost updates between people, or between people and the model | Conflicts are reported, not merged |
| Own provider protocol, **no LangChain** | The "chain" is generate or translate, then analyze: a few lines of code | Revisit with tools, retrieval or branching |
| No Redis, Kafka or Kubernetes | Nothing here needs them yet | |
| Fake provider | The full flow runs, and is tested, without keys or cost | Placeholder text, clearly labeled |

The longer version is in [architecture](docs/architecture.md#tradeoffs).

## AI design in short

- Three structured calls: generate, translate (with localization notes and a
  back-translation), analyze.
- Model output is untrusted: stop reason first, then schema validation. A bad
  answer fails the run and leaves content untouched.
- User text goes into prompts as delimited data. That reduces prompt injection
  risk; the real limits are no tools and mandatory human approval.
- Every run records provider, model, prompt version, tokens and latency.

## Testing

`make check` runs ruff, mypy, pytest (against Postgres), Biome, `tsc`, Vitest
and the production build. CI runs the same and then starts the compose stack.

The backend tests cover each review transition, stale writes, double
generation, simultaneous first translations, failures of each provider
(through the real SDK clients with mocked HTTP), interrupted and expired runs,
and live events over a real server.

**Real models:** on 2026-12-04, ten runs (drafts, one translation to `es-ES`,
analyses) through OpenRouter's free router all succeeded.

**Not verified:** the Anthropic and OpenAI adapters have only been tested against
mocked responses.

## Assumptions

- "Reviewed" means a person has read the text; approval is a second, explicit
  step. Editing AI text counts as reviewing it.
- A campaign has one source language; translations are made from original
  pieces, not from other translations.
- Everyone using the app is a trusted team member.
- Content is short marketing copy: a headline and a body.
- Any original with text can be translated, reviewed or not: translations have
  their own review.
- Changing an original does not revoke an approved translation. It is flagged
  "Source changed" and a person decides.

## Limitations

- No authentication, roles or rate limiting. Ports bind to `127.0.0.1`.
- One API process.
- No pagination, deletion, campaign editing or version restore.
- No evaluation of model output quality.

## Next steps

1. Authentication and roles (who may approve), then per-team spend limits.
2. Move AI runs to a worker with a durable queue, so the API can scale out.
3. An eval set for the three prompts.
4. Frontend types generated from OpenAPI.
5. Side-by-side provider comparison and a version diff view.
6. Browser end-to-end tests in CI.

## How AI tools were used

I built this with Claude Code. From the challenge brief and my constraints it
produced a written plan, which went through two rounds of review by separate AI
reviewers before implementation. Claude Code then wrote the code, tests and
documentation in small commits. The project rules and the planning and review
workflows it followed are in [CLAUDE.md](CLAUDE.md) and
[.claude/skills](.claude/skills). After the first version I added a requirement:
the app must be able to use real models at no cost, which is why OpenRouter's
free models are supported.

What was checked, beyond the automated tests: the Docker stack was driven by a
temporary script with two browser sessions (live updates, stale saves, review
flow, translation), and with the API and the database restarted underneath it.
A final round of AI review of the branch, and mutation checks on the key tests,
followed. Together these found problems that were then fixed, among them nginx
keeping a stale address after the API container was recreated, real keys in
`.env` leaking into the tests, and a guard against late model results that no
test exercised.
