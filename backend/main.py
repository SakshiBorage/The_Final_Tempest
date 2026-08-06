"""
FastAPI app - routing/request-response layer only. Classification logic lives
in classifier.py / csv_pipeline.py; this file just wires HTTP to it.

Run from inside backend/: uvicorn main:app --reload
"""

import uuid

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from assistant.agent import ask as ask_assistant
from csv_pipeline import CsvValidationError, parse_and_classify
from db import SessionLocal
from ingest import classify_and_persist
from reports import get_feedback_between, get_latest_report
from schemas import ClassificationResult
from temporal.client import get_next_scheduled_run, run_report_workflow_now

app = FastAPI(title="Feedback Classification API")

# The frontend is served as a separate static site (different origin/port), so
# the browser needs explicit CORS permission to call this API. Local dev only -
# tighten allow_origins before any real deployment.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ClassifyRequest(BaseModel):
    feedback: str
    ticket_id: str | None = None


class AskRequest(BaseModel):
    question: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/classify", response_model=ClassificationResult)
def classify_feedback(request: ClassifyRequest) -> ClassificationResult:
    # This is now the real-time ingestion path: every call classifies AND
    # persists (Feedback + ThemeExample rows), so accumulated submissions
    # are what the scheduled report generation later reads.
    ticket_id = request.ticket_id or str(uuid.uuid4())
    return classify_and_persist(ticket_id, request.feedback)


@app.post("/classify/csv")
async def classify_csv(file: UploadFile = File(...)) -> dict:
    contents = await file.read()
    try:
        return await parse_and_classify(contents)
    except CsvValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/analytics/generate-now")
async def generate_report_now() -> dict:
    # Same workflow the daily Schedule fires, started on demand - no file
    # involved, so this isn't a reintroduction of manual CSV upload.
    return await run_report_workflow_now()


@app.get("/analytics/latest")
async def latest_report() -> dict:
    with SessionLocal() as session:
        report = get_latest_report(session)
        if report is None:
            return {"report": None, "next_run_at": await get_next_scheduled_run()}

        # Not stored on the report itself - re-queried live from the same
        # window bounds so the dashboard's explorer table has per-ticket rows
        # to show. Still a plain DB read, no LLM call.
        results = get_feedback_between(session, report.window_start, report.window_end)

    return {
        "report": {
            "window_start": report.window_start,
            "window_end": report.window_end,
            "analytics": report.analytics_json,
            "executive_summary": report.executive_summary,
            "generated_at": report.generated_at,
            "results": results,
        }
    }


@app.post("/assistant/ask")
def assistant_ask(request: AskRequest) -> dict:
    # Synchronous, single request/response - same style as POST /classify.
    # Single-turn only: no conversation memory across separate calls (see
    # project notes) - each call starts the agent loop from a clean slate.
    with SessionLocal() as session:
        answer = ask_assistant(session, request.question)
    return {"answer": answer}
