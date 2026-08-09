# SkyPulse — Airline Customer Feedback Intelligence

SkyPulse turns raw airline customer feedback into structured, actionable
intelligence: it classifies each piece of feedback (category, theme,
sentiment, urgency, actionable), discovers recurring themes dynamically
instead of relying on a fixed list, rolls everything up into a daily/weekly
analytics report with an AI-written executive summary, and lets an analyst
ask an AI assistant free-form questions about the accumulated data — all
grounded in real computed numbers, never invented ones.

## Core design principle (applies everywhere in this codebase)

**The LLM classifies, extracts, and phrases. Python computes and counts.**
The model is never asked to calculate a percentage, sum a total, or recall a
number from memory — it only picks values from closed, validated sets (or
extracts short free-text phrases that get checked against real data
afterward) and, at most, narrates numbers Python already computed. This rule
shows up in `classifier.py`, `analytics.py`, `summary.py`, and the
`assistant/` tool-calling agent alike.

## What the system actually does, end to end

```
Customer submits feedback (web form, or a CSV of many at once)
        │
        ▼
LLM classifies it: category, theme (short free-text phrase), sentiment,
sentiment_score, urgency, actionable, any additional issues
        │
        ▼
The theme phrase gets embedded and matched against a running "theme
registry" by real semantic similarity (not exact text match) — a new
paraphrasing of an existing complaint merges into the same theme instead of
creating a duplicate; a genuinely new kind of complaint registers as a new
theme
        │
        ▼
Everything is persisted to Postgres (feedback rows + theme registry +
full-text search index)
        │
        ▼
Once a day (or on demand), a report is generated over the last 7 days:
pure-Python analytics (distributions, top themes, urgency roll-up) + one
LLM call that narrates those numbers into a short executive summary
        │
        ▼
An admin dashboard shows the report + charts, and an "Analyst Assistant"
chat lets you ask questions like "what's trending this week" or "show me
tickets about refunds" — answered by an LLM that can only call real data
tools, never invent an answer
```

## Repository layout

```
backend/
├── main.py                FastAPI app - HTTP routing only, no business logic
├── config.py               env var loading (API key, DB URL, thresholds, batch tuning)
├── taxonomy.py              the 14 fixed feedback categories (closed set)
├── schemas.py                Pydantic ClassificationResult/AdditionalIssue + fallback shape
├── prompts.py                 all LLM prompt templates (single-item, batch, summary)
├── classifier.py                single-item AND batched classification, LLM call + validation
├── embeddings.py                 wraps OpenAI's embedding model (text-embedding-3-small)
├── theme_matcher.py               raw pgvector cosine-similarity query
├── theme_registry.py               match-existing-theme vs. register-new-theme decision logic
├── ingest.py                       real-time single-feedback classify + persist path
├── csv_pipeline.py                  CSV parsing/validation, hands off to Temporal
├── analytics.py                      pure-Python aggregation over classified results
├── summary.py                        one LLM call that narrates analytics.py's numbers
├── reports.py                        weekly report DB read/write (window queries, save/load)
├── db.py / models.py                 SQLAlchemy engine/session, all table definitions
├── temporal/                         Temporal workflow orchestration (see below)
│   ├── workflows.py                    ClassifyBatchWorkflow, GenerateReportWorkflow
│   ├── activities.py                    the actual work each workflow step delegates to
│   ├── worker.py                        long-running process that executes activities
│   ├── client.py                        starts workflows from FastAPI
│   └── schedule.py                      one-time setup of the daily report schedule
├── assistant/                        the Analyst Assistant Bot (OpenAI tool-calling)
│   ├── agent.py                         the tool-calling loop + system prompt
│   └── tools.py                         7 real data-query functions the LLM can call
├── migrations/                       Alembic schema migrations (5 so far)
└── tests/                            pytest suite (see Testing section)

frontend/
└── web/
    ├── index.html / feedback.js        public feedback submission page ("SkyPulse — Feedback")
    ├── admin.html / admin.js            admin dashboard: Dashboard tab + Assistant chat tab
    └── style.css                        shared styling, airline-themed

scripts/                             one-off/manual operational scripts (see below)
docker-compose.yml                   Postgres+pgvector, Temporal Server, Temporal UI
sample_feedback.csv                  20-row sample dataset for manual testing
```

## The taxonomy (`backend/taxonomy.py`)

14 fixed categories — closed set, the model can never invent a new one
(enforced by Pydantic validation, not just prompt wording):

`flight_disruption`, `baggage`, `reservations_ticketing`, `refunds_compensation`,
`payments_billing`, `loyalty_program`, `account_access`, `special_assistance`,
`discrimination_complaint`, `fraud_security`, `safety_incident`,
`technical_platform`, `feedback_complaints`, `general_inquiry`.

