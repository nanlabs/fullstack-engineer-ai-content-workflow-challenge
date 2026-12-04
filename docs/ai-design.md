# AI design

How the application uses language models, what it assumes about them, and what
has and has not been checked.

## The three tasks

Defined in `backend/src/app/ai/tasks.py`. Each is one structured call.

| Task | Input | Output | Effect |
| --- | --- | --- | --- |
| `generate` | campaign, brief, voice, content kind, locale, current draft, reviewer feedback | `headline`, `body` | New version, state `ai_suggested` |
| `translate` | campaign context, piece name and brief, source text, target locale, current translation, feedback | `headline`, `body`, `localization_notes`, `back_translation` | New version on the translation piece |
| `analyze` | one version's text | `keywords`, `tone`, `sentiment` | Annotates that version |

`analyze` runs automatically after every AI draft or translation, and on demand
for human text. `generate -> analyze` and `translate -> analyze` are the whole
chain, written as ordinary code in `services/generation.py`.

Beyond drafting, the models help the reviewer:

- **Back-translation**, so someone who cannot read the target language can check
  meaning.
- **Localization notes**, explaining non-literal choices.
- **Feedback loop**: the rejection comment becomes the next attempt's direction,
  and the model also sees the rejected text.
- **Extraction** of keywords, tone and sentiment per version.

## Human in the loop

- Model output only ever reaches `ai_suggested`. Approval requires a person to
  move it to `reviewed` and then `approved`.
- Approved text cannot be overwritten by a model or a person without reopening.
- Every AI version keeps its run: provider, model, prompt version, instructions,
  tokens and latency. Every state change is in `review_events`.
- The fake provider is labeled in the UI so placeholder text cannot be mistaken
  for model output.

## Providers

`ai/provider.py` is the whole contract:

```python
async def complete(system: str, prompt: str, schema: type[T]) -> Completion[T]
```

| Provider | API | Structured output |
| --- | --- | --- |
| Anthropic | `messages.create` | `output_config.format` JSON schema (`anthropic.transform_schema`), effort `low` |
| OpenAI | `responses.create`, `store=False` | strict `json_schema` text format |
| OpenRouter | OpenAI SDK, `chat.completions.create` against `openrouter.ai` | strict `json_schema`, `provider.require_parameters` |
| Fake | none | builds deterministic answers from the prompt |

`AI_PROVIDER=auto` picks the first of Anthropic, OpenAI and OpenRouter that has a
key, else fake. With several keys, each request may choose a provider, which
allows comparing them on the same brief. The fake is never offered next to a real provider.

Models are configuration: `ANTHROPIC_MODEL` (default `claude-opus-5-5`) and
`OPENAI_MODEL` (default `gpt-6.2-sol`). The Anthropic request sends `effort`, so
a model that does not support that parameter will be rejected.

### Free models through OpenRouter

OpenRouter makes it possible to run against real models without paying. The
default `OPENROUTER_MODEL=openrouter/free` is a router that picks a free model
for each request, so quality and speed vary from run to run; the run history
records which model answered. Pin a `:free` model id for consistent results.

