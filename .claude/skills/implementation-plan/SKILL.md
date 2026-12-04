---
name: implementation-plan
description: Plan a change to this repo end to end without writing production code. Researches with throwaway probes, drafts a plan in .artifacts, runs subagent review rounds until clean, then writes a paste-ready handoff prompt for a fresh implementation session and a review-session prompt. Use when asked to "plan", "implementation plan", "handoff", or for any change that spans backend and frontend, touches data or review-state behavior, or changes AI prompts or providers.
---

# Implementation plan flow

The plan session produces a plan and a handoff. It does not implement. Coding
happens in a fresh session that starts from the handoff; review happens in a
third session (`pr-review` skill). Nothing is committed, pushed, or posted
unless the user asked for it.

```
research (probes) -> draft plan -> review rounds -> final readiness review
   -> implementation handoff -> review-session handoff
```

Artifacts live under `.artifacts/` (see `.artifacts/AGENTS.md`):
`.artifacts/YYYY/MM/YYYYMMDD--<slug>/` with `plan.md`, `review-log.md`,
`handoff-prompt.md`, `review-handoff-prompt.md`. Reuse the folder for the same
work unit. Work folders stay local (`.gitignore`); this repo is a public fork.

## 0. Rules

- Run `git status` first and report it. Never stash, reset, or discard
  uncommitted work.
- Do not edit `backend/` or `frontend/` source, tests, migrations, or generated
  files. Probes go in the session scratchpad.
- Throwaway infrastructure only: your own containers, unusual host ports,
  removed afterwards. Never stop containers you did not start.
- No paid AI calls without the user's yes. Use mock transports or the fake
  provider; OpenRouter free models are limited to about 50 requests a day.
- This project's Postgres is on host port 5433 and its compose project is
  `content-workflow`; backend tests use the `content_test` database.
- Repo facts are labeled as facts; everything else is an assumption listed under
  "Open questions" with a recommended default.

## 1. Understand the request

- Restate the outcome and how success is recognized.
- Read `CLAUDE.md`, `docs/challenge.md` (the requirements being graded), and the
  maintained docs under `docs/`. `docs/onboarding.md` gives the reading order and
  the checklists for adding a provider, a review state or a field.
- Check what already exists: `git log`, `gh pr list -R <fork>`, grep for the
  symbols the request says are missing. Plan only what is left.
- Trace callers and data flow (router -> service -> domain -> database ->
  event -> React Query key). Do not plan from filenames.

## 2. Probe risky assumptions

A probe is throwaway code that proves or disproves one assumption, e.g.:

- a script against throwaway Postgres for a race, a `NOTIFY` behavior, or a
  migration on a populated table;
- an Anthropic or OpenAI SDK call with a mock HTTP transport (both use
  `httpx2`) to see the request body and how refusal, truncation, and invalid
  JSON surface, as in `backend/test/test_providers.py`;
- an SSE request through the nginx config.

Record each probe in the plan: what ran, result, what it changed.

## 3. Draft `plan.md`

1. Context, outcome, and what already exists.
2. Design and explicit non-goals.
3. Data model and review state machine (when touched).
4. API contract.
5. Files to add, change, remove.
6. Commit sequence: one reviewable commit per step, each leaving `make check`
   green, with a completion signal.
7. Test strategy: success, failure, boundary, concurrency.
8. Risks: concurrency, AI failure modes, prompt injection, secrets, cost,
   realtime reconnects, fresh-clone setup.
9. Acceptance criteria that can be checked objectively.
10. Cut line: what is dropped first if time runs short.
11. Open questions with recommended defaults. Scope-changing ones stop the
    session until the user answers.

## 4. Review rounds (subagents)

Run independent reviewers in parallel, each given the plan, the request, and
only what its lens needs. Lenses: requirements coverage (against
`docs/challenge.md`), correctness and concurrency, AI integration, testing, and
simplicity (is anything over-engineered, or hard for a reviewer to follow).
Two to three reviewers per round is enough for this repo.

Reviewer prompt: "Review this plan as a <lens>. Inspect the repo as needed. Find
concrete bugs, omissions, risky assumptions, inadequate tests, or needless
complexity. Cite the plan section or file, explain impact, propose a specific
fix. Do not rewrite the plan, do not edit files."

Log every finding in `review-log.md`: finding, lens, severity (blocking /
important / non-blocking), decision (fix / defer / reject / ask), plan change.
Later rounds get the known-issues list and hunt for new ones. Stop when a round
produces no blocking or important findings. After three rounds, summarize the
remaining uncertainty for the human instead of looping.

## 5. Final readiness check

The plan matches the repo; every step has a completion signal; findings are
resolved or documented; every open question has a safe default; implementation
can start without another discovery pass. Then mark it `Status: ready`.

## 6. Handoffs

`handoff-prompt.md` is paste-ready and self-contained: mission, context, files
to read first, decisions already made, ordered steps with commits, review
findings to preserve, verification commands (label planned vs run), acceptance
criteria, constraints and when to stop and ask, git and PR rules, first action.

`review-handoff-prompt.md` starts the review session: branch or PR, plan path,
instruction to use the `pr-review` skill, and the acceptance criteria and known
risks as the checklist.

Never claim a check passed unless it ran in this session.

## 7. Final reply

What was found, the plan's shape, decisions needed from the human, artifact
paths, and the handoff prompt (inline or by path). Then stop.