**Themes are dynamic, not fixed.** Early in the project themes were a
hardcoded per-category list; that was replaced with real embedding-based
discovery (see next section) because a fixed list can't capture wording a
designer didn't anticipate.

## Dynamic theme discovery (embeddings + pgvector)

This is the most involved piece of the system, so it's worth explaining the
full pipeline:

1. The classification LLM call extracts a **raw theme** as free text (a
   short 3–6 word noun phrase, e.g. "Damaged Baggage") — not picked from a
   list.
2. That phrase is embedded via OpenAI's `text-embedding-3-small`
   (`embeddings.py`) into a 1536-dimension vector.
3. `theme_matcher.find_top_matches` runs a real Postgres **pgvector** cosine
   similarity query against every existing theme in the same category.
4. `theme_registry.resolve_theme` makes the actual decision: if the best
   match's similarity score is `>= MATCH_THRESHOLD`, the ticket joins that
   existing theme (incrementing its `occurrence_count`); otherwise a brand
   new theme row is created.

**`MATCH_THRESHOLD` is empirically calibrated, not guessed.** It currently
sits at `0.45` (`backend/config.py`), chosen from real evidence in
`tests/semantic/test_theme_matching_quality.py`: across 5 categories and
several genuine paraphrases each, same-complaint similarity scores ranged
`0.537–0.767` while different-complaint scores ranged `0.225–0.389` — 0.45
sits cleanly in that gap. An earlier threshold of `0.70` looked reasonable on
paper but actually sat *inside* the same-complaint range, causing 4 of 5
categories to fail to recognize their own paraphrases as the same theme.

## Full-text keyword search (`search_vector` on `Feedback`)

Alongside semantic (embedding) search, `Feedback.original_text` also has a
Postgres-native full-text search column: a `GENERATED ALWAYS AS
(to_tsvector(...)) STORED` column with a GIN index, queried via
`websearch_to_tsquery` + `ts_rank`. This exists for **exact/lexical**
matching (a specific flight number, a named product, an exact phrase) —
something embeddings are deliberately bad at, since embeddings capture
meaning, not precise tokens. The assistant bot has one tool for each need
(`search_by_theme` = semantic, `search_by_keyword` = lexical) so the LLM
picks the right retrieval strategy for the question being asked.

## Classification output shape

```json
{
  "ticket_id": "3",
  "primary_category": "baggage",
  "primary_theme": "Damaged Baggage",
  "sentiment": "Negative",
  "sentiment_score": -0.6,
  "urgency": "High",
  "actionable": true,
  "additional_issues": []
}
```

- `sentiment_score` must be one of 7 fixed values (`0.9, 0.6, 0.3, 0.0,
  -0.3, -0.6, -0.9`) — originally any float was allowed, but that caused a
  lot of noisy, inconsistent scores for effectively-identical feedback
  (measured directly: 58% of tickets got a different score when classified
  alongside others vs. alone). Constraining to fixed values cut that down to
  16%.
- `sentiment_score`'s sign is validated to always agree with `sentiment`
  (Positive > 0.1, Negative < -0.1, Neutral in between) — the two fields can
  never contradict each other.
- `additional_issues` captures secondary problems in a multi-issue ticket;
  analytics are built from the *primary* issue only, to avoid double-counting
  a ticket across multiple categories.

## CSV batch classification: batching + concurrency

Uploading a CSV of many feedback rows goes through `ClassifyBatchWorkflow`
(Temporal), which classifies tickets **in batches, run concurrently**,
instead of one LLM call per ticket in sequence:

- **Batching**: `BATCH_SIZE` (default 5) tickets are classified together in
  a single LLM call/prompt, cutting total API calls roughly 5x.
- **Concurrency**: `BATCH_CONCURRENCY` (default 3) batches are in flight at
  once, cutting wall-clock time further.
- Each batch response includes each item's own `ticket_id`, so results are
  reassembled by matching on that id — not by trusting the model's response
  order — which protects against the model returning items out of order.
- A failed/malformed batch falls back to `ClassificationResult.fallback()`
  for that whole batch (a real, measured tradeoff of batching — a failure's
  blast radius is `BATCH_SIZE` tickets instead of 1 — kept small on purpose).
- **Deliberately NOT parallelized**: theme matching and DB persistence still
  run sequentially, per-ticket, after classification completes. Running
  `resolve_theme` concurrently risks two tickets both deciding to create the
  "same" new theme at once (a race condition) — a separate problem left
  alone for now.
- **Measured tradeoff of batching itself**: comparing identical feedback
  classified alone vs. in a batch of 5, `primary_category`/`sentiment`
  stayed 100% consistent, but `urgency` disagreed on ~10–25% of tickets
  across different prompt iterations — a real, ongoing area of iteration
  documented in `prompts.py`'s `URGENCY_RUBRIC`/`BATCH_INDEPENDENCE_NOTE`.

