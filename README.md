# Airline Feedback Classification

An AI-powered pipeline that classifies airline customer feedback into a fixed
category/theme taxonomy, scores sentiment and urgency, flags multi-issue tickets,
computes aggregate analytics, and generates an AI-narrated executive summary —
exposed via a FastAPI backend with two frontends (one being phased out).

## Core design principle

**The LLM classifies and phrases; Python computes everything numeric.** The model
never counts, sums, or calculates a percentage — it only picks values from a closed
taxonomy and (once) narrates pre-computed numbers into prose. All aggregation,
distributions, and KPIs are plain deterministic Python. This principle is applied
consistently across `classifier.py`, `analytics.py`, and `summary.py`.

## Current status

| Area | Status |
|---|---|
| Single-ticket classification (category, theme, sentiment, urgency, actionable, multi-issue) | Done |
| Schema validation against a closed taxonomy | Done |
| Graceful fallback on API/parse/validation failure | Done |
| CSV batch upload → classify → analytics → executive summary | Done (sequential, interim) |
| FastAPI backend (`/health`, `/classify`, `/classify/csv`) | Done |
| Streamlit frontend | Working, **being replaced** |
| Vanilla HTML/CSS/JS frontend (`frontend/web/`) | Built, pending manual verification |
| Concurrency for CSV batch processing | Deferred (see below) |
| Temporal-based workflow orchestration for batch processing | Planned, not started |

## Architecture

```
backend/
├── main.py          FastAPI app - HTTP routing only, no business logic
├── config.py         env var loading (OPENAI_API_KEY, LLM_MODEL)
├── taxonomy.py        category -> theme taxonomy (single source of truth)
├── schemas.py          Pydantic ClassificationResult / AdditionalIssue + fallback shape
├── prompts.py          classification + executive-summary prompt templates, few-shot examples
├── classifier.py        single-ticket classification, LLM call + validation + fallback
├── csv_pipeline.py       CSV parsing, per-row classification loop, response assembly
├── analytics.py          pure-Python aggregation over classified results
└── summary.py            one LLM call that narrates analytics.py's numbers into prose

frontend/
├── app.py                Streamlit UI (single feedback + batch CSV tabs) - legacy, to be removed
└── web/                   new static frontend (no build step)
    ├── index.html          page structure
    ├── style.css           actual visual design (the reason for moving off Streamlit)
    └── app.js               fetch() calls to the backend, Chart.js rendering, table filtering

sample_feedback.csv       hand-built sample dataset (20 rows) covering normal, duplicate,
                           empty, gibberish, sarcastic, and positive-praise cases
```

## Taxonomy

14 categories, each owning its own fixed theme list (defined in `backend/taxonomy.py`):
`flight_disruption`, `baggage`, `reservations_ticketing`, `refunds_compensation`,
`payments_billing`, `loyalty_program`, `account_access`, `special_assistance`,
`discrimination_complaint`, `fraud_security`, `safety_incident`, `technical_platform`,
`feedback_complaints`, `general_inquiry`.

Category and theme were carried over conceptually from an earlier ticket-routing task
(categories) and designed fresh for this task (themes, one list per category). A
model-supplied theme must belong to its stated category — this is enforced by schema
validation, not just prompt instruction.

## Classification output shape

Each ticket produces a `ClassificationResult` (`backend/schemas.py`):

```json
{
  "ticket_id": "3",
  "primary_category": "baggage",
  "primary_theme": "Damaged Baggage",
  "sentiment": "Negative",
  "sentiment_score": -0.8,
  "urgency": "High",
  "actionable": true,
  "additional_issues": []
}
```

- `sentiment_score` is a float from -1.0 to 1.0, and is validated to stay
  sign-consistent with the `sentiment` label (Positive > 0.1, Negative < -0.1, Neutral
  in between) so the two fields can never contradict each other.
- `additional_issues` captures secondary problems in a multi-issue ticket (category +
  theme + urgency each), while analytics/headline metrics are built from the primary
  issue to avoid double-counting a ticket.
- `ticket_id` is assigned by the system (CSV row's own `id` column if present,
  otherwise row position) — never requested from the model.

## Reliability

- **Temperature 0** on every LLM call, for consistency across repeated runs.
- **`classify()` never raises.** An OpenAI API error, malformed JSON, or a schema
  validation failure (invented category/theme, mismatched category-theme pair,
  sign-inconsistent sentiment score) all fall back to `ClassificationResult.fallback()`
  (`general_inquiry` / `Unclear` / `Neutral` / `0.0` / `Low` / not actionable) instead of
  crashing the batch. Each failure is logged with its type.
- **Out-of-scope input** (empty, gibberish, spam) is explicitly instructed to route to
  the same fallback shape rather than forcing a bad fit into a real category.
- **Row-level CSV errors** (empty feedback) are skipped and counted, not fatal to the
  whole upload. **File-level errors** (missing `feedback` column, empty file) reject the
  upload via `CsvValidationError`.

## Prompt design (`backend/prompts.py`)

- **Category boundary notes** — explicit disambiguation rules for the category pairs
  most likely to be confused (e.g. Baggage vs. Refunds & Compensation: a lost/damaged
  bag stays "baggage" even if compensation is also demanded).
- **6 deliberately chosen few-shot examples**, each with a `why` annotation explaining
  what specific distinction it teaches (sarcasm detection, multi-issue handling,
  urgency-is-impact-not-tone, discrimination vs. generic complaint, etc.) — not random
  examples, so the choice is defensible on review.
- **Executive summary prompt** is explicitly told to use only the given numbers and
  never invent or contradict a figure.

## Analytics (`backend/analytics.py`)

Computed once per batch, purely in Python: category/theme/sentiment/urgency
distributions, an urgency **roll-up** (primary + all additional issues, so a mild
primary issue with an urgent secondary issue isn't hidden), actionable count,
ticket-level high-urgency count (counts a ticket once even if both primary and
secondary issues are High), average sentiment score, top category, top theme (global),
and top theme *within* the top category specifically.

## API

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness check |
| `POST /classify` | Classify one feedback string, returns a `ClassificationResult` |
| `POST /classify/csv` | Upload a CSV, returns validation report + all results + analytics + executive summary |

## Running it

```bash
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in OPENAI_API_KEY
```

**Backend:**
```bash
cd backend
uvicorn main:app --reload
```

**Frontend (choose one):**

Streamlit (legacy, still working):
```bash
streamlit run frontend/app.py
```

New static frontend (no build step):
```bash
cd frontend/web
python -m http.server 8080
# open http://localhost:8080
```
The static frontend calls the FastAPI backend cross-origin, so CORS is enabled in
`backend/main.py` (`allow_origins=["*"]` for local development — should be tightened
before any real deployment).

## Known interim decisions / deferred work

- **CSV batch processing is sequential on purpose.** Real concurrency was discussed
  (in-process thread pool was the agreed direction over task queues or heavier
  orchestrators) but is explicitly deferred — not implemented yet.
- **Temporal adoption is planned** for the batch-processing layer (a parent workflow
  plus per-ticket child workflows), intended to eventually replace the current
  sequential loop in `csv_pipeline.py`. Not started.
- **The Streamlit frontend will be removed** once the new vanilla HTML/CSS/JS frontend
  is manually confirmed working end-to-end (avoiding two parallel frontends for the
  same functionality). Not yet removed.
- **No dynamic/emergent theme detection** — themes are the fixed, pre-designed list per
  category; a real recurring issue not covered by any existing theme has no automatic
  way to surface itself yet (it would fall into the closest/general theme instead).
