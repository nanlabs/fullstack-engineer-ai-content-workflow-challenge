# Architecture

One React app, one FastAPI process, one PostgreSQL database. People manage
campaigns and content pieces; a model drafts, localizes and analyzes text; a
person decides what gets approved; every open browser sees changes as they
happen.

- [System](#system)
- [Data model](#data-model)
- [Review workflow](#review-workflow)
- [Generation lifecycle](#generation-lifecycle)
- [Concurrency](#concurrency)
- [Real-time updates](#real-time-updates)
- [Tradeoffs](#tradeoffs)
- [Limits](#limits)

## System

```mermaid
flowchart LR
  B[Browser<br/>React + TanStack Query] -- REST /api --> N[nginx]
  N --> A[FastAPI<br/>one process]
  A -- "SSE /api/events" --> N
  A <-- "SQL" --> P[(PostgreSQL)]
  P -- "LISTEN / NOTIFY" --> A
  A -- "asyncio tasks" --> M[Anthropic / OpenAI / OpenRouter / fake]
```

| Part | Role | Code |
| --- | --- | --- |
| Routes | HTTP in, HTTP out; no rules | `backend/src/app/api/` |
| Schemas | Request and response bodies, shared by routes and services | `backend/src/app/schemas.py` |
| Domain | The review state machine, pure functions | `backend/src/app/domain/review.py` |
| Services | Transactions, locking, AI run lifecycle | `backend/src/app/services/` |
| AI | Provider protocol, three prompts, adapters | `backend/src/app/ai/` |
| Events | `NOTIFY` on write, one `LISTEN` per process | `backend/src/app/events/` |
| Web | Three pages; server state lives in TanStack Query | `frontend/src/` |

Routes call services; services use the domain, the AI layer and the database.
The domain imports nothing from the rest of the app, and the provider adapters
know nothing about routes or tables.

## Data model

```mermaid
erDiagram
  campaigns ||--o{ content_pieces : has
  content_pieces ||--o{ content_pieces : "translated into"
  content_pieces ||--o{ content_versions : "text history"
  content_pieces ||--o{ ai_generations : "AI runs"
  content_pieces ||--o{ review_events : "audit trail"
  ai_generations |o--o{ content_versions : produced

  content_pieces {
    string kind
    string locale
    uuid source_piece_id "set on translations"
    string review_state
    uuid current_version_id
    int version "optimistic lock"
  }
  content_versions {
    int number
    text headline
    text body
    string origin "human, ai_generation, ai_translation"
    uuid source_version_id "translated from"
    jsonb analysis
    jsonb localization
  }
  ai_generations {
    string kind "generate, translate, analyze"
    string status "running, succeeded, failed"
    string provider
    string model
    string prompt_version
    int input_tokens
    int output_tokens
    int latency_ms
  }
```

- **A translation is a content piece**, linked by `source_piece_id`. It has its
  own review state, history and lock, so a Spanish reviewer never blocks the
  English one. `(source_piece_id, locale)` is unique.
- **Text is append-only.** Every edit or AI result adds a `content_versions`
  row and moves `current_version_id`. The one column written later is
  `analysis`.
- **`source_version_id` records what was translated.** When it differs from the
  original's current version, the UI shows "Source changed". A human fix of a
  translation carries it forward.
- **`ai_generations` is both job state and audit log**: inputs, provider, model,
  prompt version, tokens, latency and error.
- Two foreign key cycles (piece and current version; version and the run that
  produced it) are added after table creation in the initial migration.

## Review workflow

```mermaid
stateDiagram-v2
  [*] --> draft
  draft --> ai_suggested : AI result
  draft --> reviewed : mark reviewed (needs text)
  draft --> draft : edit
  ai_suggested --> ai_suggested : AI result
  ai_suggested --> reviewed : mark reviewed, edit
  ai_suggested --> rejected : reject
  reviewed --> approved : approve
  reviewed --> rejected : reject (comment required)
  reviewed --> ai_suggested : AI result
  reviewed --> reviewed : edit
  rejected --> ai_suggested : AI result
  rejected --> reviewed : edit
  approved --> reviewed : reopen
```

- All rules live in `domain/review.py`. Nothing else assigns a state.
- The server sends `allowed_actions` with each piece and the UI renders buttons
  from it. The one exception is the translations list on an original, which
  also explains why a locale is unavailable (busy, approved, rejected); the
  server enforces the rules either way.
- Approved text is locked until someone reopens it.
- A human edit of AI text lands in `reviewed`: the person has read and changed
  it. Approval is still a separate action.
- Rejecting requires a comment. Regenerating afterwards pre-fills it as
  feedback for the model.

## Generation lifecycle

An AI call takes seconds, so the request returns `202` at once and no database
transaction stays open while the model works (`services/generation.py`).

```mermaid
sequenceDiagram
  participant U as Browser A
  participant API
  participant DB as PostgreSQL
  participant AI as Model
  participant V as Browser B

  U->>API: POST /content/{id}/generations {expected_version}
  API->>DB: lock piece, check, insert run "running", NOTIFY, commit
  API-->>U: 202 + run
  DB-->>API: notification
  API-->>V: SSE "change" (B shows "AI is writing")
  API->>DB: read inputs, close session
  API->>AI: structured call (120 s timeout)
  AI-->>API: JSON
  API->>DB: lock piece, add version, state = ai_suggested, queue analysis, NOTIFY, commit
  API-->>U: SSE "change"
  API-->>V: SSE "change"
  API->>AI: analyze the new version
  API->>DB: write analysis, NOTIFY, commit
```

| Situation | Outcome |
| --- | --- |
| Refusal, truncation, bad output, provider error | Run `failed` with a user-safe message; content unchanged |
| Analysis fails | Only the analysis run fails; the draft stays |
| Model call exceeds 120 s | Run `failed (timeout)` |
| API shuts down | Tasks are cancelled and marked `interrupted` |
| API is killed | At startup, leftover `running` runs are marked `interrupted` |
| Failure cannot be written (database down) | Retried with backoff; a run still `running` after 5 minutes expires when its piece is next read or written (an open page re-reads a busy piece every 30 s) |
| A late result arrives for a finished run | Ignored: every finisher locks the run and acts only if it is `running` |

## Concurrency

Two layers: an optimistic lock for people, a row lock for the check-then-write.

- Every change sends the `version` the client saw. A mismatch is `409
  version_conflict`.
- Each mutation runs `SELECT ... FOR UPDATE` on the piece, then checks and
  writes in the same transaction.
- While a generate or translate run is `running`, edits, transitions and new
  writing runs on that piece are `409 generation_running`. An AI result never
  overwrites work its requester had not seen.
- Analysis only annotates a version. It does not block editing and does not bump
  `version`.
- Translation names both versions: the original's `expected_version` and the
  translation's `expected_target_version` (`null`: it must not exist yet).
  Locks are always taken original first.
- Backstops in the schema: partial unique indexes allow one writing run per
  piece and one analysis per version, and one translation per locale.

The browser has a matching rule. When someone starts typing, the editor pins
the version it started from and saves with it. A live update never replaces
unsaved text; the page says the content changed and a save is refused rather
than silently overwriting (`frontend/src/components/Editor.tsx`).

## Real-time updates

```
write transaction --pg_notify--> Postgres --> EventBroker (1 LISTEN) --> queue per client --> SSE
```

- `NOTIFY` is transactional: a rolled-back change is never announced.
- Events say only *what* changed (`campaign_id`, `piece_id`). The browser
  refetches through REST, so there is one read path and no state to merge.
- Anything that may have lost events ends in `resync`: the listener
  reconnecting, or a client queue overflowing.
- `GET /api/events` sends `ready` once subscribed, then `change` and `resync`,
  with keep-alive pings.
- `EventSource` reconnects dropped connections itself but gives up on an HTTP
  error, such as nginx's 502 while the API restarts. The hook
  (`hooks/useLiveEvents.ts`) creates a new one with backoff.
- nginx re-resolves the API's address, so recreating the API container does not
  require restarting the web container.

## Tradeoffs

| Choice | Why | Cost / when to change |
| --- | --- | --- |
| REST | Resources plus a few commands, one client. OpenAPI docs for free | GraphQL earns its schema and subscription layer with several clients that need different shapes |
| SSE, not WebSockets | Traffic is server to client only; plain HTTP; built-in reconnect | WebSockets if clients start sending (presence, co-editing) |
| `LISTEN/NOTIFY`, not Redis or Kafka | Already have Postgres; events tied to commit | A broker for high volume, durable replay or many consumers |
| In-process asyncio tasks, not a queue | Smallest thing that works for seconds-long calls | Assumes **one API process**. Next step: a jobs table with workers (`SKIP LOCKED`) or a real queue |
| Refetch everything on any event | Always correct; related pieces affect each other | Targeted invalidation or event payloads once data grows |
| Row lock plus version column | Clear conflicts for people, no races inside the server | Per-field merging or CRDTs for true co-editing |
| Own provider protocol, no LangChain | Three single structured calls chained in a few lines | A framework when there are tools, retrieval or branching chains |
| Hand-written frontend types | Small surface, one file to read | Generate from OpenAPI to prevent drift |

## Limits

- No authentication or roles. Reviewer names are free text. Ports bind to
  `127.0.0.1` only, since anyone who can reach the API can spend AI credits.
- One API process (see above).
- Lists are capped (100 campaigns, 30 history entries), not paginated.
- Browsers allow about six SSE connections per origin over HTTP/1.1, so a
  seventh tab waits. HTTP/2 removes the limit.
- No deletion, campaign editing, version restore, rich text or assets.

## Next

- [AI design](ai-design.md): prompts, structured output, failure handling.
- [Onboarding](onboarding.md): run it and read the code in order.