## Weekly analytics report

`GenerateReportWorkflow` (Temporal), fired by a daily Schedule or on-demand
via `POST /analytics/generate-now`:

1. Reads all `Feedback` rows already classified in the last `REPORT_WINDOW_DAYS`
   (7) days — **does no classification itself**, that already happened at
   ingestion time.
2. `analytics.compute_analytics` aggregates them in pure Python:
   category/theme/sentiment/urgency distributions, an urgency roll-up
   (primary + additional issues, so a mild primary issue with an urgent
   secondary issue isn't hidden), top category, top theme overall, and top
   theme within the top category.
3. **Exactly one LLM call**, `summary.generate_executive_summary`, narrates
   those pre-computed numbers into 3–5 sentences of prose. This is O(1)
   regardless of whether the window has 100 or 10,000 feedback rows — the
   LLM never sees raw feedback text at this stage.
4. The result is stored as one `WeeklyReport` snapshot row; the dashboard
   always reads the latest snapshot rather than recomputing live.

## The Analyst Assistant Bot (`backend/assistant/`)

A chat interface (admin dashboard's "Assistant" tab, `POST /assistant/ask`)
backed by raw OpenAI function-calling (no LangChain) — a loop of: describe
available tools as JSON Schema → give them to the LLM → the LLM requests a
tool call → Python executes the real function → the result is fed back →
repeat until the LLM has a final answer (`assistant/agent.py`, capped at 4
iterations, single-turn only — no memory across separate questions).

7 tools (`assistant/tools.py`), each a plain Python function with no LLM
code inside it:

| Tool | Purpose |
|---|---|
| `query_analytics` | Filtered analytics (category/sentiment/urgency/date-range) |
| `compare_periods` | This period vs. the previous period, computed fresh |
| `list_emerging_themes` | Recently-created theme registry entries |
| `filter_tickets` | List real tickets matching filters |
| `get_ticket_by_id` | Exact lookup of one ticket's original feedback |
| `search_by_theme` | Semantic search (embeddings) — "what are people saying about X" |
| `search_by_keyword` | Lexical search (Postgres full-text) — exact terms/phrases |

Every enum the LLM can pass as a tool argument (category, sentiment,
urgency) is pulled directly from `taxonomy.py`/`schemas.py` — the real
closed sets — so the model structurally cannot request a value that doesn't
exist. The system prompt requires every number in an answer to come from a
real tool result, and requires the model to say "no results" plainly rather
than invent an example.

## Reliability

- **Temperature 0** on every LLM call.
- **`classify()` never raises** (used by the direct real-time path) — any
  API error, malformed JSON, or schema validation failure falls back to
  `ClassificationResult.fallback()` instead of crashing. **`classify_or_raise()`
  / `classify_batch_or_raise()` DO raise** — used inside Temporal activities,
  so Temporal's `RetryPolicy` (3 attempts, exponential backoff, auth errors
  non-retryable) has something real to retry before the *workflow* decides
  on a fallback.
- **Out-of-scope input** (empty, gibberish, spam) is explicitly instructed
  to route to the fallback shape rather than forcing a bad category fit.
- **Batch response validation**: a batch classification response is rejected
  (and retried/falls back) if it isn't a JSON array, or if its set of
  `ticket_id`s doesn't exactly match what was asked for.

## API

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness check |
| `POST /classify` | Classify one feedback string, real-time — classifies AND persists |
| `POST /classify/csv` | Upload a CSV → batched+concurrent classification via Temporal |
| `POST /analytics/generate-now` | Trigger the weekly report workflow on demand |
| `GET /analytics/latest` | Latest report snapshot + per-ticket explorer rows |
| `POST /assistant/ask` | Ask the Analyst Assistant a free-form question |

## Testing (`backend/tests/`, pytest)

Three tiers, each answering a different question:

- **`tests/unit/`** — mocked, instant, zero network calls. Tests decision
  logic in isolation: `test_resolve_theme.py` (match/new-theme/near-miss/
  threshold-boundary/category-isolation branches, using synthetic vectors
  with an exact known cosine similarity) and `test_batch_classification.py`
  (reassembly-by-ticket_id, malformed-response detection — mocks only the
  OpenAI network call, real parsing/validation code runs unmocked).
- **`tests/semantic/`** — real embeddings, but computed **once** via
  `tests/fixtures/generate_embeddings_cache.py` and cached to
  `embeddings_cache.json`, so every subsequent run reads from the cache with
  zero live API calls. Tests real semantic behavior (do paraphrases actually
  converge on one theme) without live-API cost, flakiness, or rate-limit
  stalls.
- Both tiers use a **separate Postgres test database** (`feedback_app_test`)
  with pgvector enabled, and each test runs inside a transaction that's
  rolled back afterward — no manual cleanup, no cross-test leakage.

Run:
```bash
cd backend
pytest              # everything - fast, deterministic, no API cost
```

There is no live-API integration tier in the automated suite by design (it
existed briefly and was replaced by the cached `semantic/` tier specifically
because live calls were slow and could stall under rate limiting). For
manual, occasional real-API spot checks — e.g. comparing single-item vs.
batched classification on real feedback — call `classifier.classify_or_raise`
/ `classify_batch_or_raise` directly from a one-off Python script; see
`scripts/calibrate_threshold.py` for the established pattern (dry-run,
read-only, no DB writes committed).

## Scripts (`scripts/`, run from the project root)

- `seed_themes.py` — one-time: embeds every theme originally hardcoded in
  `taxonomy.py` and seeds `theme_registry` with them at `occurrence_count 0`.
  Safe to re-run (skips already-seeded pairs).
- `calibrate_threshold.py` — dry-run (no writes): classifies sample feedback
  for real and prints its top-3 theme matches + scores, for reviewing
  `MATCH_THRESHOLD` calibration by eye.
- `reset_demo_data.py` — full clean-slate reset back to the 57 seeded themes
  at `occurrence_count 0`, with `feedback`/`theme_examples` emptied.

## Running it

**One-time setup:**
```bash
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in OPENAI_API_KEY
docker compose up -d    # Postgres+pgvector, Temporal Server, Temporal UI
cd backend
alembic upgrade head     # creates all tables (feedback, theme_registry, weekly_report, ...)
cd .. && python scripts/seed_themes.py   # one-time: seeds theme_registry with embeddings
```

**Env vars** (`backend/config.py`):
| Var | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | *(required)* | OpenAI API key |
| `LLM_MODEL` | `gpt-4o-mini` | Chat model used for classification/summary/assistant |
| `DATABASE_URL` | `postgresql+psycopg://app:app@localhost:5433/feedback_app` | App's own Postgres (separate from Temporal's internal one) |
| `MATCH_THRESHOLD` | `0.45` | Theme-matching similarity cutoff (see calibration above) |
| `CLASSIFICATION_BATCH_SIZE` | `5` | Feedback items per batched classification LLM call |
| `CLASSIFICATION_BATCH_CONCURRENCY` | `3` | Concurrent batch calls during CSV ingestion |

