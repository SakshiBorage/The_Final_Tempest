# Airline Feedback Classification (PulseAI)

## 1. Task

- Build AI system: auto-categorize feedback, detect sentiment, surface themes, generate summary
- Steps: define taxonomy with mentor → build pipeline → generate summary → test & document accuracy → submit repo
- Deliverables: structured JSON prompts, few-shot classifier, sentiment scoring, theme aggregation, AI summary
- Grading weights: Mission-specific 30% · AI Concept 21% · Integration Quality 18% · Problem-Solution Fit 14% · Learning Demonstrated 11% · Code Quality 7%

## 2. Taxonomy

- 14 categories (reused from earlier ticket-routing task): `flight_disruption`, `baggage`, `reservations_ticketing`, `refunds_compensation`, `payments_billing`, `loyalty_program`, `account_access`, `special_assistance`, `discrimination_complaint`, `fraud_security`, `safety_incident`, `technical_platform`, `feedback_complaints`, `general_inquiry`
- Each category has its own fixed theme list (designed for this task)
- Themes are predefined, not dynamically discovered
- Model output per ticket: `category`, `theme`, `sentiment`, `sentiment_score` (-1 to 1), `urgency`, `actionable`, `additional_issues[]`

## 3. Architecture — FastAPI + Temporal

```
Client
  │  POST /classify/csv
  ▼
FastAPI (backend/main.py)
  │
  ▼
csv_pipeline.py
  - parse CSV, validate "feedback" column
  - skip + count empty rows
  ▼
temporal/client.py
  - starts Temporal Workflow
  - awaits result (blocking, single HTTP response)
  ▼
Temporal Server (external, already running)
  - localhost:7233 / Web UI :8080
  ▼
Worker process (separate, long-running)
  python -m temporal.worker
  ▼
ClassifyBatchWorkflow  (sequential, no child workflows, no concurrency)
  for each ticket:
    → classify_activity (RetryPolicy: 3 attempts, backoff;
      AuthenticationError = non-retryable)
    → on failure: fallback shape (never crashes batch)
  → compute_analytics_activity (all results)
  → generate_summary_activity (analytics)
  ▼
Response: total_rows, processed, skipped, skip_reasons,
          processing_success_rate, results, analytics, executive_summary
```

**Backend files:**
```
backend/
├── main.py            FastAPI routes: /health, /classify, /classify/csv
├── config.py           env vars (API key, model)
├── taxonomy.py          category → theme definitions
├── schemas.py            output validation + fallback shape
├── prompts.py             classification/summary prompts, few-shot examples
├── classifier.py           classify_or_raise() + classify()
├── csv_pipeline.py          CSV parsing, calls Temporal workflow
├── analytics.py              pure Python aggregation
├── summary.py                 LLM narrates precomputed numbers
└── temporal/
    ├── activities.py           3 activities (classify, analytics, summary)
    ├── workflows.py             ClassifyBatchWorkflow
    ├── worker.py                 Worker entrypoint
    ├── client.py                  starts workflow, connection reuse
    └── constants.py                task queue name, server address

frontend/
├── app.py              Streamlit (working)
└── web/                 vanilla HTML/CSS/JS (built, not yet finalized)
```

**Run:** two processes required — `uvicorn main:app` + `python -m temporal.worker` (both in `backend/`), connecting to the external Temporal Server.

## 4. Reliability

- Temperature 0 on every LLM call
- Schema rejects invented category/theme, or sentiment/score mismatch
- Any failure → fallback shape, never a crash
- `classify_activity` uses raising version so Temporal retries actually trigger
- Tested: forced bad API key → correctly non-retried → fallback returned → batch completed
- No hardcoded secrets (`.env`, gitignored)

## 5. Done

- Classification: category + theme + sentiment + score + urgency + actionable + multi-issue
- 6 few-shot examples, each with documented reason
- Category boundary rules for confusable pairs
- Pure-Python analytics (distributions, urgency roll-up, top category/theme)
- Executive summary generation
- CSV batch endpoint validated end-to-end (20-row sample)
- Migrated batch processing to Temporal (sequential only)
- Two frontends (Streamlit working; new JS one built)

## 6. Remaining

- Golden-set accuracy evaluation (held-out tickets)
- Finalize dataset + taxonomy with mentor
- Decide frontend consolidation (retire Streamlit?)
- Update README for post-Temporal architecture
- Write reflection notes
- Decide if concurrency/child workflows are in scope

## 7. Decisions To Defend

- Predefined themes (not dynamic discovery)
- Sequential Temporal only, no concurrency yet
- Synchronous API (blocks until batch done, no polling)
- Reused existing Temporal Server, no new infra
- Out of scope: dynamic themes, non-English, spam filtering

## 8. Things That I am planning to improve 

- Child workflow to achieve concurrency
- every request one by one feedback stored in postgres, corn on specific time which will perform classification/ classification results in DB and summary - report generation on corn 
- RAG
- Currently theme is hardcoded but we can use embeddings and cluster to finding the theme for the feedbacks 
