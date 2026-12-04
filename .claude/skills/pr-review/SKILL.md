---
name: pr-review
description: Review this repo's feature branch or a PR end to end, normally a self-review before the submission PR is opened. Writes notes into .artifacts, verifies claims by running code, checks requirement coverage and fresh-clone setup, runs subagent rounds, and never posts to GitHub without approval. Use when asked to "review", "self-review", "pre-submit check", or "review the PR".
---

# PR review flow

Nothing is posted, pushed, or opened on GitHub until the human approves.
Comments on `upstream` (the challenge repo) are visible to its owners and other
people: never post there without explicit approval of the exact text.

## 0. Setup

- Pick the mode:
  - **self-review** (default): our branch against `upstream/main`. Output is a
    findings list; fixes are made locally if the user asked for them.
  - **PR review**: someone's PR. Output is draft comments for approval.
- If several `gh` accounts exist, never switch the global one:
  `GH_TOKEN=$(gh auth token --user <login>) gh ...`.
- Folder: `.artifacts/YYYY/MM/YYYYMMDD--review-<slug>/` with `review-notes.md`,
  `review-rounds.md`, and `draft-comments.md` (PR review mode).
- Work in a scratch worktree or clone under the session scratchpad.
- Record the head SHA.

## 1. Context

- `git diff upstream/main...HEAD --stat`, then read the diff fully (lockfiles
  excluded).
- Read `docs/challenge.md`, `CLAUDE.md`, and the plan in `.artifacts/`.
- Check the rules this code rests on:

| Rule | Where to look |
| --- | --- |
| Only the domain module decides a review state | `backend/src/app/domain/review.py` |
| Writes lock the piece, check `expected_version`, then `NOTIFY` and commit | `backend/src/app/services/content.py` |
| No transaction stays open during a model call; late results are dropped | `backend/src/app/services/generation.py` |
| Stop reason is checked before parsing; vendor error text never reaches users | `backend/src/app/ai/*_provider.py`, `ai/provider.py` |
| User text reaches prompts only inside escaped tags | `backend/src/app/ai/tasks.py` |
| Live updates never replace unsaved text | `frontend/src/components/Editor.tsx`, `hooks/useLiveEvents.ts` |

## 2. Verify by running

- The compose project name is fixed (`content-workflow`), so a second clone
  shares containers, ports and the database volume with the working copy. Stop
  the working copy's stack first, and ask before `docker compose down -v` if it
  holds data worth keeping.
- Fresh clone of the head into the scratchpad, then exactly what the README
  says: `docker compose up --build` with no `.env`. Walk the main flow in the
  UI or over HTTP: create campaign, add content, generate, edit, translate,
  approve, reject; two clients see updates live.
- `make setup && make check` in that clone.
- Probe what the diff makes risky: parallel transitions with the same version,
  double generate, simultaneous first translations, API restart or kill during a
  generation, database restart while an SSE client is connected, API container
  recreated behind nginx, AI refusal/truncation/invalid output via mock
  transport (`backend/test/test_providers.py`), oversized input, instructions
  hidden inside content (the offline fake fails on demand with `[fail]`).
- Mutation-check important tests: break the behavior (the row lock, the version
  check, the late-result guard, tag escaping), confirm a test fails.
- Tests must ignore a developer's `.env`: run `make check` with a dummy key in it.
- Migrations, from `backend/` against an empty throwaway database
  (`DATABASE_URL`): `uv run alembic upgrade head`, `downgrade base`,
  `upgrade head`, then `uv run alembic check` for model drift.
- Secrets and privacy: scan the full branch history, not only the head, for API
  keys, `.env` files, personal notes, and private correspondence.
- No paid AI calls without the user's yes. OpenRouter free models cost nothing
  but allow about 50 requests a day (two per draft or translation). Say which
  providers and models really ran; every other provider is unverified.

## 3. Coverage and docs

- A table of every requirement, deliverable, and evaluation criterion in
  `docs/challenge.md`: met / partial / missing, with evidence.
- Every command and path in `README.md` and `docs/` works. Claims in the docs
  match the code. Status lines that are no longer true are removed.
- PR description follows `.github/PULL_REQUEST_TEMPLATE.md`; only checked boxes
  that are true.

## 4. Review rounds (subagents)

- Round A, adversarial: fresh reviewers per area (backend, frontend, AI layer)
  find defects; each finding needs file:line and a concrete failing input or
  state.
- Round B, first-time reader: one agent who has only the README and the branch:
  what is confusing, over-engineered, unexplained, or claimed but not true.
- Round C, challenge each finding: look for the reason it is wrong or
  disproportionate, and downgrade it if there is one.

Severity: `blocker` (breaks setup, a requirement, or leaks a secret), `should
fix`, `question`, `nit`. Stop when a round produces nothing new above `nit`.

## 5. Report

Findings ranked, what was verified by running vs inferred, what was not
verified, requirement table, decisions needed. Then stop.

## 6. Posting (PR review mode, only after approval)

Check the head SHA has not moved, build one payload
(`{commit_id, event, body, comments:[{path,line,side:"RIGHT",body}]}`) with
anchors verified to be inside the diff hunks, post with
`gh api repos/O/R/pulls/N/reviews --input payload.json`, and confirm the state.

## Cleanup

Remove scratch clones, worktrees, and containers you started.