No secrets are hardcoded anywhere in the codebase — `.env` is git-ignored and is the only place `OPENAI_API_KEY` lives; every request body (`ClassifyRequest`, `AskRequest`, etc.) is validated by Pydantic before touching any business logic.

**Three processes run simultaneously for full functionality:**
```bash
# 1. Backend API
cd backend && uvicorn main:app --reload

# 2. Temporal Worker (executes workflow activities - nothing runs without this)
cd backend && python -m temporal.worker

# 3. (one-time) register the daily report schedule
cd backend && python -m temporal.schedule
```

**Frontend** (static, no build step):
```bash
cd frontend/web
python -m http.server 8090
# open http://localhost:8090/index.html for the public feedback form
# open http://localhost:8090/admin.html for the admin dashboard + assistant
```
The frontend calls the FastAPI backend cross-origin, so CORS is enabled in
`backend/main.py` (`allow_origins=["*"]` for local dev only — tighten before
any real deployment).

**Temporal Web UI**: `http://localhost:8080` — inspect workflow execution
history, retries, and activity timing directly.

## Known interim decisions / deferred work

- **Theme matching + persistence stay sequential** even though classification
  is now batched+concurrent — parallelizing `resolve_theme` risks a
  duplicate-theme race condition, deliberately not solved yet.
- **Conversation memory for the Assistant Bot is single-turn only** — each
  question starts the tool-calling loop from a clean slate, by explicit
  choice (not yet needed).
- **Full-text hybrid search over raw feedback text** (embedding every
  `Feedback.original_text`, not just distilled theme phrases, for finer-
  grained per-ticket semantic search) was discussed as a genuine
  improvement over the current theme-registry-mediated `search_by_theme`,
  but is deliberately out of scope for now — it would need its own
  `Feedback.embedding` column and a fused semantic+lexical ranking formula.
- **Batch classification's urgency-consistency issue is still being
  iterated on** — see the Reliability/CSV batching sections above; the
  current prompt mitigations (`URGENCY_RUBRIC`, `BATCH_INDEPENDENCE_NOTE`)
  did not fully eliminate the measured drift and may need a different
  approach.
- **CORS is wide open (`allow_origins=["*"]`)** — fine for local
  development, must be tightened before any real deployment.