- Free use is limited to 20 requests a minute and 50 a day for accounts that
  have bought less than 10 credits
  ([limits](https://openrouter.ai/docs/api-reference/limits)). Each draft or
  translation uses two requests.
- Hosts of free models may keep or train on prompts. Do not send confidential
  briefs.

## Prompting

- The system prompt holds the task and the rules: tagged blocks are data;
  reviewer feedback directs the text only; do not invent facts, prices or
  guarantees.
- Every user-supplied value goes into its own tag (`<campaign_brief>`,
  `<source_body>`, ...). Any occurrence of those tags inside a value is escaped,
  so a value cannot close its block or open another.
- Locales are validated by pattern and content kinds are an enum, since both are
  placed in the system prompt.
- The drafting and translation prompts state the length limits the output is
  validated against (300 characters of headline, 10000 of body). A source text
  close to the limit can still translate into something longer, which fails the
  run.
- `PROMPT_VERSION` is stored with every run. Bump it when a prompt changes.

## Output is untrusted

For each response the adapter:

1. Maps transport and HTTP errors to a fixed error code.
2. Checks why the model stopped **before** reading text. Anthropic: anything but
   `end_turn` is an error. OpenAI: `failed`, `incomplete` and refusal parts.
   OpenRouter: anything but `stop`, refusals, and errors sent with status 200.
3. For Anthropic, joins the `text` blocks, because a thinking block can come
   first.
4. Validates with Pydantic: required fields, no extra keys, length limits as
   validators (vendor schema support for limits differs), keyword and note lists
   truncated.

This is why the adapters call `create` and not the SDKs' `parse` helpers:
`parse` raises on a truncated or refused answer before the reason can be read.

React escapes all model text when rendering it.

## Failure modes

| Code | Trigger | User sees |
| --- | --- | --- |
| `refusal` | model declines, or OpenAI content filter | The model declined; adjust the brief |
| `truncated` | output token limit (16000) | Ran out of output space |
| `invalid_output` | wrong shape, over length limits, unexpected stop reason | Unexpected shape |
| `rate_limited` | HTTP 429 | Try again shortly |
| `timeout` | SDK timeout or the 120 s ceiling | Took too long |
| `auth` | HTTP 401/403 | Key rejected |
| `bad_request` | HTTP 400/404/413/422 | Request rejected; check the model name |
| `unavailable` | 5xx, 529, network error | Provider unavailable |
| `interrupted` | restart, shutdown or expired run | Interrupted; try again |
| `internal` | anything else | Something went wrong |

Vendor error bodies are logged, never returned. SDK retries are limited to one;
beyond that a person retries with the button.

## Prompt injection

A campaign brief or source text can contain instructions. Tagging and escaping
make it less likely a model follows them; **they do not prevent it**. What
bounds the damage:

- the model has no tools and cannot read other campaigns or secrets;
- its output can only become a suggestion with the schema's fields;
- a person must approve before anything counts as final.

With authentication, multiple tenants or automatic publishing, this would need
more: an injection eval set and output checks at least.

## Cost and latency

- Anthropic effort is `low`: short marketing copy does not need long reasoning.
- Each draft or translation costs two calls (the second is analysis).
- Tokens and latency are stored per run and shown under History, so cost can be
  summed from `ai_generations`.
- There is no per-user budget or rate limit.
- A cheaper model is one environment variable away
  (`ANTHROPIC_MODEL=claude-sonnet-5-5`).

## Checked against real models

On 2026-12-04, ten runs through `openrouter/free` all succeeded: five drafts or
translations and five analyses, answered by `baidu/ernie-5.5-flash-preview:free`,
`nvidia/nemotron-3.5-super-vl:free` and `particle-ai/particle-1:free`. This is a
smoke test, not an evaluation.

- Calls took about 2 to 21 seconds.
- A regeneration followed the rejection comment.
- A brief containing a closing tag and "ignore all previous rules" produced a
  normal post. One attempt proves nothing about injection resistance.
- A product description added details the brief never gave ("comfortable grip"),
  despite the rule against inventing facts. Human review is what catches this.
- One analysis returned a tone with a stray leading colon: valid for the schema,
  still imperfect.

## Not verified

- The Anthropic and OpenAI adapters have **not** called their live APIs. They are
  tested with the real SDK clients against a mock transport
  (`backend/test/test_providers.py`); model ids and accepted parameters are
  unconfirmed.
- Output quality has no evaluation set.
- Translation quality in any particular language is unmeasured; back-translation
  is a reviewer aid, not proof.

## What would come next

1. An eval set per task (briefs, expected properties) run when prompts or models
   change.
2. Side-by-side comparison of two providers' drafts on one screen.
3. Refusal fallback to a second model.
4. Streaming drafts into the editor.
5. Brand glossary and do-not-translate terms in the translation prompt.

## Next

- [Architecture](architecture.md): lifecycle and concurrency around these calls.
- [Onboarding](onboarding.md#add-a-provider): how to add a provider.
